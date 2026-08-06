from raster_upscale.cli import _parse_parameters


def test_parse_parameters_supports_json_values() -> None:
    assert _parse_parameters(["lambda_pix=1.25", "enabled=true", "mode=wavelet"]) == {
        "lambda_pix": 1.25,
        "enabled": True,
        "mode": "wavelet",
    }
