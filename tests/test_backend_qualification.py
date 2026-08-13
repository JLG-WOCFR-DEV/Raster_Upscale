from __future__ import annotations

from types import SimpleNamespace

import pytest

from raster_upscale.backends.catalog import BackendCatalogRepository
from raster_upscale.backends.schema import (
    BackendCatalog,
    BackendProbeReport,
    ProviderProbeStatus,
)
from raster_upscale.services import backends


def test_builtin_backend_catalog_is_versioned_and_fail_closed() -> None:
    catalog = BackendCatalogRepository().load()

    assert catalog.schema_version == 1
    assert {backend.id for backend in catalog.backends} == {
        "pillow-cpu",
        "spandrel-pytorch",
        "mflux-mlx",
        "onnxruntime",
        "windows-ml",
        "ncnn",
    }
    assert catalog.bakeoff.candidate_backends == ["onnxruntime", "ncnn"]
    assert "windows-nvidia-winml-cuda-vulkan" in catalog.bakeoff.required_targets
    assert "windows-directml-legacy-control" in catalog.bakeoff.required_targets
    windows_ml = next(backend for backend in catalog.backends if backend.id == "windows-ml")
    assert windows_ml.qualification_status.value == "probe-only"
    assert windows_ml.integration_status.value == "candidate"
    assert catalog.bakeoff.status == "pending-hardware"
    assert catalog.bakeoff.acceptance_thresholds_status == "calibration-required"
    assert not any(
        backend.qualification_status.value == "qualified" for backend in catalog.backends
    )


def test_backend_probe_records_actual_providers_without_selecting_runtime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    catalog = BackendCatalogRepository().load()
    repository = SimpleNamespace(load=lambda: catalog)
    monkeypatch.setattr(backends, "_package_version", lambda distribution: f"fixture-{distribution}")
    monkeypatch.setattr(backends.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(backends.platform, "release", lambda: "fixture-os")
    monkeypatch.setattr(backends.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(backends.platform, "python_version", lambda: "3.12.fixture")
    monkeypatch.setattr(backends.importlib.util, "find_spec", lambda name: object())

    fake_torch = SimpleNamespace(
        cuda=SimpleNamespace(is_available=lambda: False),
        backends=SimpleNamespace(mps=SimpleNamespace(is_available=lambda: True)),
    )
    fake_ort = SimpleNamespace(
        get_available_providers=lambda: ["CPUExecutionProvider", "CoreMLExecutionProvider"]
    )
    monkeypatch.setattr(
        backends.importlib,
        "import_module",
        lambda name: fake_torch if name == "torch" else fake_ort,
    )

    first = backends.BackendCatalogService(repository=repository).inspect()
    second = backends.BackendCatalogService(repository=repository).inspect()

    assert first.probe.environment_sha256 == second.probe.environment_sha256
    assert first.probe.selection is None
    assert first.probe.bakeoff_status == "pending-hardware"
    records = {record.backend_id: record for record in first.probe.backends}
    torch = {provider.declared_provider: provider for provider in records["spandrel-pytorch"].providers}
    assert torch["torch-cpu"].actual_provider == "torch-cpu"
    assert torch["torch-mps"].actual_provider == "torch-mps"
    assert torch["torch-cuda"].status is ProviderProbeStatus.UNAVAILABLE
    ort = {provider.declared_provider: provider for provider in records["onnxruntime"].providers}
    assert ort["ort-cpu"].actual_provider == "CPUExecutionProvider"
    assert ort["ort-coreml"].actual_provider == "CoreMLExecutionProvider"
    assert ort["ort-cuda"].status is ProviderProbeStatus.UNAVAILABLE
    assert all(
        provider.status is ProviderProbeStatus.UNVERIFIED
        for provider in records["ncnn"].providers
    )


def test_backend_catalog_rejects_completed_bakeoff_without_frozen_thresholds() -> None:
    catalog = BackendCatalogRepository().load()
    payload = catalog.model_dump(mode="json")
    payload["bakeoff"]["status"] = "complete"

    with pytest.raises(ValueError, match="frozen acceptance thresholds"):
        BackendCatalog.model_validate(payload)


def test_probe_report_rejects_selection_before_completed_bakeoff() -> None:
    inventory = backends.BackendCatalogService().inspect()
    payload = inventory.probe.model_dump(mode="json")
    payload["selection"] = "onnxruntime"

    with pytest.raises(ValueError, match="cannot be selected"):
        BackendProbeReport.model_validate(payload)
