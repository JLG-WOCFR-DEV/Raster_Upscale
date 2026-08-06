"""Face-artifact structural proxies on synthetic crops."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from raster_upscale.metrics.face_artifacts import compute_face_artifact_metrics


def _face_crop(path: Path, *, noise: bool = False, blur: bool = False) -> None:
    image = Image.new("RGB", (96, 112), (50, 45, 55))
    draw = ImageDraw.Draw(image)
    draw.ellipse((18, 12, 78, 90), fill=(205, 165, 140))
    draw.ellipse((32, 40, 42, 50), fill=(35, 30, 30))
    draw.ellipse((54, 40, 64, 50), fill=(35, 30, 30))
    draw.arc((36, 58, 60, 78), start=15, end=165, fill=(130, 70, 70), width=2)
    if blur:
        image = image.filter(ImageFilter.GaussianBlur(radius=2.5))
    if noise:
        pixels = image.load()
        assert pixels is not None
        for y in range(0, 112, 1):
            for x in range(0, 96, 1):
                if (x + y) % 3 == 0:
                    r, g, b = pixels[x, y]
                    pixels[x, y] = (min(255, r + 40), g, b)
    image.save(path)


def test_identical_crop_near_zero_index(tmp_path: Path) -> None:
    path = tmp_path / "face.png"
    _face_crop(path)
    metrics = compute_face_artifact_metrics(path, path)
    assert metrics["face_art_residual_hf"] == 0
    assert metrics["face_art_index"] == 0
    assert metrics["face_art_oversharpen"] == 0
    assert metrics["face_art_oversmooth"] == 0


def test_noise_raises_residual_and_index(tmp_path: Path) -> None:
    ref = tmp_path / "ref.png"
    noisy = tmp_path / "noisy.png"
    _face_crop(ref)
    _face_crop(noisy, noise=True)
    clean = compute_face_artifact_metrics(ref, ref)
    bad = compute_face_artifact_metrics(noisy, ref)
    assert bad["face_art_residual_hf"] > clean["face_art_residual_hf"]
    assert bad["face_art_index"] > clean["face_art_index"]


def test_blur_raises_oversmooth(tmp_path: Path) -> None:
    ref = tmp_path / "ref.png"
    soft = tmp_path / "soft.png"
    _face_crop(ref)
    _face_crop(soft, blur=True)
    metrics = compute_face_artifact_metrics(soft, ref)
    assert metrics["face_art_oversmooth"] > 0.05
    assert metrics["face_art_index"] > 0
