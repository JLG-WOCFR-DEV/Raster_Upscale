from pathlib import Path

import numpy as np
from PIL import Image

from raster_upscale.metrics.reference import compute_reference_metrics


def test_ssim_is_high_for_mild_noise(tmp_path: Path) -> None:
    rng = np.random.default_rng(0)
    reference = rng.integers(40, 200, size=(64, 80, 3), dtype=np.uint8)
    noise = rng.integers(-8, 9, size=reference.shape, dtype=np.int16)
    output = np.clip(reference.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    out_path = tmp_path / "out.png"
    ref_path = tmp_path / "ref.png"
    Image.fromarray(output).save(out_path)
    Image.fromarray(reference).save(ref_path)

    metrics = compute_reference_metrics(out_path, ref_path, include_lpips=False)
    assert metrics["reference_ssim"] > 0.9
    assert metrics["reference_psnr_db"] > 25
