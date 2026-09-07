import pytest

from raster_upscale.cli import _parse_parameters
from raster_upscale.cli_support import parse_item_geometry_flags, parse_item_parameter_flags


def test_parse_parameters_supports_json_values() -> None:
    assert _parse_parameters(["lambda_pix=1.25", "enabled=true", "mode=wavelet"]) == {
        "lambda_pix": 1.25,
        "enabled": True,
        "mode": "wavelet",
    }


def test_parse_item_parameter_flags_groups_by_item_id() -> None:
    assert parse_item_parameter_flags(
        ["item-000002:sharpening=0.5", "item-000002:reducing_gap=2"]
    ) == {"item-000002": {"sharpening": 0.5, "reducing_gap": 2}}


def test_parse_item_parameter_flags_rejects_malformed_values() -> None:
    with pytest.raises(ValueError, match="item-000001:key=value"):
        parse_item_parameter_flags(["sharpening=0.5"])
    with pytest.raises(ValueError, match="Invalid --item-param id"):
        parse_item_parameter_flags(["item-2:sharpening=0.5"])


def test_parse_item_geometry_flags_admits_scale_two_or_four() -> None:
    overlays = parse_item_geometry_flags(["item-000002:scale=4"])
    assert overlays["item-000002"].mode.value == "scale"
    assert overlays["item-000002"].scale == 4.0


def test_parse_item_geometry_flags_rejects_malformed_or_unsupported_values() -> None:
    with pytest.raises(ValueError, match="item-000001:scale=4"):
        parse_item_geometry_flags(["scale=4"])
    with pytest.raises(ValueError, match="Invalid --item-geometry id"):
        parse_item_geometry_flags(["item-2:scale=4"])
    with pytest.raises(ValueError, match="only scale=2 or scale=4"):
        parse_item_geometry_flags(["item-000001:width=32"])
    with pytest.raises(ValueError, match="expected 2 or 4"):
        parse_item_geometry_flags(["item-000001:scale=3"])
