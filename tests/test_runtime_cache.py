from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.measurement.schema import (
    AcceleratorIdentityRecord,
    BackendFamily,
    HardwareReceiptRecord,
    HostIdentityRecord,
    MemoryMetricDefinition,
    PowerObservationRecord,
    PowerObservationStatus,
    ReceiptScope,
    RuntimeIdentityRecord,
    SourceIdentityRecord,
    SourceMode,
    VerificationStatus,
    _hardware_receipt_hash_material,
    _source_identity_hash_material,
    canonical_sha256,
    hardware_identity_material,
)
from raster_upscale.models.provenance import (
    AssetProvenanceRecord,
    EnvironmentProvenanceRecord,
    ReproducibilityRecord,
)
from raster_upscale.runs.runtime import resolve_result_runtime
from raster_upscale.runs.runtime_cache import (
    RuntimeCacheIdentity,
    RuntimeCacheStatus,
    create_session_cache_directory,
    remove_session_cache_directory,
    resolve_runtime_cache_identity,
    runtime_cache_key_sha256,
)


def _runtime_payload(manifest, *, provider: str, device: str, dtype: str) -> dict:
    return {
        "runtime_id": manifest.runtime.id,
        "framework": manifest.runtime.framework,
        "execution": manifest.runtime.execution.value,
        "provider": provider,
        "device": device,
        "dtype": dtype,
        "conversion": manifest.runtime.conversion.model_dump(mode="json"),
        "cache": manifest.runtime.cache.model_dump(mode="json"),
    }


def _provenance(*, external: bool = False, cuda: bool = False) -> ReproducibilityRecord:
    details = {
        "os": "Darwin" if not cuda else "Linux",
        "os_release": "26.0" if not cuda else "6.8",
        "machine": "arm64" if not cuda else "x86_64",
        "packages": {"torch": "2.9.0", "spandrel": "0.4.1"},
    }
    if cuda:
        details["runtime"] = {
            "cuda": "13.0",
            "driver": "590.1",
            "device": "Fixture RTX",
        }
    environment = EnvironmentProvenanceRecord(sha256="e" * 64, details=details)
    assets = [
        AssetProvenanceRecord(
            id="implementation-code",
            role="code",
            source="fixture",
            revision="a" * 40,
            sha256="c" * 64,
            immutable=True,
            verified=True,
        ),
        AssetProvenanceRecord(
            id="checkpoint",
            role="checkpoint",
            source="fixture",
            revision="v1",
            sha256="a" * 64,
            immutable=True,
            verified=True,
        ),
    ]
    return ReproducibilityRecord(
        assets=assets,
        environment=None if external else environment,
        worker_environment=environment if external else None,
    )


def _hardware_receipt(
    *,
    gpu_name: str = "Fixture RTX 4080",
    driver_version: str = "590.1",
    cuda_runtime: str = "13.0",
    dtype: str = "fp16",
    scope: ReceiptScope = ReceiptScope.EXECUTION,
    timestamp: str = "2026-08-15T12:00:00Z",
    power_state: str = "P0",
) -> HardwareReceiptRecord:
    source_payload = {
        "status": VerificationStatus.VERIFIED,
        "source_mode": SourceMode.INSTALLED_PACKAGE,
        "package_version": "0.5.0",
        "package_tree_sha256": "f" * 64,
        "source_identity_sha256": "0" * 64,
        "reasons": [],
        "warnings": [],
    }
    source_identity = SourceIdentityRecord.model_construct(**source_payload)
    source_payload["source_identity_sha256"] = canonical_sha256(
        _source_identity_hash_material(source_identity)
    )
    source_identity = SourceIdentityRecord.model_validate(source_payload)
    runtime = RuntimeIdentityRecord(
        runtime_id="spandrel-pytorch",
        framework="pytorch-spandrel",
        provider="torch-cuda",
        requested_device="cuda",
        resolved_device="cuda",
        requested_dtype=dtype,
        resolved_dtype=dtype,
        packages={"torch": "2.9.0", "spandrel": "0.4.1"},
        torch_cuda_build=cuda_runtime,
        torch_cuda_compiled_api=13000,
    )
    accelerator = AcceleratorIdentityRecord(
        torch_ordinal=0,
        name=gpu_name,
        uuid="GPU-fixture",
        pci_bus_id="0000:01:00.0",
        compute_capability="8.9",
        multiprocessor_count=76,
        total_memory_bytes=16 * 1024**3,
        driver_version=driver_version,
        nvidia_smi_index=0,
    )
    power = PowerObservationRecord(
        status=PowerObservationStatus.OBSERVED,
        source="fixture",
        performance_state=power_state,
        power_limit_watts=320,
    )
    memory = MemoryMetricDefinition(
        metric_id="cuda.vram.total",
        source="nvidia-smi",
        scope="device",
        definition="total physical VRAM bytes",
    )
    receipt = HardwareReceiptRecord.model_construct(
        observed_at=datetime.fromisoformat(timestamp.replace("Z", "+00:00")),
        status=VerificationStatus.VERIFIED,
        scope=scope,
        backend_family=BackendFamily.CUDA,
        host=HostIdentityRecord(
            os="Windows",
            os_release="11",
            machine="AMD64",
            processor="fixture",
        ),
        source_identity=source_identity,
        runtime=runtime,
        accelerator=accelerator,
        power=power,
        memory_definitions=[memory],
        hardware_identity_sha256="0" * 64,
        receipt_sha256="0" * 64,
        reasons=[],
        warnings=[],
    )
    hardware_identity_sha256 = canonical_sha256(hardware_identity_material(receipt))
    receipt = HardwareReceiptRecord.model_construct(
        **{**receipt.__dict__, "hardware_identity_sha256": hardware_identity_sha256}
    )
    payload = _hardware_receipt_hash_material(receipt)
    payload["receipt_sha256"] = canonical_sha256(payload)
    return HardwareReceiptRecord.model_validate(payload)


def _cpu_cache_identity(parameters: dict[str, Any] | None = None) -> RuntimeCacheIdentity:
    manifest = ManifestRepository().get("realplksr-spandrel")
    runtime = resolve_result_runtime(
        manifest,
        {
            "runtime_resolution": _runtime_payload(
                manifest,
                provider="torch-cpu",
                device="cpu",
                dtype="fp32",
            )
        },
        requested_device="cpu",
        requested_dtype="fp32",
    )
    return resolve_runtime_cache_identity(
        manifest=manifest,
        runtime=runtime,
        provenance=_provenance(),
        parameters=parameters or {},
        model_path_sha256="a" * 64,
    )


def test_memory_cache_key_is_stable_and_parameter_sensitive() -> None:
    first = _cpu_cache_identity({"tile_size": 256, "tile_overlap": 16})
    same = _cpu_cache_identity({"tile_overlap": 16, "tile_size": 256})
    changed = _cpu_cache_identity({"tile_size": 128, "tile_overlap": 16})

    assert first.status is RuntimeCacheStatus.VERIFIED
    assert first.isolation == "loaded-session-instance"
    assert first.key_version == 2
    assert first.key_sha256 == same.key_sha256
    assert first.key_sha256 != changed.key_sha256


def test_runtime_cache_record_rejects_altered_material_fields_and_hash() -> None:
    identity = _cpu_cache_identity({"tile_size": 256, "tile_overlap": 16})

    altered_material = identity.model_dump(mode="json")
    altered_material["material"]["tiling"]["tile_size"] = 128
    with pytest.raises(ValueError, match="key SHA-256 does not match"):
        RuntimeCacheIdentity.model_validate(altered_material)

    altered_fields = identity.model_dump(mode="json")
    altered_fields["key_fields"] = [*altered_fields["key_fields"], "synthetic-field"]
    with pytest.raises(ValueError, match="key SHA-256 does not match"):
        RuntimeCacheIdentity.model_validate(altered_fields)

    false_hash = identity.model_dump(mode="json")
    false_hash["key_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="key SHA-256 does not match"):
        RuntimeCacheIdentity.model_validate(false_hash)

    stripped = identity.model_dump(mode="json")
    stripped["key_fields"] = []
    stripped["material"] = {"hardware_identity_sha256": None}
    stripped["key_sha256"] = runtime_cache_key_sha256(
        key_version=2,
        key_fields=[],
        material=stripped["material"],
    )
    with pytest.raises(ValueError, match="omits required key fields"):
        RuntimeCacheIdentity.model_validate(stripped)

    for field, empty_value, error in (
        ("runtime", {}, "runtime material is incomplete"),
        ("shapes", {}, "shapes material is incomplete"),
    ):
        semantically_empty = identity.model_dump(mode="json")
        semantically_empty["material"][field] = empty_value
        semantically_empty["key_sha256"] = runtime_cache_key_sha256(
            key_version=2,
            key_fields=semantically_empty["key_fields"],
            material=semantically_empty["material"],
        )
        with pytest.raises(ValueError, match=error):
            RuntimeCacheIdentity.model_validate(semantically_empty)


def test_runtime_cache_key_contract_accepts_v1_legacy_and_rejects_future_versions() -> None:
    key_fields = ["runtime", "dtype"]
    material = {"runtime": {"id": "fixture-v1"}, "dtype": "fp32"}
    legacy_key = runtime_cache_key_sha256(
        key_version=1,
        key_fields=key_fields,
        material=material,
    )
    legacy = RuntimeCacheIdentity(
        key_version=1,
        status=RuntimeCacheStatus.VERIFIED,
        key_sha256=legacy_key,
        scope="session",
        mode="memory",
        isolation="loaded-session-instance",
        key_fields=key_fields,
        material=material,
    )
    migrated_without_key = RuntimeCacheIdentity(
        key_version=1,
        status=RuntimeCacheStatus.UNVERIFIED,
        scope="unknown",
        mode="unknown",
        isolation="unverified",
        reasons=["evidence predates runtime cache identity"],
    )

    assert legacy.key_sha256 == legacy_key
    assert migrated_without_key.key_sha256 is None
    future = legacy.model_dump(mode="json")
    future["key_version"] = 3
    with pytest.raises(ValueError, match="Input should be 1 or 2"):
        RuntimeCacheIdentity.model_validate(future)


def test_cuda_cache_requires_verified_hardware_receipt_and_keys_immutable_identity() -> None:
    manifest = ManifestRepository().get("realplksr-spandrel")
    runtime = resolve_result_runtime(
        manifest,
        {
            "runtime_resolution": _runtime_payload(
                manifest,
                provider="torch-cuda",
                device="cuda",
                dtype="fp16",
            )
        },
        requested_device="cuda",
        requested_dtype="fp16",
    )
    common = dict(
        manifest=manifest,
        runtime=runtime,
        provenance=_provenance(cuda=True),
        parameters={"tile_size": 256, "tile_overlap": 16},
        model_path_sha256="a" * 64,
    )
    first = resolve_runtime_cache_identity(
        **common,
        hardware_receipt=_hardware_receipt(),
    )
    volatile_change = resolve_runtime_cache_identity(
        **common,
        hardware_receipt=_hardware_receipt(
            timestamp="2026-08-15T13:00:00Z", power_state="P2"
        ),
    )
    hardware_change = resolve_runtime_cache_identity(
        **common,
        hardware_receipt=_hardware_receipt(gpu_name="Fixture RTX 4090"),
    )
    tile_change = resolve_runtime_cache_identity(
        **{**common, "parameters": {"tile_size": 128, "tile_overlap": 16}},
        hardware_receipt=_hardware_receipt(),
    )

    assert first.status is RuntimeCacheStatus.VERIFIED
    assert first.key_version == 2
    assert first.material["hardware_identity_sha256"] == _hardware_receipt().hardware_identity_sha256
    assert first.material["code"]
    assert first.key_sha256 == volatile_change.key_sha256
    assert first.key_sha256 != hardware_change.key_sha256
    assert first.key_sha256 != tile_change.key_sha256


def test_cuda_cache_rejects_missing_incomplete_and_incompatible_receipts() -> None:
    manifest = ManifestRepository().get("realplksr-spandrel")
    runtime = resolve_result_runtime(
        manifest,
        {
            "runtime_resolution": _runtime_payload(
                manifest,
                provider="torch-cuda",
                device="cuda",
                dtype="fp16",
            )
        },
        requested_device="cuda",
        requested_dtype="fp16",
    )
    common = dict(
        manifest=manifest,
        runtime=runtime,
        provenance=_provenance(cuda=True),
        parameters={},
        model_path_sha256="a" * 64,
    )
    missing = resolve_runtime_cache_identity(**common)
    incomplete = resolve_runtime_cache_identity(
        **common,
        hardware_receipt={"schema_version": 1, "status": "verified"},
    )
    incompatible = resolve_runtime_cache_identity(
        **common,
        hardware_receipt=_hardware_receipt(dtype="fp32"),
    )
    inventory = resolve_runtime_cache_identity(
        **common,
        hardware_receipt=_hardware_receipt(scope=ReceiptScope.INVENTORY),
    )

    for identity, expected in (
        (missing, "hardware receipt is missing"),
        (incomplete, "hardware receipt is incompatible or incomplete"),
        (incompatible, "hardware receipt is incompatible"),
        (inventory, "hardware receipt is incompatible: scope is not execution"),
    ):
        assert identity.status is RuntimeCacheStatus.UNVERIFIED
        assert any(expected in reason for reason in identity.reasons)


def test_global_filesystem_cache_is_never_assumed_compatible() -> None:
    manifest = ManifestRepository().get("osediff")
    runtime = resolve_result_runtime(
        manifest,
        {
            "runtime_resolution": _runtime_payload(
                manifest,
                provider="torch-cuda",
                device="cuda",
                dtype="fp16",
            )
        },
        requested_device="cuda",
        requested_dtype="fp16",
    )
    identity = resolve_runtime_cache_identity(
        manifest=manifest,
        runtime=runtime,
        provenance=_provenance(external=True, cuda=True),
        parameters={},
        model_path_sha256="a" * 64,
    )

    assert identity.status is RuntimeCacheStatus.UNVERIFIED
    assert identity.isolation == "global-reuse-refused"
    assert any("not managed" in reason for reason in identity.reasons)


def test_hybrid_session_cache_directory_is_scoped_and_removed() -> None:
    manifest = ManifestRepository().get("mflux-seedvr2-3b")
    directory = create_session_cache_directory(manifest)

    assert directory is not None
    assert directory.is_dir()
    assert directory.name.startswith("raster-upscale-mflux-seedvr2-3b-runtime-")
    marker = directory / "marker"
    marker.write_text("fixture", encoding="utf-8")

    remove_session_cache_directory(directory)
    assert not directory.exists()

    runtime = resolve_result_runtime(
        manifest,
        {
            "runtime_resolution": _runtime_payload(
                manifest,
                provider="mlx-metal",
                device="mlx",
                dtype="fp16",
            )
        },
        requested_device="mlx",
        requested_dtype="fp16",
    )
    identity = resolve_runtime_cache_identity(
        manifest=manifest,
        runtime=runtime,
        provenance=_provenance(external=True),
        parameters={"quantize_bits": 8},
        model_path_sha256="a" * 64,
    )
    assert identity.status is RuntimeCacheStatus.UNVERIFIED
    assert identity.isolation == "isolated-session-directory-partial"
    assert "system managed" in identity.reasons[-1]


def test_session_cache_removal_rejects_unexpected_path(tmp_path: Path) -> None:
    path = tmp_path / "not-a-runtime-cache"
    path.mkdir()

    try:
        remove_session_cache_directory(path)
    except ValueError as exc:
        assert "refusing" in str(exc)
    else:  # pragma: no cover - safety assertion
        raise AssertionError("unexpected cache directory should be rejected")
    assert path.is_dir()
