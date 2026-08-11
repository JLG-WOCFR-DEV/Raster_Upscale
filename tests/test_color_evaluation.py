from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageCms

from raster_upscale.color.evaluation import _lab_array, delta_e_2000, evaluate_color_reference


def _profiled_rgb(path: Path, pixels: np.ndarray) -> Path:
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    Image.fromarray(pixels.astype(np.uint8), mode="RGB").save(path, icc_profile=profile)
    return path


def test_ciede2000_matches_sharma_reference_pairs() -> None:
    first = np.array(
        [
            [50.0, 2.6772, -79.7751],
            [50.0, 3.1571, -77.2803],
            [50.0, 2.8361, -74.0200],
            [50.0, -1.3802, -84.2814],
        ],
        dtype=np.float64,
    )
    second = np.array(
        [
            [50.0, 0.0, -82.7485],
            [50.0, 0.0, -82.7485],
            [50.0, 0.0, -82.7485],
            [50.0, 0.0, -82.7485],
        ],
        dtype=np.float64,
    )

    observed = delta_e_2000(first, second)

    np.testing.assert_allclose(observed, [2.0425, 2.8615, 3.4412, 1.0], atol=5e-5)
    np.testing.assert_allclose(delta_e_2000(second, first), observed, atol=1e-12)


def test_pillow_lab_numpy_encoding_is_decoded_as_signed_channels() -> None:
    source = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))
    lab = ImageCms.ImageCmsProfile(ImageCms.createProfile("LAB", 5000))
    transform = ImageCms.buildTransform(
        source,
        lab,
        "RGB",
        "LAB",
        renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
    )
    red = ImageCms.applyTransform(Image.new("RGB", (1, 1), (255, 0, 0)), transform)
    green = ImageCms.applyTransform(Image.new("RGB", (1, 1), (0, 255, 0)), transform)
    assert red is not None and green is not None

    red_lab = _lab_array(red)[0, 0]
    green_lab = _lab_array(green)[0, 0]

    assert red_lab[1] > 70 and red_lab[2] > 60
    assert green_lab[1] < -70 and green_lab[2] > 70


def test_profiled_identical_images_have_zero_color_difference(tmp_path: Path) -> None:
    pixels = np.zeros((12, 16, 3), dtype=np.uint8)
    pixels[..., 0] = np.arange(16, dtype=np.uint8)[None, :] * 12
    pixels[..., 1] = 100
    pixels[..., 2] = 180
    output = _profiled_rgb(tmp_path / "output.png", pixels)
    reference = _profiled_rgb(tmp_path / "reference.png", pixels)

    record = evaluate_color_reference(output, reference)

    assert record.qualification_status == "exploratory"
    assert record.transform_precision_status == "quantized-8-bit"
    assert record.metrics.delta_e_2000_mean == 0
    assert record.metrics.delta_e_2000_max == 0
    assert record.metrics.linearized_srgb_rmse == 0
    assert record.output.icc_profile_sha256 == record.reference.icc_profile_sha256
    assert "sRGB" in record.output.profile_description


def test_profiled_channel_shift_is_visible_in_lab_and_linear_srgb(tmp_path: Path) -> None:
    reference_pixels = np.full((10, 14, 3), (80, 100, 120), dtype=np.uint8)
    output_pixels = reference_pixels.copy()
    output_pixels[..., 0] += 12
    output = _profiled_rgb(tmp_path / "output.png", output_pixels)
    reference = _profiled_rgb(tmp_path / "reference.png", reference_pixels)

    record = evaluate_color_reference(output, reference)

    assert record.metrics.delta_e_2000_mean > 0
    assert record.metrics.delta_e_2000_p95 > 0
    assert record.metrics.linearized_srgb_mae > 0
    assert record.calibration == "uncalibrated"


def test_color_protocol_refuses_unprofiled_and_non_8_bit_inputs(tmp_path: Path) -> None:
    unprofiled = tmp_path / "unprofiled.png"
    Image.new("RGB", (4, 3), (1, 2, 3)).save(unprofiled)
    profiled = _profiled_rgb(
        tmp_path / "profiled.png",
        np.full((3, 4, 3), (1, 2, 3), dtype=np.uint8),
    )
    with pytest.raises(ValueError, match="embedded ICC profile"):
        evaluate_color_reference(unprofiled, profiled)

    sixteen = tmp_path / "sixteen.tif"
    Image.new("I;16", (4, 3), 32768).save(sixteen)
    with pytest.raises(ValueError, match="8-bit RGB"):
        evaluate_color_reference(sixteen, sixteen)
