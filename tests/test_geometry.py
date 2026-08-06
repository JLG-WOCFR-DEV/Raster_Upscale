from raster_upscale.image.geometry import resolve_target_geometry


def test_scale_geometry() -> None:
    geometry = resolve_target_geometry(320, 200, scale=4)
    assert geometry.target_width == 1280
    assert geometry.target_height == 800
    assert geometry.effective_scale_x == 4
    assert geometry.effective_scale_y == 4


def test_single_target_dimension_preserves_aspect_ratio() -> None:
    geometry = resolve_target_geometry(600, 400, target_width=1920)
    assert geometry.target_width == 1920
    assert geometry.target_height == 1280


def test_rejects_scale_and_explicit_target() -> None:
    try:
        resolve_target_geometry(100, 100, scale=2, target_width=200)
    except ValueError as exc:
        assert "either scale or target" in str(exc)
    else:
        raise AssertionError("expected ValueError")
