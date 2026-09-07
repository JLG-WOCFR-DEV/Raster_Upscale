import pytest

from raster_upscale.cli import _parse_parameters
from raster_upscale.cli_support import parse_item_parameter_flags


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
