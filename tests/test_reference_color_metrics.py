from pathlib import Path

import numpy as np
from PIL import Image

from raster_upscale.metrics.reference import compute_reference_metrics


def test_identical_images_have_zero_color_diagnostics(tmp_path: Path) -> None:
    array = np.zeros((32, 48, 3), dtype=np.uint8)
    array[..., 0] = np.linspace(20, 220, 48, dtype=np.uint8)[None, :]
    array[..., 1] = 100
    array[..., 2] = 150
    output = tmp_path / "output.png"
    reference = tmp_path / "reference.png"
    Image.fromarray(array, mode="RGB").save(output)
    Image.fromarray(array, mode="RGB").save(reference)

    metrics = compute_reference_metrics(output, reference, include_lpips=False)

    assert metrics["reference_color_bias_magnitude_rgb"] == 0
    assert metrics["reference_luma_bias"] == 0
    assert metrics["reference_luma_mae"] == 0
    assert metrics["reference_chroma_mae"] == 0
    assert metrics["reference_clip_fraction_delta"] == 0
    assert metrics["reference_ssim"] == 1.0
    assert metrics["reference_psnr_db"] == 120.0


def test_channel_shift_is_reported_separately_from_texture_error(tmp_path: Path) -> None:
    reference_array = np.full((24, 40, 3), (80, 100, 120), dtype=np.uint8)
    output_array = reference_array.astype(np.int16)
    output_array[..., 0] += 10
    output_array[..., 2] -= 6
    output = tmp_path / "output.png"
    reference = tmp_path / "reference.png"
    Image.fromarray(output_array.astype(np.uint8), mode="RGB").save(output)
    Image.fromarray(reference_array, mode="RGB").save(reference)

    metrics = compute_reference_metrics(output, reference, include_lpips=False)

    assert metrics["reference_mean_bias_r"] == 10
    assert metrics["reference_mean_bias_g"] == 0
    assert metrics["reference_mean_bias_b"] == -6
    assert metrics["reference_color_bias_magnitude_rgb"] > 11
    assert metrics["reference_chroma_mae"] > 0
    assert 0.0 < metrics["reference_ssim"] < 1.0
