"""Source-redgradation cycle metrics."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

from raster_upscale.metrics.redgradation import compute_redgradation_metrics


def _make_pair(tmp: Path) -> tuple[Path, Path, Path]:
    reference = Image.new("RGB", (128, 96), (220, 210, 200))
    draw = ImageDraw.Draw(reference)
    draw.rectangle((10, 10, 50, 70), fill=(30, 40, 180))
    draw.ellipse((70, 20, 110, 70), fill=(200, 40, 40))
    ref_path = tmp / "reference.png"
    reference.save(ref_path)
    input_path = tmp / "input.png"
    reference.resize((64, 48), Image.Resampling.LANCZOS).save(input_path)
    # Perfect "upscale" for cycle test: just the reference itself
    return input_path, ref_path, ref_path


def test_perfect_cycle_low_error(tmp_path: Path) -> None:
    input_path, output_path, reference_path = _make_pair(tmp_path)
    metrics = compute_redgradation_metrics(
        output_path,
        input_path,
        reference_path=reference_path,
        kernels=("lanczos", "bicubic"),
    )
    assert metrics["redgrad_input_mae_rgb"] < 8.0
    assert metrics["redgrad_input_ssim"] > 0.9
    assert metrics["redgrad_ref_mae_rgb"] == 0.0
    assert metrics["redgrad_input_mae_std"] >= 0.0
    assert "lanczos" in metrics["redgrad_kernels"]


def test_hallucinated_noise_worse_than_clean(tmp_path: Path) -> None:
    reference = Image.new("RGB", (100, 80), (180, 180, 180))
    draw = ImageDraw.Draw(reference)
    draw.rectangle((20, 20, 80, 60), fill=(20, 20, 20))
    ref_path = tmp_path / "ref.png"
    reference.save(ref_path)
    input_path = tmp_path / "in.png"
    reference.resize((50, 40), Image.Resampling.LANCZOS).save(input_path)

    clean = ref_path
    noisy = tmp_path / "noisy.png"
    pixels = reference.copy()
    # inject structured high-frequency noise that conflicts with LR
    for y in range(0, 80, 2):
        for x in range(0, 100, 2):
            r, g, b = pixels.getpixel((x, y))
            pixels.putpixel((x, y), ((r + 80) % 256, g, b))
    pixels.save(noisy)

    clean_m = compute_redgradation_metrics(clean, input_path, kernels=("lanczos",))
    noisy_m = compute_redgradation_metrics(noisy, input_path, kernels=("lanczos",))
    assert noisy_m["redgrad_input_mae_rgb"] > clean_m["redgrad_input_mae_rgb"]
    assert noisy_m["redgrad_input_ssim"] < clean_m["redgrad_input_ssim"]
