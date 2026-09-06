from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from raster_upscale.cli import app
from raster_upscale.color.chart import profile_bytes
from raster_upscale.image.conversion16 import convert_native16
from raster_upscale.image.io import sha256_file
from raster_upscale.image.native import Native16Image
from raster_upscale.image.png16 import read_png16, write_png16
from raster_upscale.image.tiff16 import read_tiff16, write_tiff16


def source_image(path: Path, channels: int = 4) -> Path:
    pixels = np.random.default_rng(15).integers(0, 65536, (9, 13, channels), dtype=np.uint16)
    icc = profile_bytes("display-p3")
    if path.suffix == ".png":
        write_png16(path, pixels, icc_profile=icc)
    else:
        write_tiff16(path, Native16Image(pixels, icc), bigtiff=True, byteorder=">")
    return path


@pytest.mark.parametrize("suffix", [".png", ".tif"])
@pytest.mark.parametrize("space", ["profile-encoded", "profile-linear-rgb"])
@pytest.mark.parametrize("channels", [3, 4])
def test_real_cli_converts_to_verified_native_png_and_tiff(
    tmp_path: Path, suffix: str, space: str, channels: int
) -> None:
    source = source_image(tmp_path / f"source{suffix}", channels)
    before = sha256_file(source)
    destination = tmp_path / "converted"
    arguments = [
        "export",
        "native16",
        "--input",
        str(source),
        "--output-dir",
        str(destination),
        "--width",
        "26",
        "--height",
        "18",
        "--working-space",
        space,
        "--json",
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
    envelope = json.loads(stdout)
    assert envelope["status"] == "succeeded"
    report = envelope["result"]
    assert report["document_type"] == "native16-conversion"
    assert report["qualification_status"] == "experimental-core-only"
    assert report["working_space"] == space
    assert report["source"]["sha256"] == before == sha256_file(source)
    png, tiff = read_png16(destination / "output.png"), read_tiff16(destination / "output.tif")
    assert png.pixels.shape == (18, 26, channels)
    np.testing.assert_array_equal(png.pixels, tiff.pixels)
    assert png.icc_profile == tiff.icc_profile == profile_bytes("display-p3")
    for item in report["files"]:
        assert item["sha256"] == sha256_file(destination / item["name"])
        assert item["native_samples_verified"] and item["icc_verified"]
    assert json.loads((destination / "native16-conversion.json").read_text()) == report


def test_refusal_leaves_existing_directory_untouched(tmp_path: Path) -> None:
    source = source_image(tmp_path / "source.tif")
    destination = tmp_path / "existing"
    destination.mkdir()
    marker = destination / "keep.txt"
    marker.write_text("keep")
    before = sha256_file(source)
    result = CliRunner().invoke(
        app,
        [
            "export",
            "native16",
            "--input",
            str(source),
            "--output-dir",
            str(destination),
            "--width",
            "26",
            "--height",
            "18",
            "--json",
        ],
    )
    assert result.exit_code == 2
    assert json.loads(result.stdout)["status"] == "failed"
    assert list(destination.iterdir()) == [marker]
    assert marker.read_text() == "keep"
    assert sha256_file(source) == before


def test_bad_profile_does_not_create_destination(tmp_path: Path) -> None:
    source = tmp_path / "unprofiled.png"
    write_png16(source, np.zeros((3, 5, 3), dtype=np.uint16))
    destination = tmp_path / "not-created"
    with pytest.raises(ValueError, match="embedded RGB profile"):
        convert_native16(
            source, destination, width=10, height=6, working_space="profile-linear-rgb"
        )
    assert not destination.exists()


def test_failed_second_encoder_leaves_no_published_outputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = source_image(tmp_path / "source.png")

    def fail(*args: object, **kwargs: object) -> None:
        raise OSError("encoder failure")

    monkeypatch.setattr("raster_upscale.image.conversion16.write_tiff16", fail)
    destination = tmp_path / "not-published"
    with pytest.raises(OSError, match="encoder failure"):
        convert_native16(source, destination, width=26, height=18)
    assert not destination.exists()
    assert not list(tmp_path.glob(".raster-native16-*"))


def test_late_collision_preserves_rival_and_removes_only_owned_links(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = source_image(tmp_path / "source.png")
    destination = tmp_path / "race"
    real_link = os.link

    def late_rival(source_path: Path, target_path: Path) -> None:
        if target_path.name == "output.tif":
            target_path.write_bytes(b"rival")
        real_link(source_path, target_path)

    monkeypatch.setattr("raster_upscale.image.conversion16.os.link", late_rival)
    with pytest.raises(FileExistsError):
        convert_native16(source, destination, width=26, height=18)
    assert (destination / "output.tif").read_bytes() == b"rival"
    assert not (destination / "output.png").exists()
    assert not (destination / "native16-conversion.json").exists()


def test_source_change_during_computation_prevents_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from raster_upscale.image.precision import resize_native16

    source = source_image(tmp_path / "source.png")

    def mutate(*args: object, **kwargs: object):
        result = resize_native16(*args, **kwargs)
        source.write_bytes(b"changed by other process")
        return result

    monkeypatch.setattr("raster_upscale.image.conversion16.resize_native16", mutate)
    destination = tmp_path / "not-published"
    with pytest.raises(ValueError, match="source changed"):
        convert_native16(source, destination, width=26, height=18)
    assert not destination.exists()


def test_cleanup_preserves_an_in_place_external_edit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = source_image(tmp_path / "source.png")
    destination = tmp_path / "race"
    real_link = os.link

    def concurrent_edit(source_path: Path, target_path: Path) -> None:
        if target_path.name == "output.tif":
            (destination / "output.png").write_bytes(b"new external content")
            raise OSError("publication interrupted")
        real_link(source_path, target_path)

    monkeypatch.setattr("raster_upscale.image.conversion16.os.link", concurrent_edit)
    with pytest.raises(OSError, match="publication interrupted"):
        convert_native16(source, destination, width=26, height=18)
    assert (destination / "output.png").read_bytes() == b"new external content"
    assert not (destination / "native16-conversion.json").exists()
