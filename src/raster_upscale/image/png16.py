from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_PNG_COLOR_RGB = 2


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
        width, height, bit_depth, color_type, compression, filter_method, interlace = (
            struct.unpack(">IIBBBBB", payload)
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
    height, width, _ = pixels.shape
    if width < 1 or height < 1:
        raise ValueError("16-bit RGB PNG writer requires a positive geometry")
    ihdr = struct.pack(">IIBBBBB", width, height, 16, _PNG_COLOR_RGB, 0, 0, 0)
    raw = bytearray()
    big_endian = np.ascontiguousarray(pixels.astype(">u2"))
    for row in big_endian:
        raw.append(0)
        raw.extend(row.tobytes())
    chunks = [_PNG_SIGNATURE, _chunk(b"IHDR", ihdr)]
    if icc_profile:
        if not icc_profile:
            raise ValueError("embedded ICC profile must not be empty")
        chunks.append(_chunk(b"iCCP", b"embedded\x00\x00" + zlib.compress(icc_profile, 9)))
    chunks.append(_chunk(b"IDAT", zlib.compress(bytes(raw), 9)))
    chunks.append(_chunk(b"IEND", b""))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"".join(chunks))


def read_rgb16_png(path: Path) -> Rgb16Png:
    header, icc_profile, image_data = _read_png_chunks(path)
    if header.bit_depth != 16 or header.color_type != _PNG_COLOR_RGB:
        raise ValueError("native 16-bit RGB PNG reader accepts only 16-bit RGB images")
    if header.compression != 0 or header.filter_method != 0 or header.interlace != 0:
        raise ValueError("native 16-bit RGB PNG reader refuses compressed/filtered variants")
    bytes_per_pixel = 6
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
        header.height, header.width, 3
    )
    return Rgb16Png(pixels=np.ascontiguousarray(pixels, dtype=np.uint16), icc_profile=icc_profile)


def _read_png_chunks(path: Path) -> tuple[PngHeader, bytes | None, bytes]:
    data = path.read_bytes()
    if not data.startswith(_PNG_SIGNATURE):
        raise ValueError("file is not a PNG image")
    cursor = len(_PNG_SIGNATURE)
    header: PngHeader | None = None
    icc_profile: bytes | None = None
    idat = bytearray()
    seen_iend = False
    while cursor < len(data):
        if cursor + 12 > len(data):
            raise ValueError("PNG chunk header is truncated")
        length = int.from_bytes(data[cursor : cursor + 4], "big")
        chunk_type = data[cursor + 4 : cursor + 8]
        start = cursor + 8
        end = start + length
        if end + 4 > len(data):
            raise ValueError("PNG chunk payload is truncated")
        payload = data[start:end]
        crc = int.from_bytes(data[end : end + 4], "big")
        expected = zlib.crc32(chunk_type + payload) & 0xFFFFFFFF
        if crc != expected:
            raise ValueError(f"PNG chunk {chunk_type!r} failed CRC")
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
        elif chunk_type == b"iCCP":
            icc_profile = _decode_iccp(payload)
        elif chunk_type == b"IDAT":
            idat.extend(payload)
        elif chunk_type == b"IEND":
            seen_iend = True
            cursor = end + 4
            break
        cursor = end + 4
    if header is None:
        raise ValueError("PNG is missing IHDR")
    if not seen_iend:
        raise ValueError("PNG is missing IEND")
    try:
        image_data = zlib.decompress(bytes(idat))
    except zlib.error as exc:
        raise ValueError("PNG IDAT stream is not valid zlib data") from exc
    return header, icc_profile, image_data


def _decode_iccp(payload: bytes) -> bytes:
    separator = payload.find(b"\x00")
    if separator < 1 or separator + 2 > len(payload):
        raise ValueError("PNG iCCP chunk is malformed")
    if payload[separator + 1] != 0:
        raise ValueError("PNG iCCP chunk uses an unsupported compression method")
    try:
        profile = zlib.decompress(payload[separator + 2 :])
    except zlib.error as exc:
        raise ValueError("PNG iCCP profile is not valid zlib data") from exc
    if not profile:
        raise ValueError("PNG iCCP profile is empty")
    return profile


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
