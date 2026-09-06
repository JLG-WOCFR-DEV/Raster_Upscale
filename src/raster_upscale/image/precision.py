from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from raster_upscale.image.png16 import MAX_NATIVE_PIXELS, Native16Png


@dataclass(frozen=True)
class PrecisionResize:
    image: Native16Png
    working_precision: str
    alpha_policy: str
    clipped_color_samples: int
    clipped_alpha_samples: int


def resize_native16(source: Native16Png, *, width: int, height: int) -> PrecisionResize:
    """Experimental encoded-space Lanczos, never an 8-bit Pillow RGB conversion.

    Each plane uses mode F. Alpha is premultiplied during filtering and unassociated
    at output. This does not linearize an ICC transfer curve or qualify any AI engine.
    """
    pixels = source.pixels
    if pixels.dtype != np.uint16 or pixels.ndim != 3 or pixels.shape[2] not in {1, 2, 3, 4}:
        raise ValueError("precision resize requires an HxWx(1–4) uint16 array")
    if (
        type(width) is not int
        or type(height) is not int
        or min(width, height, pixels.shape[0], pixels.shape[1]) < 1
        or max(width * height, pixels.shape[0] * pixels.shape[1]) > MAX_NATIVE_PIXELS
    ):
        raise ValueError("precision resize geometry must be positive and at most 16,777,216 pixels")
    if (height, width) == pixels.shape[:2]:
        return PrecisionResize(
            Native16Png(pixels.copy(), source.icc_profile), "uint16-identity", "unchanged", 0, 0
        )
    size = (width, height)
    color_count = pixels.shape[2] - int(source.has_alpha)
    output = np.empty((height, width, pixels.shape[2]), dtype=np.uint16)
    alpha_in: NDArray[np.float32] | None = None
    alpha_out: NDArray[np.float32] | None = None
    clipped_alpha = 0
    if source.has_alpha:
        alpha_in = pixels[..., -1].astype(np.float32) / np.float32(65535.0)
        raw_alpha = _resize_plane(alpha_in, size)
        clipped_alpha = int(np.count_nonzero((raw_alpha < 0) | (raw_alpha > 1)))
        alpha_out = np.clip(raw_alpha, 0, 1)
        output[..., -1] = np.rint(alpha_out * 65535.0).astype(np.uint16)
    clipped_color = 0
    for channel in range(color_count):
        plane = pixels[..., channel].astype(np.float32)
        if alpha_in is not None:
            plane *= alpha_in
        resized = _resize_plane(plane, size)
        if alpha_out is not None:
            # Divide by the filtered, unclipped coverage: clipping it first would
            # change the colour of constant-colour edges when Lanczos overshoots.
            visible = output[..., -1] > 0
            np.divide(resized, raw_alpha, out=resized, where=visible)
            resized[~visible] = 0
        clipped_color += int(np.count_nonzero((resized < 0) | (resized > 65535)))
        output[..., channel] = np.rint(np.clip(resized, 0, 65535)).astype(np.uint16)
    return PrecisionResize(
        Native16Png(output, source.icc_profile),
        "float32-planar-lanczos",
        "premultiplied-filter-straight-output" if source.has_alpha else "none",
        clipped_color,
        clipped_alpha,
    )


def _resize_plane(plane: NDArray[np.float32], size: tuple[int, int]) -> NDArray[np.float32]:
    with Image.fromarray(plane) as image:
        if image.mode != "F":
            raise ValueError("precision resize requires a float32 Pillow plane")
        with image.resize(size, Image.Resampling.LANCZOS) as resized:
            return np.array(resized, dtype=np.float32)
