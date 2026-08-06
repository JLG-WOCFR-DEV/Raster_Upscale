from pathlib import Path

from PIL import Image, ImageDraw

from raster_upscale.metrics.text import compute_text_structure_metrics


def test_identical_text_images_have_low_edge_error(tmp_path: Path) -> None:
    image = Image.new("RGB", (160, 80), "white")
    draw = ImageDraw.Draw(image)
    draw.text((10, 25), "Upscale Lab", fill="black")
    path = tmp_path / "text.png"
    image.save(path)

    metrics = compute_text_structure_metrics(path, path)
    assert metrics["text_edge_mae"] == 0
    assert metrics["text_stroke_edge_mae"] == 0
    assert metrics["text_edge_energy_ratio"] == 1.0


def test_blurred_text_increases_edge_error(tmp_path: Path) -> None:
    sharp = Image.new("L", (160, 80), 255)
    draw = ImageDraw.Draw(sharp)
    draw.text((8, 28), "Hello 123", fill=0)
    blur = sharp.resize((40, 20)).resize((160, 80))
    sharp_path = tmp_path / "sharp.png"
    blur_path = tmp_path / "blur.png"
    sharp.save(sharp_path)
    blur.save(blur_path)

    metrics = compute_text_structure_metrics(blur_path, sharp_path)
    assert metrics["text_edge_mae"] > 0
    assert metrics["text_stroke_coverage"] < 1.0
