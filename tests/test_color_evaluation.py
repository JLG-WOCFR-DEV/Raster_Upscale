from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageCms

from raster_upscale.color.evaluation import delta_e_2000, evaluate_color_reference
from raster_upscale.color.icc import (
    adobe_rgb_profile,
    display_p3_profile,
    freeze_icc_creation_datetime,
    parse_matrix_shaper,
    xyz_d50_to_lab,
)
from raster_upscale.color.schema import ColorReferenceEvaluation
from raster_upscale.image.io import inspect_image
from raster_upscale.image.png16 import read_rgb16_png, write_rgb16_png


def _srgb_profile() -> bytes:
    return freeze_icc_creation_datetime(
        ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    )


def _write_srgb8(path: Path, pixels: np.ndarray) -> Path:
    Image.fromarray(pixels.astype(np.uint8), mode="RGB").save(path, icc_profile=_srgb_profile())
    return path


def _write_profiled16(path: Path, pixels: np.ndarray, profile: bytes) -> Path:
    write_rgb16_png(path, pixels.astype(np.uint16), icc_profile=profile)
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


def test_corpus_and_color_charts_share_the_frozen_srgb_profile() -> None:
    from raster_upscale.color.chart import profile_bytes
    from raster_upscale.corpus.generate import _srgb_icc_profile

    assert _srgb_icc_profile() == profile_bytes("srgb")


def test_littlecms_srgb_profile_timestamp_is_frozen() -> None:
    first = _srgb_profile()
    second = freeze_icc_creation_datetime(first)
    assert first == second
    assert first == _srgb_profile()


def test_littlecms_srgb_white_is_d50_lab(tmp_path: Path) -> None:
    profile = parse_matrix_shaper(_srgb_profile(), sha256="a" * 64)
    white = profile.encoded_rgb_to_lab_d50(np.array([[[1.0, 1.0, 1.0]]], dtype=np.float64))
    black = profile.encoded_rgb_to_lab_d50(np.array([[[0.0, 0.0, 0.0]]], dtype=np.float64))
    np.testing.assert_allclose(white[0, 0], [100.0, 0.0, 0.0], atol=0.05)
    np.testing.assert_allclose(black[0, 0], [0.0, 0.0, 0.0], atol=0.05)
    assert profile.color_space == "RGB"
    assert profile.connection_space == "XYZ"


def test_profiled_identical_images_have_zero_color_difference(tmp_path: Path) -> None:
    pixels = np.zeros((12, 16, 3), dtype=np.uint8)
    pixels[..., 0] = np.arange(16, dtype=np.uint8)[None, :] * 12
    pixels[..., 1] = 100
    pixels[..., 2] = 180
    output = _write_srgb8(tmp_path / "output.png", pixels)
    reference = _write_srgb8(tmp_path / "reference.png", pixels)

    record = evaluate_color_reference(output, reference)

    assert record.schema_version == 2
    assert record.qualification_status == "exploratory"
    assert record.transform_precision_status == "float64-lab"
    assert record.metrics.delta_e_2000_mean == 0
    assert record.metrics.delta_e_2000_max == 0
    assert record.metrics.xyz_d50_mae == 0
    assert record.metrics.linearized_srgb_rmse == 0
    assert record.output.icc_profile_sha256 == record.reference.icc_profile_sha256
    assert "sRGB" in record.output.profile_description


def test_profiled_channel_shift_is_visible_in_lab_and_linear_spaces(tmp_path: Path) -> None:
    reference_pixels = np.full((10, 14, 3), (80, 100, 120), dtype=np.uint8)
    output_pixels = reference_pixels.copy()
    output_pixels[..., 0] += 12
    output = _write_srgb8(tmp_path / "output.png", output_pixels)
    reference = _write_srgb8(tmp_path / "reference.png", reference_pixels)

    record = evaluate_color_reference(output, reference)

    assert record.metrics.delta_e_2000_mean > 0
    assert record.metrics.delta_e_2000_p95 > 0
    assert record.metrics.xyz_d50_mae is not None and record.metrics.xyz_d50_mae > 0
    assert record.metrics.linearized_srgb_mae > 0
    assert record.calibration == "uncalibrated"


def test_sixteen_bit_identity_and_inspect_bit_depth(tmp_path: Path) -> None:
    pixels = np.zeros((4, 5, 3), dtype=np.uint16)
    pixels[0, 0] = (0, 32768, 65535)
    pixels[3, 4] = (1000, 2000, 3000)
    path = _write_profiled16(tmp_path / "sixteen.png", pixels, _srgb_profile())

    metadata = inspect_image(path)
    assert metadata.bit_depth == 16
    assert metadata.mode == "RGB"
    loaded = read_rgb16_png(path)
    np.testing.assert_array_equal(loaded.pixels, pixels)
    assert loaded.icc_profile == _srgb_profile()

    record = evaluate_color_reference(path, path)
    assert record.output.bit_depth == 16
    assert record.output.native_encoding == "uint16"
    assert record.metrics.delta_e_2000_max == 0
    assert record.metrics.xyz_d50_mae == 0


def test_colorimetric_p3_encoding_matches_srgb_source(tmp_path: Path) -> None:
    srgb = parse_matrix_shaper(_srgb_profile(), sha256="b" * 64)
    p3 = parse_matrix_shaper(display_p3_profile(), sha256="c" * 64)
    source = np.array([[[220, 32, 48], [16, 180, 64], [40, 80, 220]]], dtype=np.uint8)
    encoded = source.astype(np.float64) / 255.0
    xyz = srgb.encoded_rgb_to_xyz_d50(encoded)
    p3_codes = np.clip(np.rint(p3.xyz_d50_to_encoded_rgb(xyz) * 65535.0), 0, 65535).astype(
        np.uint16
    )

    srgb_path = _write_srgb8(tmp_path / "srgb.png", source)
    p3_path = _write_profiled16(tmp_path / "p3.png", p3_codes, display_p3_profile())
    record = evaluate_color_reference(p3_path, srgb_path)

    assert record.metrics.delta_e_2000_max is not None
    assert record.metrics.delta_e_2000_max < 0.15
    assert record.metrics.xyz_d50_mae is not None
    assert record.metrics.xyz_d50_mae < 5e-4


def test_mislabeled_p3_on_srgb_codes_is_a_large_difference(tmp_path: Path) -> None:
    pixels = np.full((6, 8, 3), (220, 16, 24), dtype=np.uint8)
    correct = _write_srgb8(tmp_path / "correct.png", pixels)
    Image.fromarray(pixels, mode="RGB").save(
        tmp_path / "mislabeled.png",
        icc_profile=display_p3_profile(),
    )
    record = evaluate_color_reference(tmp_path / "mislabeled.png", correct)
    assert record.metrics.delta_e_2000_mean > 2.0


def test_display_p3_and_adobe_rgb_profiles_round_trip() -> None:
    for builder in (display_p3_profile, adobe_rgb_profile):
        payload = builder()
        profile = parse_matrix_shaper(payload, sha256="d" * 64)
        sample = np.array([[[0.2, 0.5, 0.8]]], dtype=np.float64)
        xyz = profile.encoded_rgb_to_xyz_d50(sample)
        encoded = profile.xyz_d50_to_encoded_rgb(xyz)
        np.testing.assert_allclose(encoded, sample, atol=1e-6)
        lab = xyz_d50_to_lab(xyz)
        assert lab.shape == (1, 1, 3)


def test_color_protocol_refuses_unprofiled_and_non_rgb_inputs(tmp_path: Path) -> None:
    unprofiled = tmp_path / "unprofiled.png"
    Image.new("RGB", (4, 3), (1, 2, 3)).save(unprofiled)
    profiled = _write_srgb8(tmp_path / "profiled.png", np.full((3, 4, 3), (1, 2, 3), dtype=np.uint8))
    with pytest.raises(ValueError, match="embedded ICC profile"):
        evaluate_color_reference(unprofiled, profiled)

    sixteen = tmp_path / "sixteen.tif"
    Image.new("I;16", (4, 3), 32768).save(sixteen)
    with pytest.raises(ValueError, match="RGB"):
        evaluate_color_reference(sixteen, sixteen)


def test_legacy_v1_color_evaluation_migrates_without_inventing_xyz() -> None:
    payload = {
        "schema_version": 1,
        "created_at": "2026-08-11T00:00:00Z",
        "transform_engine_version": "littlecms-legacy",
        "output": {
            "role": "output",
            "sha256": "a" * 64,
            "width": 2,
            "height": 2,
            "mode": "RGB",
            "bit_depth": 8,
            "icc_profile_sha256": "b" * 64,
            "icc_profile_bytes": 128,
            "profile_description": "sRGB built-in",
            "profile_color_space": "RGB",
            "profile_connection_space": "XYZ",
            "profile_version": 4.4,
        },
        "reference": {
            "role": "reference",
            "sha256": "c" * 64,
            "width": 2,
            "height": 2,
            "mode": "RGB",
            "bit_depth": 8,
            "icc_profile_sha256": "b" * 64,
            "icc_profile_bytes": 128,
            "profile_description": "sRGB built-in",
            "profile_color_space": "RGB",
            "profile_connection_space": "XYZ",
            "profile_version": 4.4,
        },
        "metrics": {
            "delta_e_2000_mean": 0.5,
            "delta_e_2000_median": 0.4,
            "delta_e_2000_p95": 0.8,
            "delta_e_2000_max": 1.1,
            "linearized_srgb_mae": 0.01,
            "linearized_srgb_rmse": 0.02,
            "srgb_clip_fraction_delta": 0.0,
        },
        "limitations": ["quantized 8-bit transform"],
    }

    record = ColorReferenceEvaluation.model_validate(payload)

    assert record.schema_version == 2
    assert record.protocol == "icc-lab-d50-deltae00-v1"
    assert record.transform_precision_status == "quantized-8-bit"
    assert record.metrics.xyz_d50_mae is None
    assert record.output.native_encoding == "uint8"
    assert any("Migrated from color-reference-evaluation v1" in item for item in record.limitations)


def test_future_color_evaluation_version_fails_closed() -> None:
    with pytest.raises(ValueError, match="newer than supported"):
        ColorReferenceEvaluation.model_validate({"schema_version": 999})
