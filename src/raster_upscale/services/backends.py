from __future__ import annotations

import hashlib
import importlib
import importlib.metadata
import importlib.util
import json
import platform

from pydantic import BaseModel, ConfigDict

from raster_upscale.backends.catalog import BackendCatalogRepository
from raster_upscale.backends.schema import (
    BackendCatalog,
    BackendProbeRecord,
    BackendProbeReport,
    BackendProviderSpec,
    BackendSpec,
    ProviderProbeRecord,
    ProviderProbeStatus,
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BackendInventory(StrictModel):
    catalog: BackendCatalog
    probe: BackendProbeReport


class BackendCatalogService:
    def __init__(self, repository: BackendCatalogRepository | None = None) -> None:
        self.repository = repository or BackendCatalogRepository()

    def inspect(self) -> BackendInventory:
        catalog = self.repository.load()
        package_versions = {
            package.distribution: _package_version(package.distribution)
            for backend in catalog.backends
            for package in backend.packages
        }
        records = [
            _probe_backend(backend, package_versions=package_versions)
            for backend in catalog.backends
        ]
        os_name = platform.system()
        os_release = platform.release()
        machine = platform.machine()
        python_version = platform.python_version()
        environment = {
            "os": os_name,
            "os_release": os_release,
            "machine": machine,
            "python": python_version,
            "packages": package_versions,
            "providers": [record.model_dump(mode="json") for record in records],
        }
        fingerprint = hashlib.sha256(
            json.dumps(environment, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        report = BackendProbeReport(
            os=os_name,
            os_release=os_release,
            machine=machine,
            python=python_version,
            environment_sha256=fingerprint,
            backends=records,
            bakeoff_status=catalog.bakeoff.status,
            selection=None,
            selection_reason=(
                "No portable runtime is selected until the versioned bakeoff has frozen "
                "thresholds and complete evidence on every required hardware target."
            ),
        )
        return BackendInventory(catalog=catalog, probe=report)


def _package_version(distribution: str) -> str | None:
    try:
        return importlib.metadata.version(distribution)
    except importlib.metadata.PackageNotFoundError:
        return None


def _probe_backend(
    backend: BackendSpec,
    *,
    package_versions: dict[str, str | None],
) -> BackendProbeRecord:
    versions = {
        package.distribution: package_versions[package.distribution]
        for package in backend.packages
    }
    missing = [name for name, version in versions.items() if version is None]
    if missing:
        providers = [
            _unavailable(provider, f"missing package(s): {', '.join(missing)}")
            for provider in backend.providers
        ]
    elif backend.probe_kind == "pillow":
        providers = [
            ProviderProbeRecord(
                declared_provider=provider.id,
                requested_device=provider.device,
                status=ProviderProbeStatus.AVAILABLE,
                actual_provider="pillow-cpu",
            )
            for provider in backend.providers
        ]
    elif backend.probe_kind == "torch-spandrel":
        providers = _probe_torch(backend.providers)
    elif backend.probe_kind == "mlx":
        providers = _probe_mlx(backend.providers)
    elif backend.probe_kind == "onnxruntime":
        providers = _probe_onnxruntime(backend.providers)
    else:
        providers = [
            ProviderProbeRecord(
                declared_provider=provider.id,
                requested_device=provider.device,
                status=ProviderProbeStatus.UNVERIFIED,
                reason=(
                    "ncnn package presence does not attest a CPU or Vulkan device; "
                    "the bakeoff probe is not integrated yet"
                ),
            )
            for provider in backend.providers
        ]
    return BackendProbeRecord(
        backend_id=backend.id,
        integration_status=backend.integration_status,
        qualification_status=backend.qualification_status,
        package_versions=versions,
        providers=providers,
        notes=[
            "Package/provider discovery is readiness evidence only, not quality or performance qualification."
        ],
    )


def _probe_torch(providers: list[BackendProviderSpec]) -> list[ProviderProbeRecord]:
    torch = importlib.import_module("torch")
    records: list[ProviderProbeRecord] = []
    for provider in providers:
        if provider.device == "cpu":
            records.append(_available(provider, "torch-cpu"))
        elif provider.device == "cuda":
            cuda_available = bool(torch.cuda.is_available())
            records.append(
                _available(provider, "torch-cuda")
                if cuda_available
                else _unavailable(provider, "torch reports CUDA unavailable")
            )
        elif provider.device == "mps":
            mps = getattr(getattr(torch, "backends", None), "mps", None)
            mps_available = bool(mps is not None and mps.is_available())
            records.append(
                _available(provider, "torch-mps")
                if mps_available
                else _unavailable(provider, "torch reports MPS unavailable")
            )
        else:
            records.append(_unavailable(provider, "unsupported torch provider declaration"))
    return records


def _probe_mlx(providers: list[BackendProviderSpec]) -> list[ProviderProbeRecord]:
    native = platform.system() == "Darwin" and platform.machine().lower() in {"arm64", "aarch64"}
    return [
        _available(provider, "mlx-metal")
        if native and importlib.util.find_spec("mlx") is not None
        else _unavailable(provider, "MLX Metal requires macOS on Apple Silicon")
        for provider in providers
    ]


def _probe_onnxruntime(providers: list[BackendProviderSpec]) -> list[ProviderProbeRecord]:
    runtime = importlib.import_module("onnxruntime")
    discovered = set(str(value) for value in runtime.get_available_providers())
    records: list[ProviderProbeRecord] = []
    for provider in providers:
        upstream = provider.upstream_provider
        if upstream is not None and upstream in discovered:
            records.append(_available(provider, upstream))
        else:
            records.append(
                _unavailable(
                    provider,
                    f"provider {upstream or provider.id} absent from runtime provider list",
                )
            )
    return records


def _available(provider: BackendProviderSpec, actual: str) -> ProviderProbeRecord:
    return ProviderProbeRecord(
        declared_provider=provider.id,
        requested_device=provider.device,
        status=ProviderProbeStatus.AVAILABLE,
        actual_provider=actual,
    )


def _unavailable(provider: BackendProviderSpec, reason: str) -> ProviderProbeRecord:
    return ProviderProbeRecord(
        declared_provider=provider.id,
        requested_device=provider.device,
        status=ProviderProbeStatus.UNAVAILABLE,
        reason=reason,
    )
