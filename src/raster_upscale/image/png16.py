from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_PNG_COLOR_RGB = 2
MAX_NATIVE_PIXELS = 4096 * 4096
_MAX_FILE_BYTES = 256 * 1024 * 1024
_MAX_ICC_BYTES = 4 * 1024 * 1024


@dataclass(frozen=True)
class PngHeader:
    width: int
    height: int
    bit_depth: int
    color_type: int
    compression: int
    filter_method: int
    interlace: int

    @property
    def sample_count(self) -> int:
        if self.color_type == 0:
            return 1
        if self.color_type == 2:
            return 3
        if self.color_type == 4:
            return 2
        if self.color_type == 6:
            return 4
        raise ValueError(f"unsupported PNG color type {self.color_type}")


@dataclass(frozen=True)
class Rgb16Png:
    pixels: NDArray[np.uint16]
    icc_profile: bytes | None


@dataclass(frozen=True)
class Native16Png:
    """Straight-alpha, profile-encoded uint16 samples; no implicit colour conversion."""

    pixels: NDArray[np.uint16]
    icc_profile: bytes | None

    @property
    def has_alpha(self) -> bool:
        return self.pixels.shape[2] in {2, 4}


def read_png_header(path: Path) -> PngHeader | None:
    with path.open("rb") as stream:
        signature = stream.read(8)
        if signature != _PNG_SIGNATURE:
            return None
        length_bytes = stream.read(4)
        chunk_type = stream.read(4)
        if len(length_bytes) != 4 or chunk_type != b"IHDR":
            raise ValueError("PNG is missing a leading IHDR chunk")
        length = int.from_bytes(length_bytes, "big")
        if length != 13:
            raise ValueError("PNG IHDR chunk has an invalid size")
        payload = stream.read(13)
        if len(payload) != 13:
            raise ValueError("PNG IHDR chunk is truncated")
        width, height, bit_depth, color_type, compression, filter_method, interlace = struct.unpack(
            ">IIBBBBB", payload
        )
        return PngHeader(
            width=width,
            height=height,
            bit_depth=bit_depth,
            color_type=color_type,
            compression=compression,
            filter_method=filter_method,
            interlace=interlace,
        )


def declared_png_bit_depth(path: Path) -> int | None:
    header = read_png_header(path)
    return None if header is None else header.bit_depth


def write_rgb16_png(
    path: Path,
    pixels: NDArray[np.uint16],
    *,
    icc_profile: bytes | None = None,
) -> None:
    if pixels.ndim != 3 or pixels.shape[2] != 3:
        raise ValueError("16-bit RGB PNG writer requires an HxWx3 uint16 array")
    if pixels.dtype != np.uint16:
        raise ValueError("16-bit RGB PNG writer requires uint16 samples")
    write_png16(path, pixels, icc_profile=icc_profile)


def write_png16(
    path: Path,
    pixels: NDArray[np.uint16],
    *,
    icc_profile: bytes | None = None,
) -> None:
    if pixels.dtype != np.uint16 or pixels.ndim != 3 or pixels.shape[2] not in {1, 2, 3, 4}:
        raise ValueError("native PNG writer requires an HxWx(1–4) uint16 array")
    height, width, _ = pixels.shape
    _validate_geometry(width, height)
    if icc_profile is not None and not 0 < len(icc_profile) <= _MAX_ICC_BYTES:
        raise ValueError("embedded ICC profile must contain 1 byte to 4 MiB")
    color_type = {1: 0, 2: 4, 3: 2, 4: 6}[pixels.shape[2]]
    ihdr = struct.pack(">IIBBBBB", width, height, 16, color_type, 0, 0, 0)
    raw = bytearray()
    big_endian = np.ascontiguousarray(pixels.astype(">u2"))
    for row in big_endian:
        raw.append(0)
        raw.extend(row.tobytes())
    chunks = [_PNG_SIGNATURE, _chunk(b"IHDR", ihdr)]
    if icc_profile:
        chunks.append(_chunk(b"iCCP", b"embedded\x00\x00" + zlib.compress(icc_profile, 9)))
    chunks.append(_chunk(b"IDAT", zlib.compress(bytes(raw), 9)))
    chunks.append(_chunk(b"IEND", b""))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"".join(chunks))


def read_rgb16_png(path: Path) -> Rgb16Png:
    result = read_png16(path)
    if result.pixels.shape[2] != 3:
        raise ValueError("native 16-bit RGB PNG reader accepts only 16-bit RGB images")
    return Rgb16Png(result.pixels, result.icc_profile)


def read_png16(path: Path) -> Native16Png:
    header, icc_profile, image_data = _read_png_chunks(path)
    bytes_per_pixel = 2 * header.sample_count
    stride = header.width * bytes_per_pixel
    expected = header.height * (1 + stride)
    if len(image_data) != expected:
        raise ValueError("16-bit RGB PNG pixel payload does not match IHDR geometry")
    reconstructed = bytearray()
    previous = bytearray(stride)
    offset = 0
    for _ in range(header.height):
        filter_type = image_data[offset]
        offset += 1
        row = bytearray(image_data[offset : offset + stride])
        offset += stride
        _unfilter_row(filter_type, row, previous, bytes_per_pixel)
        reconstructed.extend(row)
        previous = row
    pixels = np.frombuffer(bytes(reconstructed), dtype=">u2").reshape(
        header.height, header.width, header.sample_count
    )
    return Native16Png(
        pixels=np.ascontiguousarray(pixels, dtype=np.uint16), icc_profile=icc_profile
    )


def _read_png_chunks(path: Path) -> tuple[PngHeader, bytes | None, bytes]:
    with path.open("rb") as stream:
        data = stream.read(_MAX_FILE_BYTES + 1)
    if len(data) > _MAX_FILE_BYTES:
        raise ValueError("native PNG file exceeds the 256 MiB limit")
    if not data.startswith(_PNG_SIGNATURE):
        raise ValueError("file is not a PNG image")
    cursor = len(_PNG_SIGNATURE)
    header: PngHeader | None = None
    icc_profile: bytes | None = None
    idat = bytearray()
    seen_iend = False
    seen_idat = False
    ended_idat = False
    has_color_hints = False
    while cursor < len(data):
        if cursor + 12 > len(data):
            raise ValueError("PNG chunk header is truncated")
        length = int.from_bytes(data[cursor : cursor + 4], "big")
        chunk_type = data[cursor + 4 : cursor + 8]
        if (
            not all(65 <= value <= 90 or 97 <= value <= 122 for value in chunk_type)
            or chunk_type[2] & 0x20
        ):
            raise ValueError("PNG chunk type is invalid")
        start = cursor + 8
        end = start + length
        if end + 4 > len(data):
            raise ValueError("PNG chunk payload is truncated")
        payload = data[start:end]
        crc = int.from_bytes(data[end : end + 4], "big")
        expected = zlib.crc32(chunk_type + payload) & 0xFFFFFFFF
        if crc != expected:
            raise ValueError(f"PNG chunk {chunk_type!r} failed CRC")
        if header is None and chunk_type != b"IHDR":
            raise ValueError("PNG must start with IHDR")
        if seen_idat and chunk_type != b"IDAT":
            ended_idat = True
        if chunk_type == b"IHDR":
            if header is not None:
                raise ValueError("PNG contains more than one IHDR chunk")
            if length != 13:
                raise ValueError("PNG IHDR chunk has an invalid size")
            width, height, bit_depth, color_type, compression, filter_method, interlace = (
                struct.unpack(">IIBBBBB", payload)
            )
            header = PngHeader(
                width=width,
                height=height,
                bit_depth=bit_depth,
                color_type=color_type,
                compression=compression,
                filter_method=filter_method,
                interlace=interlace,
            )
            _validate_geometry(width, height)
            if bit_depth != 16 or color_type not in {0, 2, 4, 6}:
                raise ValueError(
                    "native PNG reader accepts only 16-bit gray/RGB images with optional alpha"
                )
            if compression != 0 or filter_method != 0 or interlace != 0:
                raise ValueError(
                    "native PNG reader requires standard compression/filtering and no interlace"
                )
        elif chunk_type == b"iCCP":
            if icc_profile is not None or seen_idat:
                raise ValueError("PNG iCCP must occur once before IDAT")
            icc_profile = _decode_iccp(payload)
        elif chunk_type == b"IDAT":
            if ended_idat:
                raise ValueError("PNG IDAT chunks must be consecutive")
            seen_idat = True
            idat.extend(payload)
        elif chunk_type == b"IEND":
            if length or not seen_idat or end + 4 != len(data):
                raise ValueError("PNG IEND must be empty, final and follow IDAT")
            seen_iend = True
            cursor = end + 4
            break
        elif chunk_type in {
            b"tRNS",
            b"eXIf",
            b"acTL",
            b"fcTL",
            b"fdAT",
            b"cICP",
            b"mDCV",
            b"cLLI",
            b"sBIT",
        }:
            raise ValueError(
                f"native PNG reader refuses unsupported pixel semantics: {chunk_type!r}"
            )
        elif chunk_type in {b"gAMA", b"cHRM", b"sRGB"}:
            has_color_hints = True
        elif not chunk_type[0] & 0x20 and chunk_type != b"PLTE":
            raise ValueError(f"native PNG reader refuses unknown critical chunk: {chunk_type!r}")
        cursor = end + 4
    if header is None:
        raise ValueError("PNG is missing IHDR")
    if not seen_iend:
        raise ValueError("PNG is missing IEND")
    if has_color_hints and icc_profile is None:
        raise ValueError("native PNG reader requires ICC when colour hints would otherwise be lost")
    expected_bytes = header.height * (1 + header.width * header.sample_count * 2)
    image_data = _decompress_bounded(bytes(idat), expected_bytes, "IDAT")
    return header, icc_profile, image_data


def _decode_iccp(payload: bytes) -> bytes:
    separator = payload.find(b"\x00")
    if not 1 <= separator <= 79 or separator + 2 > len(payload):
        raise ValueError("PNG iCCP chunk is malformed")
    if payload[separator + 1] != 0:
        raise ValueError("PNG iCCP chunk uses an unsupported compression method")
    profile = _decompress_bounded(payload[separator + 2 :], _MAX_ICC_BYTES, "iCCP")
    if not profile:
        raise ValueError("PNG iCCP profile is empty")
    return profile


def _validate_geometry(width: int, height: int) -> None:
    if width < 1 or height < 1 or width * height > MAX_NATIVE_PIXELS:
        raise ValueError("native PNG geometry must be positive and at most 16,777,216 pixels")


def _decompress_bounded(data: bytes, limit: int, role: str) -> bytes:
    decoder = zlib.decompressobj()
    try:
        decoded = decoder.decompress(data, limit + 1)
    except zlib.error as exc:
        raise ValueError(f"PNG {role} stream is not valid zlib data") from exc
    if len(decoded) > limit or decoder.unconsumed_tail:
        raise ValueError(f"PNG {role} decompressed payload exceeds its limit")
    if not decoder.eof or decoder.unused_data:
        raise ValueError(f"PNG {role} must contain exactly one complete zlib stream")
    return decoded


def _chunk(tag: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)


def _unfilter_row(
    filter_type: int,
    row: bytearray,
    previous: bytearray,
    bytes_per_pixel: int,
) -> None:
    if filter_type == 0:
        return
    if filter_type == 1:
        for index in range(len(row)):
            left = row[index - bytes_per_pixel] if index >= bytes_per_pixel else 0
            row[index] = (row[index] + left) & 0xFF
        return
    if filter_type == 2:
        for index in range(len(row)):
            row[index] = (row[index] + previous[index]) & 0xFF
        return
    if filter_type == 3:
        for index in range(len(row)):
            left = row[index - bytes_per_pixel] if index >= bytes_per_pixel else 0
            row[index] = (row[index] + ((left + previous[index]) // 2)) & 0xFF
        return
    if filter_type == 4:
        for index in range(len(row)):
            left = row[index - bytes_per_pixel] if index >= bytes_per_pixel else 0
            up = previous[index]
            up_left = previous[index - bytes_per_pixel] if index >= bytes_per_pixel else 0
            row[index] = (row[index] + _paeth(left, up, up_left)) & 0xFF
        return
    raise ValueError(f"unsupported PNG filter type {filter_type}")


def _paeth(left: int, up: int, up_left: int) -> int:
    estimate = left + up - up_left
    distance_left = abs(estimate - left)
    distance_up = abs(estimate - up)
    distance_up_left = abs(estimate - up_left)
    if distance_left <= distance_up and distance_left <= distance_up_left:
        return left
    if distance_up <= distance_up_left:
        return up
    return up_left
