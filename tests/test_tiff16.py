from __future__ import annotations

import struct
import zlib
from pathlib import Path

import numpy as np
import pytest
import tifffile
from PIL import Image, ImageOps
from test_image_precision import write_precision_tiff

from raster_upscale.color.chart import profile_bytes
from raster_upscale.image.io import sha256_file
from raster_upscale.image.native import Native16Image
from raster_upscale.image.precision import resize_native16
from raster_upscale.image.tiff16 import read_tiff16, write_tiff16


@pytest.mark.parametrize("bigtiff", [False, True])
@pytest.mark.parametrize("byteorder", ["<", ">"])
@pytest.mark.parametrize("channels", [3, 4])
@pytest.mark.parametrize("compressed", [False, True])
def test_independent_native_fixture_reads_every_low_bit(
    tmp_path: Path, bigtiff: bool, byteorder: str, channels: int, compressed: bool
) -> None:
    path = write_precision_tiff(
        tmp_path / "independent.tif",
        bigtiff=bigtiff,
        endian=byteorder,
        channels=channels,
        compressed=compressed,
    )
    before = sha256_file(path)
    result = read_tiff16(path)
    expected = np.array(
        [257, 258, 32769, 32770, 65534, 65535, 12345, 12346][: 2 * channels], dtype=np.uint16
    ).reshape(1, 2, channels)
    np.testing.assert_array_equal(result.pixels, expected)
    assert result.normalizations == ()
    assert sha256_file(path) == before


@pytest.mark.parametrize("channels", [1, 2, 3, 4])
@pytest.mark.parametrize("byteorder", ["<", ">"])
@pytest.mark.parametrize("bigtiff", [False, True])
def test_tiff_writer_preserves_native_samples_and_icc(
    tmp_path: Path, channels: int, byteorder: str, bigtiff: bool
) -> None:
    pixels = np.random.default_rng(2).integers(0, 65536, (7, 9, channels), dtype=np.uint16)
    icc = profile_bytes("display-p3") if channels >= 3 else None
    path = tmp_path / "output.tif"
    write_tiff16(path, Native16Image(pixels, icc), byteorder=byteorder, bigtiff=bigtiff)
    result = read_tiff16(path)
    np.testing.assert_array_equal(result.pixels, pixels)
    assert result.icc_profile == icc
    with tifffile.TiffFile(path) as document:
        page = document.pages[0]
        assert document.byteorder == byteorder
        assert document.is_bigtiff == bigtiff
        assert page.bitspersample == 16
        assert page.compression == 32946 or page.compression == 8
        assert not {270, 305, 306, 34665, 34853}.intersection(page.tags.keys())


@pytest.mark.parametrize("planar", [False, True])
@pytest.mark.parametrize("tiled", [False, True])
@pytest.mark.parametrize("compressed", [False, True])
def test_strips_tiles_and_separate_planes(
    tmp_path: Path, planar: bool, tiled: bool, compressed: bool
) -> None:
    pixels = np.random.default_rng(8).integers(0, 65536, (23, 29, 4), dtype=np.uint16)
    path = tmp_path / "layout.tif"
    tifffile.imwrite(
        path,
        np.moveaxis(pixels, -1, 0) if planar else pixels,
        photometric="rgb",
        planarconfig="separate" if planar else "contig",
        extrasamples="unassalpha",
        tile=(16, 16) if tiled else None,
        rowsperstrip=5 if not tiled else None,
        compression="deflate" if compressed else None,
        metadata=None,
    )
    np.testing.assert_array_equal(read_tiff16(path).pixels, pixels)


@pytest.mark.parametrize("orientation", range(1, 9))
def test_orientation_normalization_matches_independent_pillow_geometry(
    tmp_path: Path, orientation: int
) -> None:
    pixels = np.arange(6, dtype=np.uint16).reshape(2, 3, 1) * 257 + 1
    path = tmp_path / "oriented.tif"
    tifffile.imwrite(
        path,
        pixels[..., 0],
        photometric="minisblack",
        extratags=[(274, "H", 1, orientation, False)],
        metadata=None,
    )
    result = read_tiff16(path)
    # Use a PNG with the same orientation, avoiding TIFF decoder auto-orientation.
    reference = Image.fromarray(pixels[..., 0])
    reference.getexif()[274] = orientation
    np.testing.assert_array_equal(
        result.pixels[..., 0], np.asarray(ImageOps.exif_transpose(reference))
    )
    assert result.normalizations == (
        () if orientation == 1 else (f"orientation-{orientation}-to-top-left",)
    )


def test_associated_alpha_is_explicitly_normalized_without_source_mutation(tmp_path: Path) -> None:
    pixels = np.array(
        [[[0, 0, 0, 0], [1, 0, 1, 1], [8192, 16384, 32768, 32768], [258, 32769, 65535, 65535]]],
        dtype=np.uint16,
    )
    path = tmp_path / "associated.tif"
    tifffile.imwrite(path, pixels, photometric="rgb", extrasamples="assocalpha", metadata=None)
    before = sha256_file(path)
    result = read_tiff16(path)
    expected = np.array(
        [
            [
                [0, 0, 0, 0],
                [65535, 0, 65535, 1],
                [16384, 32768, 65535, 32768],
                [258, 32769, 65535, 65535],
            ]
        ],
        dtype=np.uint16,
    )
    np.testing.assert_array_equal(result.pixels, expected)
    assert result.normalizations == ("associated-alpha-to-straight-uint16",)
    assert sha256_file(path) == before
    assert resize_native16(result, width=8, height=2).image.normalizations == result.normalizations


@pytest.mark.parametrize(
    "failure",
    [
        "uint8",
        "float32",
        "multipage",
        "cmyk",
        "white-is-zero",
        "ambiguous-alpha",
        "invalid-associated",
        "orientation",
        "truncated",
    ],
)
def test_unsupported_or_ambiguous_sources_are_refused(tmp_path: Path, failure: str) -> None:
    path = tmp_path / "unsupported.tif"
    pixels = np.zeros((3, 5, 4), dtype=np.uint16)
    if failure == "uint8":
        pixels = pixels.astype(np.uint8)
    elif failure == "float32":
        pixels = pixels.astype(np.float32)
    if failure == "invalid-associated":
        pixels[..., 0] = 1
    if failure == "white-is-zero":
        tifffile.imwrite(path, pixels[..., 0], photometric="miniswhite", metadata=None)
    else:
        tifffile.imwrite(
            path,
            pixels,
            photometric="separated" if failure == "cmyk" else "rgb",
            extrasamples=None
            if failure == "cmyk"
            else "unspecified"
            if failure == "ambiguous-alpha"
            else "assocalpha"
            if failure == "invalid-associated"
            else "unassalpha",
            extratags=[(274, "H", 1, 9, False)] if failure == "orientation" else None,
            metadata=None,
        )
    if failure == "multipage":
        tifffile.imwrite(path, pixels, photometric="rgb", append=True)
    if failure == "truncated":
        path.write_bytes(path.read_bytes()[:-7])
    with pytest.raises(ValueError):
        read_tiff16(path)


def test_no_overwrite_and_no_symlink_following(tmp_path: Path) -> None:
    path = tmp_path / "existing.tif"
    path.write_bytes(b"keep")
    image = Native16Image(np.zeros((2, 2, 3), dtype=np.uint16), None)
    with pytest.raises(FileExistsError):
        write_tiff16(path, image)
    alias = tmp_path / "alias.tif"
    alias.symlink_to(path)
    with pytest.raises(FileExistsError):
        write_tiff16(alias, image)
    assert path.read_bytes() == b"keep"


def test_segment_allocation_is_checked_before_decoder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = write_precision_tiff(tmp_path / "oversize.tif")
    data = bytearray(path.read_bytes())
    count = struct.unpack_from("<H", data, 8)[0]
    for index in range(count):
        offset = 10 + index * 12
        if struct.unpack_from("<H", data, offset)[0] in {256, 257}:
            struct.pack_into("<I", data, offset + 8, 5000)
    path.write_bytes(data)

    def forbidden_decode(*args: object, **kwargs: object) -> None:
        raise AssertionError("pixel decoder must not run")

    monkeypatch.setattr(tifffile.TiffPage, "asarray", forbidden_decode)
    with pytest.raises(ValueError, match="geometry"):
        read_tiff16(path)


@pytest.mark.parametrize("byteorder", ["<", ">"])
def test_horizontal_predictor_preserves_uint16_samples(tmp_path: Path, byteorder: str) -> None:
    pixels = np.random.default_rng(14).integers(0, 65536, (17, 21, 3), dtype=np.uint16)
    path = tmp_path / "predicted.tif"
    tifffile.imwrite(
        path,
        pixels,
        photometric="rgb",
        compression="deflate",
        predictor=True,
        byteorder=byteorder,
        rowsperstrip=5,
        metadata=None,
    )
    np.testing.assert_array_equal(read_tiff16(path).pixels, pixels)


def test_deflate_payload_is_bounded_before_native_decoder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = write_precision_tiff(tmp_path / "compressed.tif", compressed=True)
    data = bytearray(path.read_bytes())
    count = struct.unpack_from("<H", data, 8)[0]
    entries = {
        struct.unpack_from("<H", data, 10 + index * 12)[0]: 10 + index * 12
        for index in range(count)
    }
    offset = struct.unpack_from("<I", data, entries[273] + 8)[0]
    payload = zlib.compress(b"\0" * 100000)
    struct.pack_into("<I", data, entries[279] + 8, len(payload))
    data[offset:] = payload
    path.write_bytes(data)

    def forbidden_decode(*args: object, **kwargs: object) -> None:
        raise AssertionError("native decoder must not allocate the expanded payload")

    monkeypatch.setattr(tifffile.TiffPage, "asarray", forbidden_decode)
    with pytest.raises(ValueError, match="bounded geometry"):
        read_tiff16(path)
