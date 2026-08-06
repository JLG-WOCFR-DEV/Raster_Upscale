"""Source-redgradation consistency metrics (anti-hallucination proxy).

Downscales the high-resolution output back to the low-resolution input size
with one or more resampling kernels, then compares to the known input (and
optionally to a redgraded known reference).

- Lower ``redgrad_input_mae_*`` / higher ``redgrad_input_ssim_*`` ⇒ the upscale
  projects back to the LR source more faithfully (less contradictory detail).
- ``redgrad_input_mae_std`` across kernels is a cheap degradation-uncertainty
  band (not a calibrated statistical model).

These scores are lab diagnostics, not proof of perceptual quality alone.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from raster_upscale.metrics.reference import PERFECT_PSNR_DB, _ssim_rgb

_KERNELS: dict[str, Image.Resampling] = {
    "lanczos": Image.Resampling.LANCZOS,
    "bicubic": Image.Resampling.BICUBIC,
    "box": Image.Resampling.BOX,
}

DEFAULT_KERNELS: tuple[str, ...] = ("lanczos", "bicubic", "box")


def _resample(image: Image.Image, size: tuple[int, int], kernel: str) -> Image.Image:
    if kernel not in _KERNELS:
        raise ValueError(f"Unknown redgradation kernel {kernel!r}; choose from {sorted(_KERNELS)}")
    return image.convert("RGB").resize(size, _KERNELS[kernel])


def _pair_metrics(left: Image.Image, right: Image.Image) -> dict[str, float]:
    """MAE / PSNR / SSIM for two equal-size RGB images."""
    a = np.asarray(left.convert("RGB"), dtype=np.float32)
    b = np.asarray(right.convert("RGB"), dtype=np.float32)
    if a.shape != b.shape:
        raise ValueError(f"Size mismatch for redgradation pair: {a.shape} vs {b.shape}")
    diff = a - b
    mse = float(np.mean(np.square(diff)))
    mae = float(np.mean(np.abs(diff)))
    rmse = math.sqrt(mse)
    psnr = PERFECT_PSNR_DB if mse == 0 else 20.0 * math.log10(255.0 / rmse)
    ssim = float(_ssim_rgb(a, b))
    return {
        "mae": round(mae, 6),
        "psnr_db": round(psnr, 6),
        "ssim": round(ssim, 6),
    }


def compute_redgradation_metrics(
    output_path: Path,
    input_path: Path,
    *,
    reference_path: Path | None = None,
    kernels: tuple[str, ...] = DEFAULT_KERNELS,
) -> dict[str, Any]:
    """Compare redgraded output to the LR input (and optionally redgraded reference)."""
    if not kernels:
        raise ValueError("At least one redgradation kernel is required")

    with Image.open(output_path) as output_image, Image.open(input_path) as input_image:
        output_rgb = output_image.convert("RGB")
        input_rgb = input_image.convert("RGB")
        target_size = input_rgb.size
        if output_rgb.size[0] < target_size[0] or output_rgb.size[1] < target_size[1]:
            raise ValueError(
                "Output is smaller than input; cannot redgrade: "
                f"{output_rgb.size} vs {target_size}"
            )

        ref_rgb: Image.Image | None = None
        if reference_path is not None:
            with Image.open(reference_path) as reference_image:
                ref_rgb = reference_image.convert("RGB")
                if ref_rgb.size != output_rgb.size:
                    raise ValueError(
                        "Reference size must match output for redgradation: "
                        f"{ref_rgb.size} vs {output_rgb.size}"
                    )

        per_kernel_input: dict[str, dict[str, float]] = {}
        per_kernel_ref: dict[str, dict[str, float]] = {}
        for name in kernels:
            red_out = _resample(output_rgb, target_size, name)
            per_kernel_input[name] = _pair_metrics(red_out, input_rgb)
            if ref_rgb is not None:
                red_ref = _resample(ref_rgb, target_size, name)
                per_kernel_ref[name] = _pair_metrics(red_out, red_ref)

    # Primary kernel is the first listed (default: lanczos).
    primary = kernels[0]
    primary_in = per_kernel_input[primary]
    mae_values = [per_kernel_input[k]["mae"] for k in kernels]
    mae_mean = sum(mae_values) / len(mae_values)
    if len(mae_values) > 1:
        variance = sum((v - mae_mean) ** 2 for v in mae_values) / (len(mae_values) - 1)
        mae_std = math.sqrt(variance)
    else:
        mae_std = 0.0

    metrics: dict[str, Any] = {
        "redgrad_kernel_primary": primary,
        "redgrad_kernels": list(kernels),
        "redgrad_input_mae_rgb": primary_in["mae"],
        "redgrad_input_psnr_db": primary_in["psnr_db"],
        "redgrad_input_ssim": primary_in["ssim"],
        "redgrad_input_mae_mean": round(mae_mean, 6),
        "redgrad_input_mae_std": round(mae_std, 6),
        "redgrad_metric_backend": "downsample-cycle",
    }
    for name, scores in per_kernel_input.items():
        metrics[f"redgrad_input_mae_{name}"] = scores["mae"]
        metrics[f"redgrad_input_ssim_{name}"] = scores["ssim"]

    if per_kernel_ref:
        primary_ref = per_kernel_ref[primary]
        metrics["redgrad_ref_mae_rgb"] = primary_ref["mae"]
        metrics["redgrad_ref_psnr_db"] = primary_ref["psnr_db"]
        metrics["redgrad_ref_ssim"] = primary_ref["ssim"]
        for name, scores in per_kernel_ref.items():
            metrics[f"redgrad_ref_mae_{name}"] = scores["mae"]

    return metrics
