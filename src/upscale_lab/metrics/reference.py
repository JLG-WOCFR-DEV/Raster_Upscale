from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageFilter

# Perfect-match PSNR ceiling used for aggregation-friendly finite scores.
PERFECT_PSNR_DB = 120.0


def compute_reference_metrics(
    output_path: Path,
    reference_path: Path,
    *,
    include_lpips: bool = False,
) -> dict[str, Any]:
    with Image.open(output_path) as output_image, Image.open(reference_path) as reference_image:
        output_rgb = output_image.convert("RGB")
        reference_rgb = reference_image.convert("RGB")
        if output_rgb.size != reference_rgb.size:
            raise ValueError(
                f"Output size {output_rgb.size} does not match reference size {reference_rgb.size}"
            )
        output = np.asarray(output_rgb, dtype=np.float32)
        reference = np.asarray(reference_rgb, dtype=np.float32)
        difference = output - reference
        mse = float(np.mean(np.square(difference)))
        mae = float(np.mean(np.abs(difference)))
        rmse = math.sqrt(mse)
        psnr = PERFECT_PSNR_DB if mse == 0 else 20.0 * math.log10(255.0 / rmse)
        ssim = _ssim_rgb(output, reference)
        output_edges = np.asarray(
            output_rgb.convert("L").filter(ImageFilter.FIND_EDGES),
            dtype=np.float32,
        )
        reference_edges = np.asarray(
            reference_rgb.convert("L").filter(ImageFilter.FIND_EDGES),
            dtype=np.float32,
        )
        edge_mae = float(np.mean(np.abs(output_edges - reference_edges)))
        channel_bias = np.mean(difference, axis=(0, 1))
        color_bias_magnitude = float(np.linalg.norm(channel_bias))
        output_luma = _luma(output)
        reference_luma = _luma(reference)
        luma_difference = output_luma - reference_luma
        output_chroma = _chroma(output)
        reference_chroma = _chroma(reference)
        chroma_mae = float(np.mean(np.abs(output_chroma - reference_chroma)))
        output_clip_fraction = float(
            np.mean(np.any((output <= 0.5) | (output >= 254.5), axis=2))
        )
        reference_clip_fraction = float(
            np.mean(np.any((reference <= 0.5) | (reference >= 254.5), axis=2))
        )
        alpha_mae: float | None = None
        if "A" in output_image.getbands() or "A" in reference_image.getbands():
            output_alpha = np.asarray(
                output_image.convert("RGBA").getchannel("A"),
                dtype=np.float32,
            )
            reference_alpha = np.asarray(
                reference_image.convert("RGBA").getchannel("A"),
                dtype=np.float32,
            )
            alpha_mae = float(np.mean(np.abs(output_alpha - reference_alpha)))

    metrics: dict[str, Any] = {
        "reference_mae_rgb": round(mae, 6),
        "reference_mse_rgb": round(mse, 6),
        "reference_rmse_rgb": round(rmse, 6),
        "reference_psnr_db": round(psnr, 6),
        "reference_ssim": round(ssim, 6),
        "reference_edge_mae": round(edge_mae, 6),
        "reference_mean_bias_r": round(float(channel_bias[0]), 6),
        "reference_mean_bias_g": round(float(channel_bias[1]), 6),
        "reference_mean_bias_b": round(float(channel_bias[2]), 6),
        "reference_color_bias_magnitude_rgb": round(color_bias_magnitude, 6),
        "reference_luma_bias": round(float(np.mean(luma_difference)), 6),
        "reference_luma_mae": round(float(np.mean(np.abs(luma_difference))), 6),
        "reference_chroma_mae": round(chroma_mae, 6),
        "reference_output_clip_fraction": round(output_clip_fraction, 8),
        "reference_clip_fraction_delta": round(
            output_clip_fraction - reference_clip_fraction,
            8,
        ),
    }
    if alpha_mae is not None:
        metrics["reference_alpha_mae"] = round(alpha_mae, 6)
    if include_lpips:
        metrics.update(compute_lpips_metrics(output_path, reference_path))
        metrics.update(compute_dists_metrics(output_path, reference_path))
    return metrics


_LPIPS_MODEL: Any | None = None
_DISTS_MODEL: Any | None = None


def compute_lpips_metrics(output_path: Path, reference_path: Path) -> dict[str, Any]:
    """Optional LPIPS (AlexNet). Returns {} when torch/lpips are unavailable."""
    global _LPIPS_MODEL
    try:
        import torch
        import lpips  # type: ignore[import-untyped]
    except Exception:
        return {}

    with Image.open(output_path) as output_image, Image.open(reference_path) as reference_image:
        output_rgb = output_image.convert("RGB")
        reference_rgb = reference_image.convert("RGB")
        if output_rgb.size != reference_rgb.size:
            raise ValueError(
                f"Output size {output_rgb.size} does not match reference size {reference_rgb.size}"
            )
        output = np.asarray(output_rgb, dtype=np.float32) / 255.0
        reference = np.asarray(reference_rgb, dtype=np.float32) / 255.0

    # LPIPS expects NCHW tensors in [-1, 1].
    def _to_tensor(array: np.ndarray) -> Any:
        tensor = torch.from_numpy(array).permute(2, 0, 1).unsqueeze(0).float()
        return tensor * 2.0 - 1.0

    if _LPIPS_MODEL is None:
        model = lpips.LPIPS(net="alex")
        model.eval()
        _LPIPS_MODEL = model
    with torch.inference_mode():
        value = float(
            _LPIPS_MODEL(_to_tensor(output), _to_tensor(reference)).item()
        )
    return {
        "reference_lpips_alex": round(value, 6),
        "reference_lpips_backend": "lpips/alex",
    }


def compute_dists_metrics(output_path: Path, reference_path: Path) -> dict[str, Any]:
    """Optional DISTS (structure/texture). Returns {} when DISTS_pytorch is unavailable."""
    global _DISTS_MODEL
    try:
        import torch
        from DISTS_pytorch import DISTS
    except Exception:
        return {}

    with Image.open(output_path) as output_image, Image.open(reference_path) as reference_image:
        output_rgb = output_image.convert("RGB")
        reference_rgb = reference_image.convert("RGB")
        if output_rgb.size != reference_rgb.size:
            raise ValueError(
                f"Output size {output_rgb.size} does not match reference size {reference_rgb.size}"
            )
        output = np.asarray(output_rgb, dtype=np.float32) / 255.0
        reference = np.asarray(reference_rgb, dtype=np.float32) / 255.0

    def _to_tensor(array: np.ndarray) -> Any:
        return torch.from_numpy(array).permute(2, 0, 1).unsqueeze(0).float()

    if _DISTS_MODEL is None:
        model = DISTS()
        model.eval()
        _DISTS_MODEL = model
    with torch.inference_mode():
        # DISTS returns a dissimilarity score (lower is better / closer).
        value = float(_DISTS_MODEL(_to_tensor(reference), _to_tensor(output)).item())
    return {
        "reference_dists": round(value, 6),
        "reference_dists_backend": "DISTS_pytorch",
    }


def _ssim_rgb(output: np.ndarray, reference: np.ndarray) -> float:
    """Mean SSIM over RGB channels with an 11×11 Gaussian window (Wang et al.)."""
    kernel = _gaussian_kernel_1d(11, 1.5)
    channels = [
        _ssim_channel(output[..., index], reference[..., index], kernel)
        for index in range(3)
    ]
    return float(sum(channels) / len(channels))


def _ssim_channel(
    output: np.ndarray,
    reference: np.ndarray,
    kernel_1d: np.ndarray,
) -> float:
    data_range = 255.0
    k1 = 0.01
    k2 = 0.03
    c1 = (k1 * data_range) ** 2
    c2 = (k2 * data_range) ** 2
    mu_x = _correlate_separable(output, kernel_1d)
    mu_y = _correlate_separable(reference, kernel_1d)
    mu_x2 = mu_x * mu_x
    mu_y2 = mu_y * mu_y
    mu_xy = mu_x * mu_y
    sigma_x2 = _correlate_separable(output * output, kernel_1d) - mu_x2
    sigma_y2 = _correlate_separable(reference * reference, kernel_1d) - mu_y2
    sigma_xy = _correlate_separable(output * reference, kernel_1d) - mu_xy
    numerator = (2 * mu_xy + c1) * (2 * sigma_xy + c2)
    denominator = (mu_x2 + mu_y2 + c1) * (sigma_x2 + sigma_y2 + c2)
    ssim_map = numerator / denominator
    return float(np.mean(ssim_map))


def _gaussian_kernel_1d(size: int, sigma: float) -> np.ndarray:
    coords = np.arange(size, dtype=np.float64) - (size - 1) / 2.0
    kernel = np.exp(-(coords**2) / (2 * sigma * sigma))
    return kernel / kernel.sum()


def _correlate_separable(image: np.ndarray, kernel_1d: np.ndarray) -> np.ndarray:
    pad = kernel_1d.size // 2
    data = image.astype(np.float64, copy=False)
    padded = np.pad(data, ((0, 0), (pad, pad)), mode="reflect")
    # Horizontal pass
    horizontal = np.zeros(data.shape, dtype=np.float64)
    for index, weight in enumerate(kernel_1d):
        horizontal += weight * padded[:, index : index + data.shape[1]]
    # Vertical pass
    padded_v = np.pad(horizontal, ((pad, pad), (0, 0)), mode="reflect")
    vertical = np.zeros(data.shape, dtype=np.float64)
    for index, weight in enumerate(kernel_1d):
        vertical += weight * padded_v[index : index + data.shape[0], :]
    return vertical


def _luma(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722


def _chroma(rgb: np.ndarray) -> np.ndarray:
    cb = -0.114572 * rgb[..., 0] - 0.385428 * rgb[..., 1] + 0.5 * rgb[..., 2]
    cr = 0.5 * rgb[..., 0] - 0.454153 * rgb[..., 1] - 0.045847 * rgb[..., 2]
    return np.stack((cb, cr), axis=2)
