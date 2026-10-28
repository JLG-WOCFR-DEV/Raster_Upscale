from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from test_image_precision import write_precision_tiff
from typer.testing import CliRunner

from raster_upscale.batch.inputs import inventory_batch_sources
from raster_upscale.cli import app
from raster_upscale.image.io import (
    UNSUPPORTED_TIFF_VARIANT_CODE,
    UnsupportedImageVariantError,
    inspect_image,
    unsupported_image_variant,
)
from raster_upscale.planning.preflight import build_run_plan

VARIANTS = [
    (bits, endian, bigtiff)
    for bits in (8, 16)
    for endian in ("<", ">")
    for bigtiff in (False, True)
]


def _write(tmp_path: Path, bits: int, endian: str, bigtiff: bool) -> Path:
    order = "be" if endian == ">" else "le"
    container = "big" if bigtiff else "classic"
    return write_precision_tiff(
        tmp_path / f"b{bits}-{order}-{container}.tif",
        bits=bits,
        channels=4,
        endian=endian,
        compressed=True,
        bigtiff=bigtiff,
    )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.parametrize(("bits", "endian", "bigtiff"), VARIANTS)
def test_only_big_endian_bigtiff_is_refused_at_inspection(
    tmp_path: Path, bits: int, endian: str, bigtiff: bool
) -> None:
    source = _write(tmp_path, bits, endian, bigtiff)
    digest = _sha256(source)

    if endian == ">" and bigtiff:
        assert unsupported_image_variant(source) == "bigtiff-big-endian"
        with pytest.raises(UnsupportedImageVariantError) as caught:
            inspect_image(source)
        assert caught.value.code == UNSUPPORTED_TIFF_VARIANT_CODE
        assert "BigTIFF big-endian" in str(caught.value)
        assert "TIFF classique" in str(caught.value)
        if bits == 16:
            # Same literal as image_header.rs: the bridge shows "code : message".
            assert f"{caught.value.code} : {caught.value}" == (
                "input.unsupported-tiff-variant : BigTIFF big-endian (ordre des octets "
                "Motorola) non pris en charge : b16-be-big.tif. Réenregistrez l’image en "
                "TIFF classique ou en BigTIFF little-endian, puis réessayez."
            )
    else:
        assert unsupported_image_variant(source) is None
        metadata = inspect_image(source)
        assert metadata.bit_depth == bits
        assert metadata.has_alpha
    assert _sha256(source) == digest


@pytest.mark.parametrize("bits", [8, 16])
def test_preflight_refuses_big_endian_bigtiff_before_any_output(tmp_path: Path, bits: int) -> None:
    source = _write(tmp_path, bits, ">", True)
    digest = _sha256(source)
    output = tmp_path / "runs"

    with pytest.raises(UnsupportedImageVariantError):
        build_run_plan(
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
    assert not output.exists()
    assert _sha256(source) == digest


def test_folder_inventory_rejects_the_variant_and_keeps_valid_images(tmp_path: Path) -> None:
    folder = tmp_path / "folder"
    folder.mkdir()
    kept = _write(folder, 16, "<", True)
    refused = _write(folder, 16, ">", True)

    inventory = inventory_batch_sources(str(folder))

    assert [item.path for item in inventory.items] == [kept.resolve()]
    assert [(rejection.path, rejection.code) for rejection in inventory.rejections] == [
        (str(refused.resolve()), UNSUPPORTED_TIFF_VARIANT_CODE)
    ]
    assert "BigTIFF big-endian" in inventory.rejections[0].message


@pytest.mark.parametrize("bits", [8, 16])
def test_batch_cli_reports_a_dedicated_code_without_creating_a_run(
    tmp_path: Path, bits: int
) -> None:
    source = _write(tmp_path, bits, ">", True)
    digest = _sha256(source)
    output_root = tmp_path / "runs"
    output_dir = tmp_path / "delivered"

    result = CliRunner().invoke(
        app,
        [
            "batch",
            "run",
            str(source),
            "--model",
            "lanczos",
            "--scale",
            "2",
            "--output-root",
            str(output_root),
            "--output-dir",
            str(output_dir),
            "--json",
        ],
    )

    assert result.exit_code == 2
    payload = json.loads(result.stdout.splitlines()[-1])
    assert payload["status"] == "failed"
    assert payload["error"]["code"] == UNSUPPORTED_TIFF_VARIANT_CODE
    assert payload["error"]["code"] != "batch.configuration"
    assert payload["error"]["details"] == {"variant": "bigtiff-big-endian"}
    assert "Réenregistrez" in payload["error"]["message"]
    assert not output_root.exists()
    assert not output_dir.exists()
    assert _sha256(source) == digest
