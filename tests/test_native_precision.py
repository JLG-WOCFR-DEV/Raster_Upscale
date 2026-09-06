from __future__ import annotations

import struct
import zlib
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from raster_upscale.color.chart import profile_bytes
from raster_upscale.image.png16 import (
    Native16Png,
    read_png16,
    read_rgb16_png,
    write_png16,
)
from raster_upscale.image.precision import resize_native16


def chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def encoded_png(pixels: np.ndarray, filter_type: int = 0, extra: bytes = b"") -> bytes:
    """Independent encoder exercises all five scanline filters, including 16-bit alpha."""
    height, width, channels = pixels.shape
    rows = pixels.astype(">u2").view(np.uint8).reshape(height, width * channels * 2)
    raw = bytearray()
    for y, row in enumerate(rows):
        raw.append(filter_type)
        for x, sample in enumerate(row):
            a = int(row[x - channels * 2]) if x >= channels * 2 else 0
            b = int(rows[y - 1, x]) if y else 0
            c = int(rows[y - 1, x - channels * 2]) if y and x >= channels * 2 else 0
            distances = [abs(b - c), abs(a - c), abs(a + b - 2 * c)]
            paeth = [a, b, c][distances.index(min(distances))]
            prediction = [0, a, b, (a + b) // 2, paeth][filter_type]
            raw.append((int(sample) - prediction) % 256)
    header = struct.pack(">IIBBBBB", width, height, 16, {1: 0, 2: 4, 3: 2, 4: 6}[channels], 0, 0, 0)
    compressed = zlib.compress(raw)
    mid = len(compressed) // 2
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + extra
        + chunk(b"IDAT", compressed[:mid])
        + chunk(b"IDAT", compressed[mid:])
        + chunk(b"IEND", b"")
    )


@pytest.mark.parametrize("channels", [1, 2, 3, 4])
@pytest.mark.parametrize("filter_type", range(5))
def test_native_reader_decodes_independent_filtered_samples(
    tmp_path: Path, channels: int, filter_type: int
) -> None:
    pixels = np.random.default_rng(17).integers(0, 65536, (5, 7, channels), dtype=np.uint16)
    profile = profile_bytes("display-p3") if channels >= 3 else None
    extra = chunk(b"iCCP", b"test\0\0" + zlib.compress(profile)) if profile else b""
    source = tmp_path / "external.png"
    source.write_bytes(encoded_png(pixels, filter_type, extra))
    decoded = read_png16(source)
    np.testing.assert_array_equal(decoded.pixels, pixels)
    assert decoded.icc_profile == profile
    assert decoded.has_alpha == (channels in {2, 4})


@pytest.mark.parametrize("channels", [1, 2, 3, 4])
def test_native_writer_samples_read_independently(tmp_path: Path, channels: int) -> None:
    pixels = np.random.default_rng(5).integers(0, 65536, (4, 6, channels), dtype=np.uint16)
    path = tmp_path / "written.png"
    write_png16(path, pixels)
    # Parse the produced bytes independently, not only through our matching reader.
    data = path.read_bytes()
    cursor = 8
    payload = bytearray()
    while cursor < len(data):
        length = int.from_bytes(data[cursor : cursor + 4], "big")
        kind = data[cursor + 4 : cursor + 8]
        if kind == b"IDAT":
            payload.extend(data[cursor + 8 : cursor + 8 + length])
        cursor += 12 + length
    rows = np.frombuffer(zlib.decompress(payload), dtype=np.uint8).reshape(4, 1 + 6 * channels * 2)
    assert not np.any(rows[:, 0])
    decoded = np.frombuffer(rows[:, 1:].tobytes(), dtype=">u2").reshape(pixels.shape)
    np.testing.assert_array_equal(decoded, pixels)
    with Image.open(path) as image:
        image.load()
        assert image.size == (6, 4)
        if channels == 1:
            np.testing.assert_array_equal(np.asarray(image), pixels[..., 0])


@pytest.mark.parametrize("channels", [1, 2, 3, 4])
def test_identity_preserves_every_bit_including_hidden_colour(channels: int) -> None:
    pixels = np.random.default_rng(0).integers(0, 65536, (4, 8, channels), dtype=np.uint16)
    if channels in {2, 4}:
        pixels[0, :, -1] = 0
    source = Native16Png(pixels, b"profile")
    result = resize_native16(source, width=8, height=4)
    np.testing.assert_array_equal(result.image.pixels, pixels)
    assert not np.shares_memory(result.image.pixels, pixels)
    assert result.working_precision == "uint16-identity"
    assert result.image.icc_profile == b"profile"


@pytest.mark.parametrize("channels", [1, 2, 3, 4])
@pytest.mark.parametrize("size", [(19, 13), (3, 2)])
def test_real_resampling_retains_low_bits_and_constant_coverage(
    channels: int, size: tuple[int, int]
) -> None:
    pixels = np.full((7, 11, channels), 258, dtype=np.uint16)
    if channels in {2, 4}:
        pixels[..., -1] = 32769
    expected = pixels[0, 0].copy()
    before = pixels.copy()
    result = resize_native16(Native16Png(pixels, b"icc"), width=size[0], height=size[1])
    np.testing.assert_array_equal(
        result.image.pixels, np.broadcast_to(expected, result.image.pixels.shape)
    )
    np.testing.assert_array_equal(pixels, before)
    assert result.image.icc_profile == b"icc"
    assert result.working_precision == "float32-planar-lanczos"


@pytest.mark.parametrize("alpha_value", [1, 32769, 65535])
def test_transparent_hidden_colour_does_not_bleed(alpha_value: int) -> None:
    pixels = np.zeros((4, 8, 4), dtype=np.uint16)
    pixels[:, :4] = [65535, 0, 0, 0]  # fully hidden red
    pixels[:, 4:] = [0, 32769, 0, alpha_value]
    result = resize_native16(Native16Png(pixels, None), width=24, height=8)
    output = result.image.pixels
    assert not np.any(output[..., [0, 2]])
    visible = output[..., -1] > 0
    assert np.any(visible)
    np.testing.assert_allclose(output[..., 1][visible], 32769, atol=1)
    assert not np.any(output[..., :3][~visible])
    assert result.alpha_policy == "premultiplied-filter-straight-output"


def lanczos_reference(values: np.ndarray, target: int) -> np.ndarray:
    """Float64 separable one-dimensional oracle, independent of Pillow's resizer."""
    source = len(values)
    scale = source / target
    support_scale = max(1.0, scale)
    output = []
    for index in range(target):
        center = (index + 0.5) * scale
        distance = (np.arange(source) + 0.5 - center) / support_scale
        weights = np.where(np.abs(distance) < 3, np.sinc(distance) * np.sinc(distance / 3), 0)
        output.append(np.sum(values * weights) / np.sum(weights))
    return np.array(output)


@pytest.mark.parametrize("target", [5, 31])
def test_gradient_agrees_with_float64_lanczos_oracle(target: int) -> None:
    values = np.array([257, 258, 259, 1001, 12345, 32769, 32770, 50001, 65534], dtype=np.uint16)
    pixels = values.reshape(1, -1, 1)
    result = resize_native16(Native16Png(pixels, None), width=target, height=1)
    expected = np.rint(np.clip(lanczos_reference(values.astype(np.float64), target), 0, 65535))
    np.testing.assert_allclose(result.image.pixels[0, :, 0], expected, atol=1)


@pytest.mark.parametrize("size", [(0, 1), (-1, 2), (5000, 5000), (True, 2), (2.5, 2)])
def test_invalid_geometry_refused(size: tuple[int, int]) -> None:
    with pytest.raises(ValueError, match="geometry"):
        resize_native16(
            Native16Png(np.zeros((2, 2, 3), dtype=np.uint16), None), width=size[0], height=size[1]
        )


@pytest.mark.parametrize("kind", [b"tRNS", b"eXIf", b"acTL", b"cICP", b"mDCV", b"cLLI", b"ABCD"])
def test_unimplemented_pixel_semantics_are_not_silently_discarded(
    tmp_path: Path, kind: bytes
) -> None:
    path = tmp_path / "unsupported.png"
    path.write_bytes(encoded_png(np.zeros((1, 1, 3), dtype=np.uint16), extra=chunk(kind, b"")))
    with pytest.raises(ValueError, match="refuses"):
        read_png16(path)


@pytest.mark.parametrize(
    "failure",
    ["crc", "trailing", "truncated", "excess-pixels", "double-zlib", "oversize", "interlace"],
)
def test_malformed_stream_is_refused(tmp_path: Path, failure: str) -> None:
    data = encoded_png(np.zeros((1, 1, 3), dtype=np.uint16))
    if failure == "crc":
        data = data[:-1] + bytes([data[-1] ^ 1])
    elif failure == "trailing":
        data += b"extra"
    elif failure == "truncated":
        data = data[:-5]
    elif failure in {"oversize", "interlace"}:
        header = struct.pack(
            ">IIBBBBB",
            5000 if failure == "oversize" else 1,
            5000 if failure == "oversize" else 1,
            16,
            2,
            0,
            0,
            int(failure == "interlace"),
        )
        data = data[:8] + chunk(b"IHDR", header) + data[33:]
    else:
        raw = zlib.compress(b"\0" * (8 if failure == "excess-pixels" else 7))
        if failure == "double-zlib":
            raw += zlib.compress(b"surplus")
        data = data[:33] + chunk(b"IDAT", raw) + chunk(b"IEND", b"")
    path = tmp_path / "malformed.png"
    path.write_bytes(data)
    with pytest.raises(ValueError):
        read_png16(path)


def test_rgb_only_colour_protocol_still_refuses_alpha(tmp_path: Path) -> None:
    path = tmp_path / "alpha.png"
    write_png16(path, np.zeros((1, 1, 4), dtype=np.uint16))
    with pytest.raises(ValueError, match="only 16-bit RGB"):
        read_rgb16_png(path)


@pytest.mark.parametrize("kind", [b"gAMA", b"cHRM", b"sRGB"])
def test_colour_hints_without_icc_are_not_lost(tmp_path: Path, kind: bytes) -> None:
    path = tmp_path / "hints.png"
    path.write_bytes(encoded_png(np.zeros((1, 1, 3), dtype=np.uint16), extra=chunk(kind, b"\0")))
    with pytest.raises(ValueError, match="requires ICC"):
        read_png16(path)


def test_icc_decompression_is_bounded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("raster_upscale.image.png16._MAX_ICC_BYTES", 16)
    path = tmp_path / "profile.png"
    path.write_bytes(
        encoded_png(
            np.zeros((1, 1, 3), dtype=np.uint16),
            extra=chunk(b"iCCP", b"test\0\0" + zlib.compress(b"x" * 17)),
        )
    )
    with pytest.raises(ValueError, match="limit"):
        read_png16(path)


def test_precision_protocol_emits_reopenable_evidence_and_refuses_overwrite(tmp_path: Path) -> None:
    from scripts.evaluate_native_precision import evaluate_native_precision

    destination = tmp_path / "evidence"
    report = evaluate_native_precision(destination)
    assert report["qualification_status"] == "experimental-core-only"
    assert len(report["observations"]) == 24
    for row in report["observations"]:
        assert all(row["checks"].values())
        assert row["color_samples_outside_8bit_expansion_grid"] > 0
        assert row["identity_samples_equal"] is not False
        assert (destination / row["output"]).is_file()
    before = (destination / "native-precision.json").read_bytes()
    with pytest.raises(FileExistsError):
        evaluate_native_precision(destination)
    assert (destination / "native-precision.json").read_bytes() == before


@pytest.mark.parametrize("size", [(4, 3), (19, 13)])
def test_two_dimensional_filter_matches_separable_float64_reference(size: tuple[int, int]) -> None:
    pixels = np.random.default_rng(17).integers(8000, 54000, (7, 9, 3), dtype=np.uint16)
    result = resize_native16(Native16Png(pixels, None), width=size[0], height=size[1])
    for channel in range(3):
        horizontal = np.array(
            [lanczos_reference(row.astype(np.float64), size[0]) for row in pixels[..., channel]]
        )
        reference = np.array([lanczos_reference(column, size[1]) for column in horizontal.T]).T
        np.testing.assert_allclose(
            result.image.pixels[..., channel], np.rint(np.clip(reference, 0, 65535)), atol=1
        )


@pytest.mark.parametrize("kind", ["uint8", "float32", "empty", "no-channel", "five-channels"])
def test_invalid_native_pixels_are_refused_before_file_creation(tmp_path: Path, kind: str) -> None:
    arrays = {
        "uint8": np.zeros((1, 1, 3), dtype=np.uint8),
        "float32": np.zeros((1, 1, 3), dtype=np.float32),
        "empty": np.zeros((0, 1, 3), dtype=np.uint16),
        "no-channel": np.zeros((1, 1), dtype=np.uint16),
        "five-channels": np.zeros((1, 1, 5), dtype=np.uint16),
    }
    pixels = arrays[kind]
    destination = tmp_path / "new/invalid.png"
    with pytest.raises(ValueError):
        write_png16(destination, pixels)
    with pytest.raises(ValueError):
        resize_native16(Native16Png(pixels, None), width=2, height=2)
    assert not destination.parent.exists()


@pytest.mark.parametrize(
    "failure",
    [
        "duplicate-icc",
        "late-icc",
        "split-idat",
        "leading-idat",
        "no-idat",
        "short-pixels",
        "invalid-filter",
    ],
)
def test_png_chunk_order_and_exact_pixel_payload_are_enforced(tmp_path: Path, failure: str) -> None:
    header = encoded_png(np.zeros((1, 1, 3), dtype=np.uint16))[:33]
    profile = chunk(b"iCCP", b"profile\0\0" + zlib.compress(b"icc"))
    idat = chunk(b"IDAT", zlib.compress(b"\0" * 7))
    cases = {
        "duplicate-icc": header + profile + profile + idat,
        "late-icc": header + idat + profile,
        "split-idat": header + idat + chunk(b"tEXt", b"label\0text") + chunk(b"IDAT", b""),
        "leading-idat": header[:8] + idat + header[8:],
        "no-idat": header,
        "short-pixels": header + chunk(b"IDAT", zlib.compress(b"\0" * 6)),
        "invalid-filter": header + chunk(b"IDAT", zlib.compress(b"\x05" + b"\0" * 6)),
    }
    path = tmp_path / "invalid.png"
    path.write_bytes(cases[failure] + chunk(b"IEND", b""))
    with pytest.raises(ValueError):
        read_png16(path)
