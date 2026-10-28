from __future__ import annotations

import json
import os
import struct
import subprocess
import zlib
from pathlib import Path

import pytest
from PIL import Image, UnidentifiedImageError
from typer.testing import CliRunner

from raster_upscale.cli import app
from raster_upscale.image.io import inspect_image, prepare_input, sha256_file
from raster_upscale.planning import build_run_plan


def write_precision_tiff(
    path: Path,
    *,
    bits: int = 16,
    channels: int = 3,
    endian: str = "<",
    compressed: bool = False,
    bigtiff: bool = False,
) -> Path:
    """Tiny independent TIFF encoder: retain low bits Pillow's RGB writer cannot emit."""
    values = [257, 258, 32769, 32770, 65534, 65535, 12345, 12346][: 2 * channels]
    if bits == 8:
        values = [value >> 8 for value in values]
    raw = struct.pack(endian + ("H" if bits == 16 else "B") * len(values), *values)
    payload = zlib.compress(raw) if compressed else raw
    tags = {
        256: (4, (2,)),
        257: (4, (1,)),
        258: (3, (bits,) * channels),
        259: (3, (8 if compressed else 1,)),
        262: (3, (2 if channels >= 3 else 1,)),
        273: (4, (0,)),
        277: (3, (channels,)),
        278: (4, (1,)),
        279: (4, (len(payload),)),
        284: (3, (1,)),
    }
    if channels == 4:
        tags[338] = (3, (2,))  # unassociated alpha
    inline_size = 8 if bigtiff else 4
    offset_kind = "Q" if bigtiff else "I"
    count_kind = "Q" if bigtiff else "H"
    extra_offset = (16 + 8 + 20 * len(tags) + 8) if bigtiff else (8 + 2 + 12 * len(tags) + 4)
    extra_size = sum(
        2 * len(values)
        for kind, values in tags.values()
        if kind == 3 and 2 * len(values) > inline_size
    )
    tags[273] = (4, (extra_offset + extra_size,))
    entries = bytearray()
    extra = bytearray()
    for tag, (kind, samples) in sorted(tags.items()):
        encoded = struct.pack(endian + ("H" if kind == 3 else "I") * len(samples), *samples)
        value = encoded.ljust(inline_size, b"\0")
        if len(encoded) > inline_size:
            value = struct.pack(endian + offset_kind, extra_offset + len(extra))
            extra.extend(encoded)
        entries.extend(struct.pack(endian + "HH" + offset_kind, tag, kind, len(samples)) + value)
    header = (b"II" if endian == "<" else b"MM") + (
        struct.pack(endian + "HHHQ", 43, 8, 0, 16) if bigtiff else struct.pack(endian + "HI", 42, 8)
    )
    path.write_bytes(
        header
        + struct.pack(endian + count_kind, len(tags))
        + entries
        + struct.pack(endian + offset_kind, 0)
        + extra
        + payload
    )
    return path


@pytest.mark.parametrize("bigtiff,endian", [(False, "<"), (False, ">"), (True, "<")])
@pytest.mark.parametrize("channels", [3, 4])
@pytest.mark.parametrize("compressed", [False, True])
def test_native_tiff_depth_survives_pillow_mode_conversion(
    tmp_path: Path,
    endian: str,
    channels: int,
    compressed: bool,
    bigtiff: bool,
) -> None:
    source = write_precision_tiff(
        tmp_path / "native.tif",
        endian=endian,
        channels=channels,
        compressed=compressed,
        bigtiff=bigtiff,
    )
    before = sha256_file(source)
    with Image.open(source) as decoded:
        decoded.load()
        assert decoded.tag_v2[258] == (16,) * channels
        assert decoded.mode == ("RGB" if channels == 3 else "RGBA")
    assert inspect_image(source).bit_depth == 16
    destination = tmp_path / "new-parent/normalized.png"
    with pytest.raises(ValueError, match="16-bit source pixels are not accepted"):
        prepare_input(source, destination)
    assert not destination.parent.exists()
    assert sha256_file(source) == before


@pytest.mark.parametrize("channels", [3, 4])
@pytest.mark.parametrize("compressed", [False, True])
def test_big_endian_bigtiff_cannot_silently_enter_eight_bit_execution(
    tmp_path: Path,
    channels: int,
    compressed: bool,
) -> None:
    source = write_precision_tiff(
        tmp_path / "big-endian.tif",
        endian=">",
        channels=channels,
        compressed=compressed,
        bigtiff=True,
    )
    destination = tmp_path / "new-parent/normalized.png"
    # Pillow 12.3 fails to decode this BigTIFF variant and R16-09b now refuses it
    # explicitly first. If a future decoder opens it, our native depth check must
    # still refuse silent 16-to-8 conversion.
    with pytest.raises(
        (ValueError, UnidentifiedImageError),
        match="BigTIFF big-endian|16-bit source pixels are not accepted|cannot identify image",
    ):
        prepare_input(source, destination)
    assert not destination.parent.exists()


def test_run_preflight_admits_rgb16_tiff_for_lanczos_without_creating_output(tmp_path: Path) -> None:
    source = write_precision_tiff(tmp_path / "native.tif")
    output = tmp_path / "runs"
    plan = build_run_plan(
        model_id="lanczos",
        source_path=source,
        output_root=output,
        scale=2.0,
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=0,
        parameters={},
        model_path=None,
        reference_path=None,
    )
    assert plan.can_execute
    assert any(
        check.code == "input.bit_depth" and check.status == "passed" for check in plan.checks
    )
    assert any(
        check.code == "precision.path" and check.status == "passed" for check in plan.checks
    )
    assert not output.exists()


@pytest.mark.parametrize("bigtiff", [False, True])
@pytest.mark.parametrize("channels", [3, 4])
def test_cli_runs_native_tiff_precision_without_quantizing(
    tmp_path: Path,
    bigtiff: bool,
    channels: int,
) -> None:
    source = write_precision_tiff(tmp_path / "source.tif", bigtiff=bigtiff, channels=channels)
    before = sha256_file(source)
    output = tmp_path / "runs"
    arguments = [
        "run",
        "--model",
        "lanczos",
        "--input",
        str(source),
        "--output-root",
        str(output),
        "--scale",
        "2",
        "--device",
        "cpu",
        "--dtype",
        "uint8",
        "--json",
        "--no-report",
    ]
    sidecar = os.environ.get("RASTER_TEST_SIDECAR")
    if sidecar:
        result = subprocess.run(
            [sidecar, "-m", "raster_upscale", *arguments],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        exit_code, stdout = result.returncode, result.stdout
    else:
        invocation = CliRunner().invoke(app, arguments)
        exit_code, stdout = invocation.exit_code, invocation.stdout
    assert exit_code == 0, stdout
    payload = json.loads(stdout)
    assert payload["status"] == "succeeded"
    assert payload["result"]["status"] == "succeeded"
    assert inspect_image(source).bit_depth == 16
    assert sha256_file(source) == before
    record = json.loads(
        (Path(payload["result"]["run_directory"]) / "run.json").read_text(encoding="utf-8")
    )
    assert record["schema_version"] == 7
    assert record["pixel_precision"]["path"] == "lanczos-native16"
    assert record["output"]["bit_depth"] == 16


@pytest.mark.parametrize("channels", [1, 3, 4])
def test_eight_bit_tiff_still_normalizes_without_pixel_changes(
    tmp_path: Path,
    channels: int,
) -> None:
    source = write_precision_tiff(tmp_path / "eight.tif", bits=8, channels=channels)
    result = prepare_input(source, tmp_path / "normalized.png")
    assert result.metadata.bit_depth == 8
    with Image.open(source) as original, Image.open(result.path) as normalized:
        assert normalized.tobytes() == original.tobytes()
