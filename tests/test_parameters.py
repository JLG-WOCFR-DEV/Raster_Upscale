import pytest

from raster_upscale.manifests.parameters import resolve_parameters
from raster_upscale.manifests.repository import ManifestRepository


def test_parameters_are_resolved_with_defaults() -> None:
    manifest = ManifestRepository().get("pisasr")
    resolved = resolve_parameters(manifest, {"lambda_sem": 0.7})
    assert resolved["lambda_pix"] == 1.0
    assert resolved["lambda_sem"] == 0.7
    assert resolved["color_fix"] == "wavelet"


def test_unknown_parameter_is_rejected() -> None:
    manifest = ManifestRepository().get("lanczos")
    with pytest.raises(ValueError, match="Unknown parameter"):
        resolve_parameters(manifest, {"not_real": 1})


def test_parameter_range_is_enforced() -> None:
    manifest = ManifestRepository().get("pisasr")
    with pytest.raises(ValueError, match="must be <="):
        resolve_parameters(manifest, {"lambda_sem": 3.0})
