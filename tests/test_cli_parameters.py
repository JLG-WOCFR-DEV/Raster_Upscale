import pytest

from raster_upscale.cli import _parse_parameters
from raster_upscale.cli_support import (
    parse_item_format_flags,
    parse_item_geometry_flags,
    parse_item_model_flags,
    parse_item_order_flags,
    parse_item_parameter_flags,
)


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


def test_parse_item_format_flags_admits_product_formats() -> None:
    overlays = parse_item_format_flags(
        ["item-000002:format=jpeg", "item-000002:quality=80"]
    )
    assert overlays["item-000002"]["format"].value == "jpeg"
    assert overlays["item-000002"]["quality"] == 80


def test_parse_item_format_flags_rejects_malformed_or_unsupported_values() -> None:
    with pytest.raises(ValueError, match="item-000001:format=jpeg"):
        parse_item_format_flags(["format=jpeg"])
    with pytest.raises(ValueError, match="Invalid --item-format id"):
        parse_item_format_flags(["item-2:format=jpeg"])
    with pytest.raises(ValueError, match="expected format=png"):
        parse_item_format_flags(["item-000001:format=gif"])


def test_parse_item_model_flags_admits_model_ids() -> None:
    overlays = parse_item_model_flags(["item-000002:model=realplksr-nomos"])
    assert overlays["item-000002"] == "realplksr-nomos"


def test_parse_item_model_flags_rejects_malformed_or_duplicate_values() -> None:
    with pytest.raises(ValueError, match="item-000001:model=lanczos"):
        parse_item_model_flags(["model=lanczos"])
    with pytest.raises(ValueError, match="Invalid --item-model id"):
        parse_item_model_flags(["item-2:model=lanczos"])
    with pytest.raises(ValueError, match="Duplicate --item-model"):
        parse_item_model_flags(
            ["item-000001:model=lanczos", "item-000001:model=realplksr-nomos"]
        )


def test_parse_item_order_flags_accepts_comma_separated_and_repeated_values() -> None:
    assert parse_item_order_flags(
        ["item-000002,item-000001", "item-000003"]
    ) == ["item-000002", "item-000001", "item-000003"]
    assert parse_item_order_flags([]) is None
    with pytest.raises(ValueError, match="Invalid --item-order id"):
        parse_item_order_flags(["item-1"])
    with pytest.raises(ValueError, match="Duplicate --item-order"):
        parse_item_order_flags(["item-000001,item-000001"])
