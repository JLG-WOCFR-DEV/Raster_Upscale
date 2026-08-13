from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, cast

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from raster_upscale.color.icc import (
    MatrixShaperProfile,
    parse_matrix_shaper,
    xyz_d50_to_lab,
    xyz_d50_to_linear_srgb,
)
from raster_upscale.color.schema import (
    ColorImageEvidence,
    ColorReferenceEvaluation,
    ColorReferenceMetrics,
)
from raster_upscale.image.io import ImageMetadata, inspect_image
from raster_upscale.image.png16 import read_rgb16_png

_TRANSFORM_ENGINE_VERSION = "matrix-shaper-v1"


@dataclass(frozen=True)
class _LoadedColorImage:
    role: Literal["output", "reference"]
    metadata: ImageMetadata
    pixels: NDArray[np.float64]
    profile: MatrixShaperProfile
    native_encoding: Literal["uint8", "uint16"]


def evaluate_color_reference(
    output_path: Path,
    reference_path: Path,
) -> ColorReferenceEvaluation:
    output = _load_color_image(output_path, role="output")
    reference = _load_color_image(reference_path, role="reference")
    if output.pixels.shape != reference.pixels.shape:
        raise ValueError("color evaluation requires identical output/reference geometry")

    output_xyz = output.profile.encoded_rgb_to_xyz_d50(output.pixels)
    reference_xyz = reference.profile.encoded_rgb_to_xyz_d50(reference.pixels)
    delta_e = delta_e_2000(xyz_d50_to_lab(output_xyz), xyz_d50_to_lab(reference_xyz))
    xyz_difference = output_xyz - reference_xyz
    output_srgb = xyz_d50_to_linear_srgb(output_xyz)
    reference_srgb = xyz_d50_to_linear_srgb(reference_xyz)
    srgb_difference = output_srgb - reference_srgb
    output_clip = float(np.mean(np.any((output_srgb <= 0.0) | (output_srgb >= 1.0), axis=2)))
    reference_clip = float(
        np.mean(np.any((reference_srgb <= 0.0) | (reference_srgb >= 1.0), axis=2))
    )

    return ColorReferenceEvaluation(
        created_at=datetime.now(UTC),
        protocol="icc-lab-d50-deltae00-v2",
        transform_engine="matrix-shaper-float64",
        transform_engine_version=_TRANSFORM_ENGINE_VERSION,
        rendering_intent="relative-colorimetric",
        lab_connection_space="CIELAB-D50-float64",
        linear_comparison_space="ICC-matrix-XYZ-D50-float64",
        transform_precision_status="float64-lab",
        output=_image_evidence(output),
        reference=_image_evidence(reference),
        metrics=ColorReferenceMetrics(
            delta_e_2000_mean=round(float(np.mean(delta_e)), 6),
            delta_e_2000_median=round(float(np.median(delta_e)), 6),
            delta_e_2000_p95=round(float(np.percentile(delta_e, 95)), 6),
            delta_e_2000_max=round(float(np.max(delta_e)), 6),
            xyz_d50_mae=round(float(np.mean(np.abs(xyz_difference))), 8),
            xyz_d50_rmse=round(float(math.sqrt(np.mean(np.square(xyz_difference)))), 8),
            linearized_srgb_mae=round(float(np.mean(np.abs(srgb_difference))), 8),
            linearized_srgb_rmse=round(float(math.sqrt(np.mean(np.square(srgb_difference)))), 8),
            srgb_clip_fraction_delta=round(output_clip - reference_clip, 8),
        ),
        limitations=[
            "The primary comparison is a float64 matrix-shaper transform to CIELAB D50.",
            "XYZ D50 is the wide-gamut linear metric; linearized sRGB remains a "
            "display-referred diagnostic and may clip out-of-gamut colors.",
            "Relative colorimetric is applied without black-point compensation.",
            "LUT-only ICC profiles are refused. Delta-E 2000 is descriptive and has no "
            "product acceptance threshold or human calibration in Raster_Upscale.",
            "Alpha is outside this color protocol and remains a separate transport metric.",
            "16-bit delivery and --color preserve|srgb stay disabled.",
        ],
    )


def delta_e_2000(
    first: NDArray[np.float64],
    second: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Vectorized CIEDE2000 using the reference constants from Sharma et al. (2005)."""
    first = np.asarray(first, dtype=np.float64)
    second = np.asarray(second, dtype=np.float64)
    if first.shape != second.shape or first.shape[-1:] != (3,):
        raise ValueError("CIEDE2000 inputs must share a final Lab axis of length three")

    l1, a1, b1 = np.moveaxis(first, -1, 0)
    l2, a2, b2 = np.moveaxis(second, -1, 0)
    c1 = np.hypot(a1, b1)
    c2 = np.hypot(a2, b2)
    c_bar = (c1 + c2) / 2.0
    c_bar7 = np.power(c_bar, 7)
    g = 0.5 * (1.0 - np.sqrt(c_bar7 / (c_bar7 + 25.0**7)))
    a1_prime = (1.0 + g) * a1
    a2_prime = (1.0 + g) * a2
    c1_prime = np.hypot(a1_prime, b1)
    c2_prime = np.hypot(a2_prime, b2)
    h1_prime = np.mod(np.degrees(np.arctan2(b1, a1_prime)), 360.0)
    h2_prime = np.mod(np.degrees(np.arctan2(b2, a2_prime)), 360.0)

    delta_l_prime = l2 - l1
    delta_c_prime = c2_prime - c1_prime
    delta_h_degrees = h2_prime - h1_prime
    delta_h_degrees = np.where(
        c1_prime * c2_prime == 0,
        0.0,
        np.where(
            np.abs(delta_h_degrees) <= 180.0,
            delta_h_degrees,
            np.where(delta_h_degrees > 180.0, delta_h_degrees - 360.0, delta_h_degrees + 360.0),
        ),
    )
    delta_h_prime = 2.0 * np.sqrt(c1_prime * c2_prime) * np.sin(np.radians(delta_h_degrees / 2.0))

    l_bar_prime = (l1 + l2) / 2.0
    c_bar_prime = (c1_prime + c2_prime) / 2.0
    h_sum = h1_prime + h2_prime
    h_difference = np.abs(h1_prime - h2_prime)
    h_bar_prime = np.where(
        c1_prime * c2_prime == 0,
        h_sum,
        np.where(
            h_difference <= 180.0,
            h_sum / 2.0,
            np.where(h_sum < 360.0, (h_sum + 360.0) / 2.0, (h_sum - 360.0) / 2.0),
        ),
    )
    t = (
        1.0
        - 0.17 * np.cos(np.radians(h_bar_prime - 30.0))
        + 0.24 * np.cos(np.radians(2.0 * h_bar_prime))
        + 0.32 * np.cos(np.radians(3.0 * h_bar_prime + 6.0))
        - 0.20 * np.cos(np.radians(4.0 * h_bar_prime - 63.0))
    )
    delta_theta = 30.0 * np.exp(-np.square((h_bar_prime - 275.0) / 25.0))
    c_bar_prime7 = np.power(c_bar_prime, 7)
    r_c = 2.0 * np.sqrt(c_bar_prime7 / (c_bar_prime7 + 25.0**7))
    s_l = 1.0 + (0.015 * np.square(l_bar_prime - 50.0)) / np.sqrt(
        20.0 + np.square(l_bar_prime - 50.0)
    )
    s_c = 1.0 + 0.045 * c_bar_prime
    s_h = 1.0 + 0.015 * c_bar_prime * t
    r_t = -np.sin(np.radians(2.0 * delta_theta)) * r_c
    l_term = delta_l_prime / s_l
    c_term = delta_c_prime / s_c
    h_term = delta_h_prime / s_h
    result = np.sqrt(
        np.square(l_term) + np.square(c_term) + np.square(h_term) + r_t * c_term * h_term
    )
    return cast(NDArray[np.float64], result)


def _load_color_image(path: Path, *, role: Literal["output", "reference"]) -> _LoadedColorImage:
    metadata = inspect_image(path)
    if metadata.mode != "RGB":
        raise ValueError("color protocol v2 accepts explicit RGB images only")
    if metadata.bit_depth not in {8, 16}:
        raise ValueError("color protocol v2 accepts 8-bit or 16-bit RGB images only")
    if metadata.icc_profile_sha256 is None or metadata.icc_profile_bytes < 1:
        raise ValueError(f"color protocol v2 requires an embedded ICC profile on {role}")

    if metadata.bit_depth == 16:
        png = read_rgb16_png(path)
        if png.icc_profile is None:
            raise ValueError(f"color protocol v2 requires an embedded ICC profile on {role}")
        profile_bytes = png.icc_profile
        encoded = png.pixels.astype(np.float64) / 65535.0
        native_encoding: Literal["uint8", "uint16"] = "uint16"
    else:
        with Image.open(path) as image:
            image.load()
            payload = image.info.get("icc_profile")
            if not isinstance(payload, bytes) or not payload:
                raise ValueError(f"color protocol v2 requires an embedded ICC profile on {role}")
            profile_bytes = payload
            encoded = np.asarray(image, dtype=np.float64) / 255.0
        native_encoding = "uint8"

    if encoded.ndim != 3 or encoded.shape[2] != 3:
        raise ValueError("color protocol v2 requires HxWx3 RGB samples")
    digest = hashlib.sha256(profile_bytes).hexdigest()
    if digest != metadata.icc_profile_sha256:
        raise ValueError(f"embedded ICC hash disagrees with image metadata for {role}")
    profile = parse_matrix_shaper(profile_bytes, sha256=digest)
    return _LoadedColorImage(
        role=role,
        metadata=metadata,
        pixels=encoded,
        profile=profile,
        native_encoding=native_encoding,
    )


def _image_evidence(image: _LoadedColorImage) -> ColorImageEvidence:
    metadata = image.metadata
    if metadata.mode != "RGB" or metadata.bit_depth not in {8, 16}:
        raise ValueError("color image evidence requires checked RGB and bit depth")
    if metadata.icc_profile_sha256 is None:
        raise ValueError("color image evidence requires an ICC hash")
    return ColorImageEvidence(
        role=image.role,
        sha256=metadata.sha256,
        width=metadata.width,
        height=metadata.height,
        mode="RGB",
        bit_depth=cast(Literal[8, 16], metadata.bit_depth),
        native_encoding=image.native_encoding,
        icc_profile_sha256=metadata.icc_profile_sha256,
        icc_profile_bytes=metadata.icc_profile_bytes,
        profile_description=image.profile.description,
        profile_color_space=image.profile.color_space,
        profile_connection_space=image.profile.connection_space,
        profile_version=image.profile.version,
        profile_class="matrix-shaper",
    )
