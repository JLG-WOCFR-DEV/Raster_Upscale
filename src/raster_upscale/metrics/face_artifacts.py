"""Portrait / face-crop artifact proxies (no neural face model required).

Compares an output ROI to a known-reference ROI of the same size. Designed for
synthetic and real portrait crops already extracted by the lab ROI pipeline.

Metrics (lower is usually better unless noted):

- ``face_art_residual_hf`` — high-pass residual energy (invented/missing texture)
- ``face_art_oversharpen`` — excess Laplacian variance vs reference (ringing/harsh)
- ``face_art_oversmooth`` — Laplacian deficit vs reference (plastic/waxy skin)
- ``face_art_chroma_mae`` — chroma residual magnitude
- ``face_art_clip_delta`` — extra clipped pixels vs reference
- ``face_art_index`` — composite 0…~ (lower better): blend of the above

These are lab diagnostics, not a medical or forensic artifact detector.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageFilter

from raster_upscale.metrics.analysis import evaluate_profile_composite
from raster_upscale.metrics.registry import default_metric_registry


def _luma(rgb: np.ndarray) -> np.ndarray:
    return 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]


def _chroma(rgb: np.ndarray) -> np.ndarray:
    luma = _luma(rgb)[..., None]
    return rgb - luma


def _laplacian_var(luma: np.ndarray) -> float:
    # discrete 3x3 Laplacian variance as a sharpness proxy
    kernel = np.array([[0, 1, 0], [1, -4, 1], [0, 1, 0]], dtype=np.float32)
    padded = np.pad(luma, 1, mode="edge")
    # separable-ish convolution via sliding window
    acc = (
        kernel[0, 1] * padded[:-2, 1:-1]
        + kernel[1, 0] * padded[1:-1, :-2]
        + kernel[1, 1] * padded[1:-1, 1:-1]
        + kernel[1, 2] * padded[1:-1, 2:]
        + kernel[2, 1] * padded[2:, 1:-1]
    )
    return float(np.var(acc))


def _highpass(luma: np.ndarray, radius: int = 2) -> np.ndarray:
    image = Image.fromarray(np.clip(luma, 0, 255).astype(np.uint8), mode="L")
    blur = image.filter(ImageFilter.GaussianBlur(radius=radius))
    low = np.asarray(blur, dtype=np.float32)
    return luma - low


def compute_face_artifact_metrics(
    output_path: Path,
    reference_path: Path,
) -> dict[str, Any]:
    """Score structural/color artifacts on a face-oriented ROI pair."""
    with Image.open(output_path) as output_image, Image.open(reference_path) as reference_image:
        output_rgb = output_image.convert("RGB")
        reference_rgb = reference_image.convert("RGB")
        if output_rgb.size != reference_rgb.size:
            raise ValueError(
                f"Output size {output_rgb.size} does not match reference size "
                f"{reference_rgb.size}"
            )
        output = np.asarray(output_rgb, dtype=np.float32)
        reference = np.asarray(reference_rgb, dtype=np.float32)

    out_l = _luma(output)
    ref_l = _luma(reference)
    residual_l = out_l - ref_l

    # High-pass residual energy (texture not explained by a blurry match)
    hp_res = _highpass(residual_l, radius=2)
    residual_hf = float(np.mean(np.abs(hp_res)))

    lap_out = _laplacian_var(out_l)
    lap_ref = _laplacian_var(ref_l)
    if lap_ref > 1e-6:  # noqa: SIM108 - nested fallback is clearer expanded
        lap_ratio = lap_out / lap_ref
    else:
        lap_ratio = 1.0 if lap_out < 1e-6 else float("inf")
    oversharpen = max(0.0, lap_ratio - 1.0)
    oversmooth = max(0.0, 1.0 - min(lap_ratio, 1.0)) if lap_ratio != float("inf") else 0.0
    if lap_ratio == float("inf"):
        oversharpen = 10.0

    chroma_mae = float(np.mean(np.abs(_chroma(output) - _chroma(reference))))

    out_clip = float(np.mean(np.any((output <= 0.5) | (output >= 254.5), axis=2)))
    ref_clip = float(np.mean(np.any((reference <= 0.5) | (reference >= 254.5), axis=2)))
    clip_delta = max(0.0, out_clip - ref_clip)

    # Edge map residual (ringing / misplaced contours)
    out_edges = np.asarray(
        Image.fromarray(out_l.astype(np.uint8), mode="L").filter(ImageFilter.FIND_EDGES),
        dtype=np.float32,
    )
    ref_edges = np.asarray(
        Image.fromarray(ref_l.astype(np.uint8), mode="L").filter(ImageFilter.FIND_EDGES),
        dtype=np.float32,
    )
    edge_mae = float(np.mean(np.abs(out_edges - ref_edges)))

    composite_values = {
        "face_art_residual_hf": residual_hf,
        "face_art_oversharpen": float(oversharpen),
        "face_art_oversmooth": float(oversmooth),
        "face_art_chroma_mae": chroma_mae,
        "face_art_edge_mae": edge_mae,
        "face_art_clip_delta": clip_delta,
    }
    metrics = {
        "face_art_residual_hf": round(residual_hf, 6),
        "face_art_oversharpen": round(float(oversharpen), 6),
        "face_art_oversmooth": round(float(oversmooth), 6),
        "face_art_laplacian_ratio": round(float(lap_ratio) if lap_ratio != float("inf") else 999.0, 6),
        "face_art_chroma_mae": round(chroma_mae, 6),
        "face_art_clip_delta": round(clip_delta, 8),
        "face_art_edge_mae": round(edge_mae, 6),
        "face_art_backend": "roi-structural-proxy",
    }
    profile = default_metric_registry().profile("portrait-artifact-v1")
    composite = evaluate_profile_composite(profile, composite_values)
    return {
        **metrics,
        "face_art_index": composite["value"],
        "face_art_index_profile": composite["profile_id"],
        "face_art_index_components": composite["components"],
    }
