from __future__ import annotations

import importlib.metadata
from pathlib import Path

import pytest

from raster_upscale.services import diagnostics
from raster_upscale.services.models import ModelCatalogService


def test_diagnostics_service_has_stable_shape_without_optional_packages(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        diagnostics.importlib.metadata,
        "version",
        lambda package: (_ for _ in ()).throw(importlib.metadata.PackageNotFoundError(package)),
    )
    monkeypatch.setattr(diagnostics.importlib.util, "find_spec", lambda package: None)
    monkeypatch.setattr(diagnostics, "default_model_cache", lambda: tmp_path / "models")
    monkeypatch.setattr(
        diagnostics,
        "probe_judge_readiness",
        lambda: {"ready_count": 0, "total": 0, "judges": {}},
    )

    report = diagnostics.inspect_environment()
    payload = report.model_dump(mode="json")

    assert set(payload["packages"]) == set(diagnostics._PACKAGES)
    assert payload["accelerators"] == {
        "cuda_available": False,
        "cuda_device_count": 0,
        "cuda_devices": [],
        "mps_available": False,
        "mlx_available": False,
    }
    assert payload["model_cache"] == str(tmp_path / "models")


def test_model_catalog_service_is_cli_independent(tmp_path: Path) -> None:
    service = ModelCatalogService(tmp_path / "cache", run_directory=tmp_path)

    snapshot = service.list()
    details = service.show("lanczos")

    assert snapshot.count == len(snapshot.models)
    assert [entry.id for entry in snapshot.models] == sorted(entry.id for entry in snapshot.models)
    lanczos = next(entry for entry in snapshot.models if entry.id == "lanczos")
    assert lanczos.asset_label == "none"
    assert lanczos.runtime_label == "ready"
    assert details.model.id == "lanczos"
    assert details.readiness.runtime_ready is True
    assert service.validate() == snapshot.count
