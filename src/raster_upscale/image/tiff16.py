from __future__ import annotations

import io
import math
import zlib
from pathlib import Path
from typing import Literal

import numpy as np
import tifffile

from raster_upscale.image.native import MAX_NATIVE_PIXELS, Native16Image

_MAX_FILE_BYTES = 256 * 1024 * 1024
_MAX_ICC_BYTES = 4 * 1024 * 1024
_MAX_SEGMENTS = 65536


def read_tiff16(path: Path) -> Native16Image:
    """Read one bounded ordinary TIFF/BigTIFF image without 8-bit quantization.

    Snapshot bytes prevent races between segment validation and decoding. The
    supported codecs are raw and Deflate, with no/horizontal integer prediction.
    Unsupported containers and colour semantics fail before pixel allocation.
    """
    with path.open("rb") as stream:
        data = stream.read(_MAX_FILE_BYTES + 1)
    if len(data) > _MAX_FILE_BYTES:
        raise ValueError("native TIFF exceeds the 256 MiB input limit")
    if data[:4] not in {b"II*\0", b"MM\0*", b"II+\0", b"MM\0+"}:
        raise ValueError("native TIFF requires a classic TIFF or BigTIFF signature")
    with tifffile.TiffFile(
        io.BytesIO(data), _multifile=False, is_ome=False, is_imagej=False, is_shaped=False
    ) as document:
        try:
            page = document.pages[0]
        except IndexError as exc:
            raise ValueError("native TIFF has no image page") from exc
        if not isinstance(page, tifffile.TiffPage):
            raise ValueError("native TIFF requires a complete image page, not a frame reference")
        try:
            document.pages[1]
        except IndexError:
            pass
        else:
            raise ValueError("native TIFF accepts one image page only")
        if page.subifds or page.imagedepth != 1 or 50706 in page.tags:
            raise ValueError("native TIFF refuses pyramids, volumes and DNG")
        width, height, channels = page.imagewidth, page.imagelength, page.samplesperpixel
        if min(width, height) < 1 or width * height > MAX_NATIVE_PIXELS:
            raise ValueError("native TIFF geometry must be positive and at most 16,777,216 pixels")
        if channels not in {1, 2, 3, 4} or page.bitspersample != 16 or page.sampleformat != 1:
            raise ValueError("native TIFF requires uniform uint16 samples and 1–4 channels")
        if page.photometric != (2 if channels >= 3 else 1):
            raise ValueError("native TIFF accepts RGB or black-is-zero grayscale only")
        if page.planarconfig not in {1, 2}:
            raise ValueError("native TIFF requires contiguous or separate sample planes")
        alpha = channels in {2, 4}
        extras = tuple(int(value) for value in page.extrasamples)
        if (alpha and extras not in {(1,), (2,)}) or (not alpha and extras):
            raise ValueError("native TIFF requires explicitly associated or unassociated alpha")
        orientation_tag = page.tags.get(274)
        orientation = orientation_tag.value if orientation_tag else 1
        if not isinstance(orientation, int) or isinstance(orientation, bool):
            raise ValueError("native TIFF orientation must be one integer")
        if not 1 <= orientation <= 8:
            raise ValueError("native TIFF orientation must be 1–8")
        icc_tag = page.tags.get(34675)
        if icc_tag is not None and not 0 < icc_tag.count <= _MAX_ICC_BYTES:
            raise ValueError("native TIFF ICC profile exceeds its 4 MiB limit or is empty")
        icc = bytes(icc_tag.value) if icc_tag else None
        if icc is None and any(tag in page.tags for tag in (301, 318, 319)):
            raise ValueError(
                "native TIFF requires ICC when transfer/chromaticity tags would otherwise be lost"
            )
        _validate_segments(page, data)
        pixels = page.asarray(maxworkers=1)
        if pixels.dtype.kind != "u" or pixels.dtype.itemsize != 2:
            raise ValueError("native TIFF decoder did not return uint16 samples")
        if page.planarconfig == 2 and channels > 1:
            pixels = np.moveaxis(pixels, 0, -1)
        elif channels == 1:
            pixels = pixels.reshape(height, width, 1)
        if pixels.shape != (height, width, channels):
            raise ValueError("native TIFF decoded shape contradicts the declared geometry")
        pixels = np.array(pixels, dtype=np.uint16, order="C", copy=True)
    changes: list[str] = []
    if extras == (1,):
        coverage = pixels[..., -1].astype(np.uint32)
        colors = pixels[..., :-1].astype(np.uint32)
        if np.any(colors > coverage[..., None]):
            raise ValueError("native TIFF associated colour exceeds its alpha coverage")
        denominator = np.maximum(coverage, 1)[..., None]
        pixels[..., :-1] = ((colors * 65535 + coverage[..., None] // 2) // denominator).astype(
            np.uint16
        )
        changes.append("associated-alpha-to-straight-uint16")
    if orientation != 1:
        transforms = {
            2: lambda value: value[:, ::-1],
            3: lambda value: value[::-1, ::-1],
            4: lambda value: value[::-1],
            5: lambda value: value.transpose(1, 0, 2),
            6: lambda value: np.rot90(value, -1),
            7: lambda value: value.transpose(1, 0, 2)[::-1, ::-1],
            8: lambda value: np.rot90(value, 1),
        }
        pixels = transforms[orientation](pixels)
        changes.append(f"orientation-{orientation}-to-top-left")
    return Native16Image(np.ascontiguousarray(pixels), icc, tuple(changes))


def _validate_segments(page: tifffile.TiffPage, data: bytes) -> None:
    if page.compression not in {1, 8, 32946} or page.predictor not in {1, 2}:
        raise ValueError("native TIFF accepts only raw/Deflate and no/horizontal prediction")
    channels = page.samplesperpixel if page.planarconfig == 1 else 1
    planes = page.samplesperpixel if page.planarconfig == 2 else 1
    if page.is_tiled:
        if min(page.tilewidth, page.tilelength) < 1 or page.tiledepth != 1:
            raise ValueError("native TIFF tile geometry is invalid")
        per_plane = math.ceil(page.imagewidth / page.tilewidth) * math.ceil(
            page.imagelength / page.tilelength
        )
        maximum_bytes = page.tilewidth * page.tilelength * channels * 2
    else:
        if page.rowsperstrip < 1:
            raise ValueError("native TIFF rows per strip must be positive")
        per_plane = math.ceil(page.imagelength / page.rowsperstrip)
        maximum_bytes = min(page.rowsperstrip, page.imagelength) * page.imagewidth * channels * 2
    count = per_plane * planes
    if (
        maximum_bytes > MAX_NATIVE_PIXELS * 8
        or count > _MAX_SEGMENTS
        or len(page.dataoffsets) != count
        or len(page.databytecounts) != count
    ):
        raise ValueError("native TIFF segment counts or allocation exceed their bounds")
    for index, (offset, byte_count) in enumerate(
        zip(page.dataoffsets, page.databytecounts, strict=True)
    ):
        if offset <= 0 or byte_count <= 0 or offset + byte_count > len(data):
            raise ValueError("native TIFF segment points outside the snapshot or is sparse")
        expected = maximum_bytes
        if not page.is_tiled:
            row = (index % per_plane) * page.rowsperstrip
            expected = (
                min(page.rowsperstrip, page.imagelength - row) * page.imagewidth * channels * 2
            )
        if page.compression == 1:
            if byte_count != expected:
                raise ValueError("native TIFF raw segment size contradicts its geometry")
        else:
            decoder = zlib.decompressobj()
            try:
                decoded = decoder.decompress(data[offset : offset + byte_count], expected + 1)
            except zlib.error as exc:
                raise ValueError("native TIFF Deflate segment is invalid") from exc
            if (
                len(decoded) != expected
                or decoder.unconsumed_tail
                or decoder.unused_data
                or not decoder.eof
            ):
                raise ValueError("native TIFF Deflate segment does not match its bounded geometry")


def write_tiff16(
    path: Path,
    image: Native16Image,
    *,
    byteorder: Literal["<", ">"] = "<",
    bigtiff: bool = False,
) -> None:
    """Publish a new lossless, straight-alpha TIFF without copying private metadata."""
    pixels = image.pixels
    if pixels.dtype != np.uint16 or pixels.ndim != 3 or pixels.shape[2] not in {1, 2, 3, 4}:
        raise ValueError("native TIFF writer requires an HxWx(1–4) uint16 array")
    height, width, channels = pixels.shape
    if min(height, width) < 1 or width * height > MAX_NATIVE_PIXELS:
        raise ValueError("native TIFF geometry must be positive and at most 16,777,216 pixels")
    if byteorder not in {"<", ">"} or type(bigtiff) is not bool:
        raise ValueError("native TIFF byte order or container choice is invalid")
    if image.icc_profile is not None and not 0 < len(image.icc_profile) <= _MAX_ICC_BYTES:
        raise ValueError("native TIFF ICC profile exceeds its 4 MiB limit or is empty")
    buffer = io.BytesIO()
    tifffile.imwrite(
        buffer,
        pixels[..., 0] if channels == 1 else pixels,
        photometric="rgb" if channels >= 3 else "minisblack",
        planarconfig="contig",
        extrasamples="unassalpha" if channels in {2, 4} else None,
        compression="deflate",
        predictor=False,
        rowsperstrip=64,
        iccprofile=image.icc_profile,
        byteorder=byteorder,
        bigtiff=bigtiff,
        metadata=None,
        software=False,
    )
    payload = buffer.getvalue()
    if len(payload) > _MAX_FILE_BYTES:
        raise ValueError("native TIFF output exceeds the 256 MiB limit")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(payload)
