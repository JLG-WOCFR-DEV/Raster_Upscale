from __future__ import annotations

import hashlib
import struct
from pathlib import Path

import numpy as np
import pytest

from raster_upscale.color.chart import profile_bytes
from raster_upscale.color.icc import ToneCurve, build_matrix_profile
from raster_upscale.color.linear import parse_linear_rgb_profile
from raster_upscale.image.png16 import Native16Png, read_png16, write_png16
from raster_upscale.image.precision import resize_native16


def gamma_profile(gamma: float) -> bytes:
    return build_matrix_profile(
        description="test gamma",
        primaries=((0.64, 0.33), (0.30, 0.60), (0.15, 0.06)),
        white_xyz=(0.95047, 1.0, 1.08883),
        curve=ToneCurve(kind="gamma", gamma=gamma),
    )


@pytest.mark.parametrize("profile_name", ["srgb", "display-p3", "adobe-rgb"])
def test_every_uint16_code_has_a_qualified_profile_inverse(profile_name: str) -> None:
    data = profile_bytes(profile_name)
    parsed = parse_linear_rgb_profile(data)
    assert parsed.curve_roundtrip_max_codes <= 1.0
    assert parsed.profile.icc_sha256 == hashlib.sha256(data).hexdigest()


@pytest.mark.parametrize("profile_name", ["srgb", "display-p3", "adobe-rgb"])
@pytest.mark.parametrize("channels", [3, 4])
def test_linear_identity_and_constant_low_bits(profile_name: str, channels: int) -> None:
    data = profile_bytes(profile_name)
    pixels = np.full((4, 8, channels), 258, dtype=np.uint16)
    if channels == 4:
        pixels[..., -1] = 32769
    source = Native16Png(pixels, data)
    identity = resize_native16(source, width=8, height=4, working_space="profile-linear-rgb")
    np.testing.assert_array_equal(identity.image.pixels, pixels)
    scaled = resize_native16(source, width=17, height=9, working_space="profile-linear-rgb")
    np.testing.assert_allclose(
        scaled.image.pixels, np.broadcast_to(pixels[0, 0], scaled.image.pixels.shape), atol=1
    )
    assert scaled.image.icc_profile == data
    assert scaled.working_space == "profile-linear-rgb"
    assert scaled.icc_profile_sha256 == hashlib.sha256(data).hexdigest()


@pytest.mark.parametrize("gamma", [1.0, 2.0, 2.5])
def test_black_white_average_uses_light_not_encoded_midpoint(gamma: float) -> None:
    pixels = np.array([[[0, 0, 0], [65535, 65535, 65535]]], dtype=np.uint16)
    source = Native16Png(pixels, gamma_profile(gamma))
    linear = resize_native16(source, width=1, height=1, working_space="profile-linear-rgb")
    expected = round(0.5 ** (1 / gamma) * 65535)
    np.testing.assert_allclose(linear.image.pixels, expected, atol=1)
    encoded = resize_native16(source, width=1, height=1)
    np.testing.assert_allclose(encoded.image.pixels, 32768, atol=1)
    if gamma > 1:
        assert int(linear.image.pixels[0, 0, 0]) > int(encoded.image.pixels[0, 0, 0]) + 10000


@pytest.mark.parametrize("profile_name", ["srgb", "display-p3"])
def test_srgb_transfer_midpoint_matches_published_piecewise_function(profile_name: str) -> None:
    pixels = np.array([[[0, 0, 0], [65535, 65535, 65535]]], dtype=np.uint16)
    result = resize_native16(
        Native16Png(pixels, profile_bytes(profile_name)),
        width=1,
        height=1,
        working_space="profile-linear-rgb",
    )
    expected = round((1.055 * 0.5 ** (1 / 2.4) - 0.055) * 65535)
    np.testing.assert_allclose(result.image.pixels, expected, atol=2)


def test_alpha_is_not_gamma_decoded_and_is_premultiplied_after_colour_decode() -> None:
    # Different coverage makes premultiplying encoded samples visibly incorrect.
    pixels = np.array([[[65535, 0, 0, 65535], [0, 65535, 0, 16384]]], dtype=np.uint16)
    result = resize_native16(
        Native16Png(pixels, gamma_profile(2)), width=1, height=1, working_space="profile-linear-rgb"
    )
    coverage = 16384 / 65535
    expected = [
        round((1 / (1 + coverage)) ** 0.5 * 65535),
        round((coverage / (1 + coverage)) ** 0.5 * 65535),
        0,
        round((65535 + 16384) / 2),
    ]
    np.testing.assert_allclose(result.image.pixels[0, 0], expected, atol=1)


@pytest.mark.parametrize("alpha", [1, 32769, 65535])
def test_hidden_colour_cannot_bleed_in_linear_mode(alpha: int) -> None:
    pixels = np.zeros((4, 8, 4), dtype=np.uint16)
    pixels[:, :4] = [65535, 0, 0, 0]
    pixels[:, 4:] = [0, 32769, 0, alpha]
    result = resize_native16(
        Native16Png(pixels, profile_bytes("display-p3")),
        width=24,
        height=8,
        working_space="profile-linear-rgb",
    )
    output = result.image.pixels
    visible = output[..., -1] > 0
    assert not np.any(output[..., [0, 2]])
    np.testing.assert_allclose(output[..., 1][visible], 32769, atol=1)
    assert not np.any(output[..., :3][~visible])


def test_linear_uint16_result_survives_native_png_roundtrip(tmp_path: Path) -> None:
    pixels = np.random.default_rng(11).integers(0, 65536, (9, 13, 4), dtype=np.uint16)
    result = resize_native16(
        Native16Png(pixels, profile_bytes("adobe-rgb")),
        width=26,
        height=18,
        working_space="profile-linear-rgb",
    )
    path = tmp_path / "linear.png"
    write_png16(path, result.image.pixels, icc_profile=result.image.icc_profile)
    reopened = read_png16(path)
    np.testing.assert_array_equal(reopened.pixels, result.image.pixels)
    assert reopened.icc_profile == result.image.icc_profile
    assert result.clipped_color_samples > 0


@pytest.mark.parametrize(
    "failure",
    [
        "missing",
        "truncated",
        "size",
        "table",
        "offset",
        "duplicate",
        "lut-pipeline",
        "device-link",
        "flat-curve",
    ],
)
def test_bad_profiles_fail_before_even_identity(failure: str) -> None:
    data = bytearray(gamma_profile(0 if failure == "flat-curve" else 2))
    if failure == "missing":
        profile = None
    elif failure == "truncated":
        profile = b"bad"
    else:
        if failure == "size":
            data[:4] = struct.pack(">I", len(data) + 4)
        elif failure == "table":
            data[128:132] = struct.pack(">I", 100000)
        elif failure == "offset":
            data[136:140] = struct.pack(">I", len(data) + 4)
        elif failure == "duplicate":
            data[144:148] = data[132:136]
        elif failure == "lut-pipeline":
            data[132:136] = b"A2B0"
        elif failure == "device-link":
            data[12:16] = b"link"
        profile = bytes(data)
    with pytest.raises(ValueError):
        resize_native16(
            Native16Png(np.zeros((1, 1, 3), dtype=np.uint16), profile),
            width=1,
            height=1,
            working_space="profile-linear-rgb",
        )


@pytest.mark.parametrize("channels", [1, 2])
def test_gray_is_not_interpreted_as_rgb(channels: int) -> None:
    with pytest.raises(ValueError, match="RGB or RGBA"):
        resize_native16(
            Native16Png(np.zeros((1, 1, channels), dtype=np.uint16), profile_bytes("srgb")),
            width=2,
            height=2,
            working_space="profile-linear-rgb",
        )


def test_parametric_type_four_inverse_includes_both_offsets() -> None:
    # Continuous strictly increasing type 4: x^2+0.1 above 0.5, 0.5*x+0.1 below.
    curve = ToneCurve(kind="para", parametric=(4.0, 2.0, 1.0, 0.0, 0.5, 0.5, 0.1, 0.1))
    samples = np.linspace(0, 1, 65536)
    np.testing.assert_allclose(curve.encode(curve.decode(samples)), samples, atol=1e-12)


@pytest.mark.parametrize("size", [(4, 3), (19, 13)])
@pytest.mark.parametrize("channels", [3, 4])
def test_linear_two_dimensional_filter_matches_independent_gamma_oracle(
    size: tuple[int, int], channels: int
) -> None:
    rng = np.random.default_rng(7)
    pixels = rng.integers(8192, 57344, (7, 9, channels), dtype=np.uint16)
    gamma = 2.5
    source = Native16Png(pixels, gamma_profile(gamma))
    result = resize_native16(
        source, width=size[0], height=size[1], working_space="profile-linear-rgb"
    )

    def weights(source_size: int, target_size: int) -> np.ndarray:
        scale = source_size / target_size
        centers = (np.arange(target_size) + 0.5) * scale
        distance = (np.arange(source_size)[None, :] + 0.5 - centers[:, None]) / max(1, scale)
        kernel = np.where(np.abs(distance) < 3, np.sinc(distance) * np.sinc(distance / 3), 0)
        return kernel / kernel.sum(axis=1, keepdims=True)

    horizontal, vertical = weights(9, size[0]), weights(7, size[1])
    alpha = pixels[..., -1].astype(np.float64) / 65535 if channels == 4 else np.ones((7, 9))
    filtered_alpha = vertical @ alpha @ horizontal.T
    expected_alpha = np.rint(np.clip(filtered_alpha, 0, 1) * 65535)
    for channel in range(3):
        linear = (pixels[..., channel].astype(np.float64) / 65535) ** gamma
        filtered = (vertical @ (linear * alpha) @ horizontal.T) / filtered_alpha
        expected = np.rint(np.clip(filtered, 0, 1) ** (1 / gamma) * 65535)
        expected[expected_alpha == 0] = 0
        np.testing.assert_allclose(result.image.pixels[..., channel], expected, atol=1)
    if channels == 4:
        np.testing.assert_allclose(result.image.pixels[..., -1], expected_alpha, atol=1)


def test_singular_matrix_is_not_qualified() -> None:
    data = bytearray(gamma_profile(2))
    for index in range(int.from_bytes(data[128:132], "big")):
        signature, offset, size = struct.unpack_from(">4sII", data, 132 + index * 12)
        if signature in {b"rXYZ", b"gXYZ", b"bXYZ"}:
            data[offset + 8 : offset + size] = b"\0" * (size - 8)
    with pytest.raises(ValueError, match="singular"):
        parse_linear_rgb_profile(bytes(data))


def test_linear_protocol_records_eighteen_profiled_cases(tmp_path: Path) -> None:
    from scripts.evaluate_native_precision import evaluate_native_precision

    report = evaluate_native_precision(tmp_path / "linear", working_space="profile-linear-rgb")
    assert report["protocol"] == "native16-linear-icc-resample-v1"
    assert report["qualification_status"] == "experimental-core-only"
    assert len(report["observations"]) == 18
    for row in report["observations"]:
        assert row["working_space"] == "profile-linear-rgb"
        assert row["curve_roundtrip_max_codes"] <= 1
        assert all(row["checks"].values())
        assert row["icc_sha256"] is not None


@pytest.mark.parametrize(
    "samples,accepted",
    [([0, 10000, 65535], True), ([0, 40000, 30000, 65535], False), ([0, 0, 65535], False)],
)
def test_tabulated_trcs_require_a_strictly_invertible_curve(
    samples: list[int], accepted: bool
) -> None:
    data = bytearray(gamma_profile(2))
    offset = (len(data) + 3) & ~3
    payload = (
        b"curv"
        + b"\0" * 4
        + struct.pack(">I", len(samples))
        + struct.pack(f">{len(samples)}H", *samples)
    )
    data.extend(b"\0" * (offset - len(data)) + payload)
    data.extend(b"\0" * ((-len(data)) % 4))
    data[:4] = struct.pack(">I", len(data))
    for index in range(int.from_bytes(data[128:132], "big")):
        entry = 132 + index * 12
        if bytes(data[entry : entry + 4]) in {b"rTRC", b"gTRC", b"bTRC"}:
            data[entry + 4 : entry + 12] = struct.pack(">II", offset, len(payload))
    if accepted:
        assert parse_linear_rgb_profile(bytes(data)).curve_roundtrip_max_codes <= 1
    else:
        with pytest.raises(ValueError, match="tone curve"):
            parse_linear_rgb_profile(bytes(data))


def test_type_four_profile_qualifies_and_roundtrips_all_codes() -> None:
    data = build_matrix_profile(
        description="type four",
        primaries=((0.64, 0.33), (0.30, 0.60), (0.15, 0.06)),
        white_xyz=(0.95047, 1.0, 1.08883),
        curve=ToneCurve(kind="para", parametric=(4.0, 2.0, 0.75, 0.25, 0.5, 0.5, 0.0, 0.140625)),
    )
    parsed = parse_linear_rgb_profile(data)
    assert parsed.curve_roundtrip_max_codes <= 1


def test_future_icc_version_and_unknown_working_space_are_refused() -> None:
    data = bytearray(gamma_profile(2))
    data[8] = 9
    with pytest.raises(ValueError, match="versions 2 and 4"):
        parse_linear_rgb_profile(bytes(data))
    with pytest.raises(ValueError, match="working space"):
        resize_native16(
            Native16Png(np.zeros((1, 1, 3), dtype=np.uint16), None),
            width=1,
            height=1,
            working_space="auto",
        )
