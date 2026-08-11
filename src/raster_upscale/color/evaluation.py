from __future__ import annotations

import io
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, cast

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageCms, features

from raster_upscale.color.schema import (
    ColorImageEvidence,
    ColorReferenceEvaluation,
    ColorReferenceMetrics,
)
from raster_upscale.image.io import ImageMetadata, inspect_image


def evaluate_color_reference(
    output_path: Path,
    reference_path: Path,
) -> ColorReferenceEvaluation:
    output_metadata = inspect_image(output_path)
    reference_metadata = inspect_image(reference_path)
    if (output_metadata.width, output_metadata.height) != (
        reference_metadata.width,
        reference_metadata.height,
    ):
        raise ValueError("color evaluation requires identical output/reference geometry")
    if output_metadata.mode != "RGB" or reference_metadata.mode != "RGB":
        raise ValueError("color protocol v1 accepts explicit 8-bit RGB images only")
    if output_metadata.bit_depth != 8 or reference_metadata.bit_depth != 8:
        raise ValueError("color protocol v1 refuses quantization of non-8-bit source pixels")

    with Image.open(output_path) as output_image, Image.open(reference_path) as reference_image:
        output_image.load()
        reference_image.load()
        output_profile = _embedded_profile(output_image, role="output")
        reference_profile = _embedded_profile(reference_image, role="reference")
        output_rgb = output_image.copy()
        reference_rgb = reference_image.copy()

    lab_profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("LAB", 5000))
    srgb_profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))
    output_lab = _transform(output_rgb, output_profile, lab_profile, output_mode="LAB")
    reference_lab = _transform(reference_rgb, reference_profile, lab_profile, output_mode="LAB")
    delta_e = delta_e_2000(_lab_array(output_lab), _lab_array(reference_lab))

    output_srgb = _transform(output_rgb, output_profile, srgb_profile, output_mode="RGB")
    reference_srgb = _transform(reference_rgb, reference_profile, srgb_profile, output_mode="RGB")
    output_encoded = np.asarray(output_srgb, dtype=np.float64) / 255.0
    reference_encoded = np.asarray(reference_srgb, dtype=np.float64) / 255.0
    output_linear = _srgb_to_linear(output_encoded)
    reference_linear = _srgb_to_linear(reference_encoded)
    difference = output_linear - reference_linear
    output_clip = float(np.mean(np.any((output_encoded <= 0) | (output_encoded >= 1), axis=2)))
    reference_clip = float(
        np.mean(np.any((reference_encoded <= 0) | (reference_encoded >= 1), axis=2))
    )

    return ColorReferenceEvaluation(
        created_at=datetime.now(UTC),
        transform_engine_version=features.version("littlecms2") or "unknown",
        output=_image_evidence("output", output_metadata, output_profile),
        reference=_image_evidence("reference", reference_metadata, reference_profile),
        metrics=ColorReferenceMetrics(
            delta_e_2000_mean=round(float(np.mean(delta_e)), 6),
            delta_e_2000_median=round(float(np.median(delta_e)), 6),
            delta_e_2000_p95=round(float(np.percentile(delta_e, 95)), 6),
            delta_e_2000_max=round(float(np.max(delta_e)), 6),
            linearized_srgb_mae=round(float(np.mean(np.abs(difference))), 8),
            linearized_srgb_rmse=round(float(math.sqrt(np.mean(np.square(difference)))), 8),
            srgb_clip_fraction_delta=round(output_clip - reference_clip, 8),
        ),
        limitations=[
            "The ImageCms transforms quantize their outputs to 8-bit Lab and sRGB.",
            "The linear metric is computed after gamut mapping to sRGB; it is not a full "
            "wide-gamut scene-linear comparison.",
            "Delta-E 2000 is descriptive and has no product acceptance threshold or human "
            "calibration in Raster_Upscale.",
            "Alpha is outside this color protocol and remains a separate transport metric.",
        ],
    )


def _embedded_profile(image: Image.Image, *, role: str) -> ImageCms.ImageCmsProfile:
    payload = image.info.get("icc_profile")
    if not isinstance(payload, bytes) or not payload:
        raise ValueError(f"color protocol v1 requires an embedded ICC profile on {role}")
    try:
        return ImageCms.ImageCmsProfile(io.BytesIO(payload))
    except (OSError, TypeError, ValueError) as exc:
        raise ValueError(f"color protocol v1 cannot open the {role} ICC profile") from exc


def _transform(
    image: Image.Image,
    source: ImageCms.ImageCmsProfile,
    destination: ImageCms.ImageCmsProfile,
    *,
    output_mode: str,
) -> Image.Image:
    transform = ImageCms.buildTransform(
        source,
        destination,
        "RGB",
        output_mode,
        renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
        flags=ImageCms.Flags.BLACKPOINTCOMPENSATION,
    )
    result = ImageCms.applyTransform(image, transform)
    if result is None:
        raise RuntimeError("ImageCms unexpectedly returned no transformed image")
    return result


def _image_evidence(
    role: Literal["output", "reference"],
    metadata: ImageMetadata,
    profile: ImageCms.ImageCmsProfile,
) -> ColorImageEvidence:
    if metadata.mode != "RGB" or metadata.bit_depth != 8 or metadata.icc_profile_sha256 is None:
        raise ValueError("color image evidence requires checked 8-bit RGB and ICC metadata")
    return ColorImageEvidence(
        role=role,
        sha256=metadata.sha256,
        width=metadata.width,
        height=metadata.height,
        mode=cast(Literal["RGB"], metadata.mode),
        bit_depth=cast(Literal[8], metadata.bit_depth),
        icc_profile_sha256=metadata.icc_profile_sha256,
        icc_profile_bytes=metadata.icc_profile_bytes,
        profile_description=ImageCms.getProfileDescription(profile).strip(),
        profile_color_space=str(profile.profile.xcolor_space).strip(),
        profile_connection_space=str(profile.profile.connection_space).strip(),
        profile_version=float(profile.profile.version),
    )


def _lab_array(image: Image.Image) -> np.ndarray:
    encoded = np.asarray(image, dtype=np.float64)
    result = np.empty_like(encoded)
    result[..., 0] = encoded[..., 0] * (100.0 / 255.0)
    # Pillow's NumPy representation for mode LAB exposes a/b as signed int8 stored in
    # uint8 (two's complement), even though getpixel() presents the offset-128 encoding.
    result[..., 1] = np.where(encoded[..., 1] < 128.0, encoded[..., 1], encoded[..., 1] - 256.0)
    result[..., 2] = np.where(encoded[..., 2] < 128.0, encoded[..., 2], encoded[..., 2] - 256.0)
    return result


def _srgb_to_linear(encoded: np.ndarray) -> np.ndarray:
    return np.where(
        encoded <= 0.04045,
        encoded / 12.92,
        np.power((encoded + 0.055) / 1.055, 2.4),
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
