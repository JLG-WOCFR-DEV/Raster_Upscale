"""Deterministic Lanczos native16 run path, separate from uint8 adapters and AI workers."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from raster_upscale.image.io import ImageMetadata, inspect_image, sha256_file
from raster_upscale.image.native import Native16Image
from raster_upscale.image.png16 import read_png16, write_png16
from raster_upscale.image.precision import PrecisionResize, resize_native16
from raster_upscale.image.tiff16 import read_tiff16, write_tiff16

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


@dataclass(frozen=True)
class Native16LanczosResult:
    source: Native16Image
    resized: PrecisionResize
    normalized_path: Path
    output_png: Path
    output_tiff: Path
    normalized_metadata: ImageMetadata
    output_metadata: ImageMetadata
    warnings: tuple[str, ...]


def load_native16_source(path: Path) -> Native16Image:
    with path.open("rb") as stream:
        signature = stream.read(8)
    if signature == _PNG_SIGNATURE:
        return read_png16(path)
    return read_tiff16(path)


def execute_native16_lanczos_run(
    source_path: Path,
    source: Native16Image,
    *,
    source_sha256: str,
    width: int,
    height: int,
    normalized_path: Path,
    output_png: Path,
    output_tiff: Path,
) -> Native16LanczosResult:
    """Resize already-loaded uint16 RGB/RGBA samples and publish verified masters."""
    if source.pixels.shape[2] not in {3, 4}:
        raise ValueError("lanczos-native16 runs currently admit RGB/RGBA only")
    write_png16(normalized_path, source.pixels, icc_profile=source.icc_profile)
    _assert_native_roundtrip(normalized_path, source, reader=read_png16)
    resized = resize_native16(source, width=width, height=height)
    if sha256_file(source_path) != source_sha256:
        raise ValueError("native16 source changed while decoding or resizing")
    write_png16(output_png, resized.image.pixels, icc_profile=resized.image.icc_profile)
    write_tiff16(output_tiff, resized.image)
    _assert_native_roundtrip(output_png, resized.image, reader=read_png16)
    _assert_native_roundtrip(output_tiff, resized.image, reader=read_tiff16)
    if sha256_file(source_path) != source_sha256:
        raise ValueError("native16 source changed before publishing the run master")
    warnings = (
        "Lanczos native16 is deterministic planar resampling, not a learned restoration model.",
        "Working space is profile-encoded; linear ICC resampling remains export native16.",
        "JPEG/WebP deliveries stay refused for this master.",
    )
    return Native16LanczosResult(
        source=source,
        resized=resized,
        normalized_path=normalized_path,
        output_png=output_png,
        output_tiff=output_tiff,
        normalized_metadata=inspect_image(normalized_path),
        output_metadata=inspect_image(output_png),
        warnings=warnings,
    )


def _assert_native_roundtrip(
    path: Path,
    expected: Native16Image,
    *,
    reader: Callable[[Path], Native16Image],
) -> None:
    decoded = reader(path)
    if (
        not np.array_equal(decoded.pixels, expected.pixels)
        or decoded.icc_profile != expected.icc_profile
    ):
        raise ValueError(f"native16 output failed native sample/ICC verification: {path.name}")
