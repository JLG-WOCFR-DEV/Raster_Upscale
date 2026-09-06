from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from raster_upscale.color.linear import parse_linear_rgb_profile
from raster_upscale.image.native import MAX_NATIVE_PIXELS, Native16Image


@dataclass(frozen=True)
class PrecisionResize:
    image: Native16Image
    working_precision: str
    alpha_policy: str
    clipped_color_samples: int
    clipped_alpha_samples: int
    working_space: str = "profile-encoded"
    icc_profile_sha256: str | None = None
    curve_roundtrip_max_codes: float | None = None


def resize_native16(
    source: Native16Image,
    *,
    width: int,
    height: int,
    working_space: Literal["profile-encoded", "profile-linear-rgb"] = "profile-encoded",
) -> PrecisionResize:
    """Experimental planar Lanczos, never an 8-bit Pillow RGB conversion.

    Each plane uses mode F. Alpha is premultiplied during filtering and unassociated
    at output. Linear mode decodes/reencodes a validated RGB ICC matrix/TRC profile;
    it neither converts between profiles nor qualifies any AI engine.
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
    if working_space not in {"profile-encoded", "profile-linear-rgb"}:
        raise ValueError("unsupported precision working space")
    linear_profile = None
    if working_space == "profile-linear-rgb":
        if pixels.shape[2] not in {3, 4}:
            raise ValueError("linear ICC resampling requires RGB or RGBA samples")
        linear_profile = parse_linear_rgb_profile(source.icc_profile)
    profile_hash = linear_profile.profile.icc_sha256 if linear_profile else None
    curve_error = linear_profile.curve_roundtrip_max_codes if linear_profile else None
    if (height, width) == pixels.shape[:2]:
        return PrecisionResize(
            Native16Image(pixels.copy(), source.icc_profile, source.normalizations),
            "uint16-identity",
            "unchanged",
            0,
            0,
            working_space,
            profile_hash,
            curve_error,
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
        curve = linear_profile.profile.curves[channel] if linear_profile else None
        if curve is not None:
            plane = curve.decode(pixels[..., channel].astype(np.float64) / 65535.0).astype(
                np.float32
            )
        else:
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
        if curve is not None:
            bounds = curve.decode(np.array([0.0, 1.0], dtype=np.float64))
            clipped_color += int(np.count_nonzero((resized < bounds[0]) | (resized > bounds[1])))
            encoded = curve.encode(np.clip(resized.astype(np.float64), bounds[0], bounds[1]))
            if alpha_out is not None:
                encoded[output[..., -1] == 0] = 0
            output[..., channel] = np.rint(encoded * 65535.0).astype(np.uint16)
        else:
            clipped_color += int(np.count_nonzero((resized < 0) | (resized > 65535)))
            output[..., channel] = np.rint(np.clip(resized, 0, 65535)).astype(np.uint16)
    return PrecisionResize(
        Native16Image(output, source.icc_profile, source.normalizations),
        "float32-planar-lanczos",
        "premultiplied-filter-straight-output" if source.has_alpha else "none",
        clipped_color,
        clipped_alpha,
        working_space,
        profile_hash,
        curve_error,
    )


def _resize_plane(plane: NDArray[np.float32], size: tuple[int, int]) -> NDArray[np.float32]:
    with Image.fromarray(plane) as image:
        if image.mode != "F":
            raise ValueError("precision resize requires a float32 Pillow plane")
        with image.resize(size, Image.Resampling.LANCZOS) as resized:
            return np.array(resized, dtype=np.float32)
