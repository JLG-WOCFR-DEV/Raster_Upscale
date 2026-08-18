from __future__ import annotations

import ast
import importlib
import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from raster_upscale.benchmark.schema import BenchmarkSessionRecord
from raster_upscale.measurement import (
    AcceleratorMemoryMetricRecord,
    BackendFamily,
    HostIdentityRecord,
    MeasurementQualificationRecord,
    MeasurementQualificationStatus,
    PerformanceProtocolRecord,
    PerformanceSampleRecord,
    ReceiptScope,
    RuntimeCacheIdentityRecord,
    SourceMode,
    VerificationStatus,
    build_performance_measurement,
    collect_hardware_receipt,
    collect_source_identity,
    collectors,
    hash_source_tree,
)
from raster_upscale.runs.measurement_validation import (
    validate_measurement_qualification_contract,
)
from raster_upscale.runs.runtime import (
    RuntimeRequestRecord,
    RuntimeResolutionRecord,
    RuntimeResolutionStatus,
    RuntimeResolvedRecord,
)
from raster_upscale.runs.runtime_cache import (
    RuntimeCacheIdentity,
    RuntimeCacheStatus,
    runtime_cache_key_sha256,
    unresolved_runtime_cache,
)
from raster_upscale.runs.schema import RunRecord


def _source_identity(tmp_path: Path):
    root = tmp_path / "export"
    package = root / "src" / "raster_upscale"
    package.mkdir(parents=True)
    (root / "pyproject.toml").write_text("[project]\nname='fixture'\n", encoding="utf-8")
    (package / "__init__.py").write_text("VERSION = 1\n", encoding="utf-8")
    return collect_source_identity(
        project_root=root,
        package_root=package,
        package_version="0.5.0",
    )


def _fake_torch(*, uuid: str = "fixture-uuid"):
    properties = SimpleNamespace(
        name="Fixture RTX",
        uuid=uuid,
        major=8,
        minor=9,
        multi_processor_count=76,
        total_memory=16 * 1024**3,
        pci_domain_id=0,
        pci_bus_id=1,
        pci_device_id=0,
    )
    return SimpleNamespace(
        version=SimpleNamespace(cuda="13.0"),
        _C=SimpleNamespace(_cuda_getCompiledVersion=lambda: 13000),
        cuda=SimpleNamespace(get_device_properties=lambda index: properties),
    )


def _fake_nvidia_smi(
    fields: tuple[str, ...],
    *,
    driver: str = "610.62",
    pstate: str = "P8",
) -> str:
    if "driver_version" in fields:
        return f"0, GPU-fixture-uuid, 00000000:01:00.0, Fixture RTX, {driver}, 16376\n"
    return f"0, GPU-fixture-uuid, Enabled, {pstate}, 320.00, 320.00, Default\n"


def _cuda_receipt(
    tmp_path: Path,
    *,
    scope: ReceiptScope = ReceiptScope.EXECUTION,
    resolved_dtype: str | None = "bf16",
    driver: str = "610.62",
    pstate: str = "P8",
    observed_at: datetime | None = None,
):
    return collect_hardware_receipt(
        scope=scope,
        backend_family=BackendFamily.CUDA,
        runtime_id="spandrel-pytorch",
        framework="pytorch-spandrel",
        provider="torch-cuda",
        requested_device="cuda",
        resolved_device="cuda" if scope is ReceiptScope.EXECUTION else None,
        requested_dtype="bf16",
        resolved_dtype=resolved_dtype,
        source_identity=_source_identity(tmp_path),
        package_versions={"torch": "2.13.0+cu130", "spandrel": "0.4.2"},
        torch_module=_fake_torch(),
        nvidia_smi=lambda fields: _fake_nvidia_smi(
            fields,
            driver=driver,
            pstate=pstate,
        ),
        host=HostIdentityRecord(
            os="Windows",
            os_release="11",
            machine="AMD64",
            processor="Fixture CPU",
        ),
        observed_at=observed_at
        or datetime(2026, 8, 15, tzinfo=timezone.utc),  # noqa: UP017
    )


def _verified_performance_cache(
    receipt,
    *,
    key_version: int = 2,
    hardware_identity_sha256: str | None = None,
) -> RuntimeCacheIdentity:
    identity = hardware_identity_sha256 or receipt.hardware_identity_sha256
    driver = {
        "family": "cuda",
        "status": "verified",
        "source": "hardware-receipt",
        "hardware_identity_sha256": identity,
    }
    material = {
        "hardware_identity_sha256": identity,
        "weights": [],
        "code": [],
        "runtime": {
            "id": receipt.runtime.runtime_id,
            "framework": receipt.runtime.framework,
            "execution": "in-process",
            "environment_sha256": "e" * 64,
            "conversion": {"mode": "none", "format": None, "cacheable": False},
        },
        "provider": receipt.runtime.provider,
        "device": {
            "requested": receipt.runtime.requested_device,
            "resolved": receipt.runtime.resolved_device,
            "fingerprint": driver,
        },
        "driver": driver,
        "dtype": receipt.runtime.resolved_dtype,
        "quantization": {},
        "tiling": {"tile_size": 96, "tile_overlap": 32},
        "shapes": {"profile": "dynamic-per-request"},
    }
    key_fields = ["runtime", "provider", "device", "driver", "dtype", "shapes"]
    return RuntimeCacheIdentity(
        key_version=key_version,
        status=RuntimeCacheStatus.VERIFIED,
        key_sha256=runtime_cache_key_sha256(
            key_version=key_version,
            key_fields=key_fields,
            material=material,
        ),
        scope="session",
        mode="memory",
        isolation="loaded-session-instance",
        key_fields=key_fields,
        material=material,
    )


def test_source_tree_hash_is_byte_exact_and_path_deterministic(tmp_path: Path) -> None:
    left = tmp_path / "left"
    right = tmp_path / "right"
    left.mkdir()
    right.mkdir()
    (left / "module.py").write_bytes(b"value = 1\n")
    (right / "module.py").write_bytes(b"value = 1\n")

    assert hash_source_tree(left) == hash_source_tree(right)

    (right / "module.py").write_bytes(b"value = 1\r\n")
    assert hash_source_tree(left) != hash_source_tree(right)


def test_source_tree_rejects_portable_casefold_and_unicode_collisions(
    tmp_path: Path,
) -> None:
    root = tmp_path / "portable-collision"
    root.mkdir()
    first = root / "Caf\u00e9.py"
    second = root / "cafe\u0301.py"
    first.write_text("FIRST = 1\n", encoding="utf-8")
    second.write_text("SECOND = 2\n", encoding="utf-8")
    if len(list(root.iterdir())) < 2:
        pytest.skip("filesystem normalizes colliding Unicode names before the application")

    with pytest.raises(ValueError, match="portable path collision"):
        hash_source_tree(root)


def test_git_identity_uses_full_revision_and_scoped_dirty_status(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "checkout"
    package = root / "src" / "raster_upscale"
    package.mkdir(parents=True)
    (root / ".git").mkdir()
    (package / "core.py").write_text("VALUE = 1\n", encoding="utf-8")
    calls: list[tuple[str, ...]] = []

    def fake_git_output(root: Path, *arguments: str) -> str:
        calls.append(arguments)
        return "a" * 40 if arguments[0] == "rev-parse" else " M src/raster_upscale/core.py"

    monkeypatch.setattr(collectors, "_git_output", fake_git_output)
    identity = collect_source_identity(
        project_root=root,
        package_root=package,
        package_version="0.5.0",
    )

    assert identity.status is VerificationStatus.VERIFIED
    assert identity.source_mode is SourceMode.GIT_CHECKOUT
    assert identity.git_revision == "a" * 40
    assert identity.git_dirty is True
    assert "dirty" in identity.warnings[0]
    status_call = next(call for call in calls if call[0] == "status")
    assert status_call[-1] == "src/raster_upscale"
    assert str(root) not in identity.model_dump_json()


@pytest.mark.parametrize("length", [41, 63])
def test_git_identity_rejects_noncanonical_object_id_lengths(
    tmp_path: Path,
    length: int,
) -> None:
    identity = _source_identity(tmp_path)
    payload = identity.model_dump(mode="json")
    payload["git_revision"] = "a" * length

    with pytest.raises(ValidationError, match="string_pattern_mismatch"):
        type(identity).model_validate(payload)


def test_source_identity_failures_never_expose_exception_paths(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "private-checkout"
    package = root / "src" / "raster_upscale"
    package.mkdir(parents=True)
    (root / ".git").mkdir()
    (package / "core.py").write_text("VALUE = 1\n", encoding="utf-8")
    private_path = r"C:\Users\alice\secret\checkout\src\raster_upscale"

    def fail_git(root: Path, *arguments: str) -> str:
        raise subprocess.CalledProcessError(1, ["git"], stderr=private_path)

    monkeypatch.setattr(collectors, "_git_output", fail_git)
    identity = collect_source_identity(
        project_root=root,
        package_root=package,
        package_version="0.5.0",
    )
    serialized = identity.model_dump_json()

    assert identity.status is VerificationStatus.UNVERIFIED
    assert private_path not in serialized
    assert str(root) not in serialized
    assert all(private_path not in reason for reason in identity.reasons)


def test_package_fingerprint_failure_does_not_serialize_private_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    package = tmp_path / "installed" / "raster_upscale"
    package.mkdir(parents=True)
    private_path = r"C:\Users\alice\private-package"

    def fail_hash(root: Path) -> str:
        raise PermissionError(private_path)

    monkeypatch.setattr(collectors, "hash_source_tree", fail_hash)
    identity = collect_source_identity(
        package_root=package,
        package_version="0.5.0",
    )

    assert identity.status is VerificationStatus.UNVERIFIED
    assert private_path not in identity.model_dump_json()
    assert str(package) not in identity.model_dump_json()


def test_cuda_execution_receipt_is_complete_and_self_authenticating(tmp_path: Path) -> None:
    receipt = _cuda_receipt(tmp_path)

    assert receipt.status is VerificationStatus.VERIFIED
    assert receipt.scope is ReceiptScope.EXECUTION
    assert receipt.accelerator is not None
    assert receipt.accelerator.uuid == "fixture-uuid"
    assert receipt.accelerator.driver_version == "610.62"
    assert receipt.runtime.resolved_dtype == "bf16"
    assert receipt.memory_definitions[0].metric_id == "torch.cuda.max_memory_allocated"
    assert "total board VRAM" in receipt.memory_definitions[0].excludes
    assert not receipt.reasons

    payload = receipt.model_dump(mode="json")
    payload["accelerator"]["driver_version"] = "999.0"
    with pytest.raises(ValidationError, match="hardware_identity_sha256"):
        type(receipt).model_validate(payload)


def test_source_and_hardware_auto_hashes_are_revalidated_before_serialization(
    tmp_path: Path,
) -> None:
    source = _source_identity(tmp_path / "source")
    source.warnings.append("mutated after validation")
    with pytest.raises(ValueError, match="source_identity_sha256"):
        source.model_dump(mode="json")

    receipt = _cuda_receipt(tmp_path / "receipt")
    receipt.warnings.append("mutated after validation")
    with pytest.raises(ValueError, match="receipt_sha256"):
        receipt.model_dump(mode="json")


def test_qualified_cuda_measurement_requires_matching_verified_cache(
    tmp_path: Path,
) -> None:
    receipt = _cuda_receipt(tmp_path)
    runtime = RuntimeResolutionRecord(
        status=RuntimeResolutionStatus.VERIFIED,
        requested=RuntimeRequestRecord(provider="auto", device="cuda", dtype="bf16"),
        resolved=RuntimeResolvedRecord(
            runtime_id="spandrel-pytorch",
            framework="pytorch-spandrel",
            execution="in-process",
            provider="torch-cuda",
            device="cuda",
            dtype="bf16",
            conversion={},
            cache={},
        ),
    )
    qualification = MeasurementQualificationRecord(
        profile_id="s10-warm-v1",
        status=MeasurementQualificationStatus.QUALIFIED,
    )
    cache = _verified_performance_cache(receipt)

    validate_measurement_qualification_contract(
        qualification=qualification,
        hardware_receipt=receipt,
        runtime=runtime,
        runtime_cache=cache,
    )

    with pytest.raises(ValueError, match="verified runtime cache"):
        validate_measurement_qualification_contract(
            qualification=qualification,
            hardware_receipt=receipt,
            runtime=runtime,
            runtime_cache=unresolved_runtime_cache("fixture cache is unresolved"),
        )

    legacy_cache = _verified_performance_cache(receipt, key_version=1)
    with pytest.raises(ValueError, match="runtime cache key version 2"):
        validate_measurement_qualification_contract(
            qualification=qualification,
            hardware_receipt=receipt,
            runtime=runtime,
            runtime_cache=legacy_cache,
        )


def test_run_and_session_revalidate_nested_contracts_before_serialization(
    tmp_path: Path,
) -> None:
    receipt = _cuda_receipt(tmp_path)
    runtime = RuntimeResolutionRecord(
        status=RuntimeResolutionStatus.VERIFIED,
        requested=RuntimeRequestRecord(provider="auto", device="cuda", dtype="bf16"),
        resolved=RuntimeResolvedRecord(
            runtime_id="spandrel-pytorch",
            framework="pytorch-spandrel",
            execution="in-process",
            provider="torch-cuda",
            device="cuda",
            dtype="bf16",
            conversion={},
            cache={},
        ),
    )
    qualification = MeasurementQualificationRecord(
        profile_id="s10-warm-v1",
        status=MeasurementQualificationStatus.QUALIFIED,
    )
    cache = _verified_performance_cache(receipt)
    created_at = datetime(2026, 8, 15, 12, 0, tzinfo=timezone.utc)  # noqa: UP017
    run = RunRecord(
        run_id="fixture-qualified-run",
        created_at=created_at,
        status="succeeded",
        runtime=runtime,
        runtime_cache=cache.model_copy(deep=True),
        hardware_receipt=receipt,
        measurement_qualification=qualification.model_copy(deep=True),
        request={
            "model_id": "fixture-model",
            "source_path": "fixture.png",
            "device": "cuda",
            "dtype": "bf16",
            "seed": 42,
        },
        model_manifest={},
        environment={
            "os": "Windows",
            "os_release": "11",
            "machine": "AMD64",
            "processor": "fixture",
            "python": "3.13.7",
            "executable": "python",
        },
    )
    session = BenchmarkSessionRecord(
        session_id="fixture-qualified-session",
        created_at=created_at,
        model_id="fixture-model",
        corpus_manifest="corpus.json",
        corpus_sha256="1" * 64,
        device="cuda",
        dtype="bf16",
        runtime=runtime,
        runtime_cache=cache.model_copy(deep=True),
        hardware_receipt=receipt,
        measurement_qualification=qualification.model_copy(deep=True),
        seed=42,
    )

    assert run.model_dump(mode="json")["measurement_qualification"]["status"] == "qualified"
    assert (
        session.model_dump(mode="json")["measurement_qualification"]["status"]
        == "qualified"
    )
    schema_mutated_run = run.model_copy(deep=True)
    schema_mutated_session = session.model_copy(deep=True)
    schema_mutated_run.schema_version = 5  # type: ignore[assignment]
    schema_mutated_session.schema_version = 5  # type: ignore[assignment]
    with pytest.raises(ValueError, match="serialized schema_version"):
        schema_mutated_run.model_dump(mode="json")
    with pytest.raises(ValueError, match="serialized schema_version"):
        schema_mutated_session.model_dump(mode="json")

    run.runtime_cache.material["tiling"] = {"tile_size": 128}
    session.runtime_cache.material["tiling"] = {"tile_size": 128}

    with pytest.raises(ValueError, match="runtime cache key SHA-256 does not match"):
        run.model_dump(mode="json")
    with pytest.raises(ValueError, match="runtime cache key SHA-256 does not match"):
        session.model_dump(mode="json")


def test_inventory_receipt_does_not_claim_resolved_execution_dtype(tmp_path: Path) -> None:
    receipt = _cuda_receipt(
        tmp_path,
        scope=ReceiptScope.INVENTORY,
        resolved_dtype=None,
    )

    assert receipt.status is VerificationStatus.VERIFIED
    assert receipt.runtime.resolved_device is None
    assert receipt.runtime.resolved_dtype is None


def test_cuda_receipt_fails_closed_without_nvidia_smi(tmp_path: Path) -> None:
    def missing_nvidia_smi(fields: tuple[str, ...]) -> str:
        raise FileNotFoundError("fixture nvidia-smi missing")

    receipt = collect_hardware_receipt(
        scope=ReceiptScope.EXECUTION,
        backend_family=BackendFamily.CUDA,
        runtime_id="spandrel-pytorch",
        framework="pytorch-spandrel",
        provider="torch-cuda",
        requested_device="cuda",
        resolved_device="cuda",
        requested_dtype="bf16",
        resolved_dtype="bf16",
        source_identity=_source_identity(tmp_path),
        package_versions={"torch": "2.13.0+cu130", "spandrel": "0.4.2"},
        torch_module=_fake_torch(),
        nvidia_smi=missing_nvidia_smi,
        host=HostIdentityRecord(
            os="Windows", os_release="11", machine="AMD64", processor=None
        ),
    )

    assert receipt.status is VerificationStatus.UNVERIFIED
    assert any("nvidia-smi" in reason for reason in receipt.reasons)
    assert any("power mode" in warning for warning in receipt.warnings)


def test_legacy_torch_properties_without_uuid_or_pci_remain_unverified(
    tmp_path: Path,
) -> None:
    properties_without_identity = SimpleNamespace(
        name="Fixture RTX",
        major=8,
        minor=9,
        multi_processor_count=76,
        total_memory=16 * 1024**3,
    )
    old_torch = SimpleNamespace(
        version=SimpleNamespace(cuda="11.8"),
        _C=SimpleNamespace(_cuda_getCompiledVersion=lambda: 11080),
        cuda=SimpleNamespace(get_device_properties=lambda index: properties_without_identity),
    )
    receipt = collect_hardware_receipt(
        scope=ReceiptScope.EXECUTION,
        backend_family=BackendFamily.CUDA,
        runtime_id="spandrel-pytorch",
        framework="pytorch-spandrel",
        provider="torch-cuda",
        requested_device="cuda:1",
        resolved_device="cuda:1",
        requested_dtype="fp16",
        resolved_dtype="fp16",
        source_identity=_source_identity(tmp_path),
        package_versions={"torch": "2.0.1+cu118", "spandrel": "0.4.2"},
        torch_module=old_torch,
        device_index=1,
        nvidia_smi=lambda fields: (
            "2, GPU-fixture-uuid, 00000000:01:00.0, Fixture RTX, 535.1, 16376\n"
        ),
        host=HostIdentityRecord(
            os="Windows", os_release="11", machine="AMD64", processor="Fixture CPU"
        ),
    )

    assert receipt.status is VerificationStatus.UNVERIFIED
    assert receipt.accelerator is not None
    assert receipt.accelerator.uuid is None
    assert receipt.accelerator.pci_bus_id is None
    assert receipt.accelerator.nvidia_smi_index is None
    assert any("safely correlate" in reason for reason in receipt.reasons)


def test_torch_pci_identity_safely_correlates_nvidia_uuid(tmp_path: Path) -> None:
    properties_with_pci = SimpleNamespace(
        name="Fixture RTX",
        major=8,
        minor=9,
        multi_processor_count=76,
        total_memory=16 * 1024**3,
        pci_domain_id=0,
        pci_bus_id=1,
        pci_device_id=0,
    )
    old_torch = SimpleNamespace(
        version=SimpleNamespace(cuda="11.8"),
        _C=SimpleNamespace(_cuda_getCompiledVersion=lambda: 11080),
        cuda=SimpleNamespace(get_device_properties=lambda index: properties_with_pci),
    )

    receipt = collect_hardware_receipt(
        scope=ReceiptScope.EXECUTION,
        backend_family=BackendFamily.CUDA,
        runtime_id="spandrel-pytorch",
        framework="pytorch-spandrel",
        provider="torch-cuda",
        requested_device="cuda",
        resolved_device="cuda",
        requested_dtype="fp16",
        resolved_dtype="fp16",
        source_identity=_source_identity(tmp_path),
        package_versions={"torch": "2.0.1+cu118", "spandrel": "0.4.2"},
        torch_module=old_torch,
        nvidia_smi=lambda fields: (
            "0, GPU-fixture-uuid, 00000000:01:00.0, Fixture RTX, 535.1, 16376\n"
            if "driver_version" in fields
            else "0, GPU-fixture-uuid, Enabled, P8, 320.00, 320.00, Default\n"
        ),
        host=HostIdentityRecord(
            os="Windows", os_release="11", machine="AMD64", processor="Fixture CPU"
        ),
    )

    assert receipt.status is VerificationStatus.VERIFIED
    assert receipt.accelerator is not None
    assert receipt.accelerator.uuid == "fixture-uuid"
    assert receipt.accelerator.pci_bus_id == "0:1:00.0"


def test_conflicting_torch_and_nvidia_pci_identity_is_never_merged(tmp_path: Path) -> None:
    receipt = collect_hardware_receipt(
        scope=ReceiptScope.EXECUTION,
        backend_family=BackendFamily.CUDA,
        runtime_id="spandrel-pytorch",
        framework="pytorch-spandrel",
        provider="torch-cuda",
        requested_device="cuda",
        resolved_device="cuda:0",
        requested_dtype="bf16",
        resolved_dtype="bf16",
        source_identity=_source_identity(tmp_path),
        package_versions={"torch": "2.13.0+cu130", "spandrel": "0.4.2"},
        torch_module=_fake_torch(),
        nvidia_smi=lambda fields: (
            "0, GPU-fixture-uuid, 00000000:02:00.0, Fixture RTX, 610.62, 16376\n"
        ),
        host=HostIdentityRecord(
            os="Windows", os_release="11", machine="AMD64", processor="Fixture CPU"
        ),
    )

    assert receipt.status is VerificationStatus.UNVERIFIED
    assert receipt.accelerator is not None
    assert receipt.accelerator.driver_version is None
    assert receipt.accelerator.nvidia_smi_index is None
    assert any("safely correlate" in reason for reason in receipt.reasons)


def test_torch_and_nvidia_probe_errors_never_expose_private_paths(tmp_path: Path) -> None:
    private_path = r"C:\Users\alice\secret\cuda\driver.dll"

    def fail_torch(_index: int) -> object:
        raise RuntimeError(private_path)

    def fail_nvidia(_fields: tuple[str, ...]) -> str:
        raise OSError(private_path)

    broken_torch = SimpleNamespace(
        version=SimpleNamespace(cuda="13.0"),
        _C=SimpleNamespace(_cuda_getCompiledVersion=lambda: 13000),
        cuda=SimpleNamespace(get_device_properties=fail_torch),
    )
    receipt = collect_hardware_receipt(
        scope=ReceiptScope.EXECUTION,
        backend_family=BackendFamily.CUDA,
        runtime_id="spandrel-pytorch",
        framework="pytorch-spandrel",
        provider="torch-cuda",
        requested_device="cuda",
        resolved_device="cuda:0",
        requested_dtype="bf16",
        resolved_dtype="bf16",
        source_identity=_source_identity(tmp_path),
        package_versions={"torch": "2.13.0+cu130", "spandrel": "0.4.2"},
        torch_module=broken_torch,
        nvidia_smi=fail_nvidia,
        host=HostIdentityRecord(
            os="Windows", os_release="11", machine="AMD64", processor="Fixture CPU"
        ),
    )
    serialized = receipt.model_dump_json()

    assert private_path not in serialized
    assert "Torch CUDA device probe failed (RuntimeError)" in receipt.reasons
    assert "nvidia-smi core probe unavailable (OSError)" in receipt.reasons


def test_nvidia_power_probe_error_never_exposes_private_paths(tmp_path: Path) -> None:
    private_path = r"C:\Users\alice\secret\nvidia-smi.exe"

    def nvidia_smi(fields: tuple[str, ...]) -> str:
        if "driver_version" in fields:
            return _fake_nvidia_smi(fields)
        raise RuntimeError(private_path)

    receipt = collect_hardware_receipt(
        scope=ReceiptScope.EXECUTION,
        backend_family=BackendFamily.CUDA,
        runtime_id="spandrel-pytorch",
        framework="pytorch-spandrel",
        provider="torch-cuda",
        requested_device="cuda",
        resolved_device="cuda:0",
        requested_dtype="bf16",
        resolved_dtype="bf16",
        source_identity=_source_identity(tmp_path),
        package_versions={"torch": "2.13.0+cu130", "spandrel": "0.4.2"},
        torch_module=_fake_torch(),
        nvidia_smi=nvidia_smi,
        host=HostIdentityRecord(
            os="Windows", os_release="11", machine="AMD64", processor="Fixture CPU"
        ),
    )

    assert receipt.status is VerificationStatus.VERIFIED
    assert receipt.power.reason == "power mode unavailable (RuntimeError)"
    assert private_path not in receipt.model_dump_json()


def test_receipt_identity_changes_with_driver_and_dtype_but_not_pstate_or_time(
    tmp_path: Path,
) -> None:
    base = _cuda_receipt(tmp_path / "base")
    driver = _cuda_receipt(tmp_path / "driver", driver="611.00")
    dtype = _cuda_receipt(tmp_path / "dtype", resolved_dtype="fp32")
    pstate = _cuda_receipt(
        tmp_path / "pstate",
        pstate="P0",
        observed_at=datetime(2026, 8, 16, tzinfo=timezone.utc),  # noqa: UP017
    )

    assert base.hardware_identity_sha256 != driver.hardware_identity_sha256
    assert base.hardware_identity_sha256 != dtype.hardware_identity_sha256
    assert base.hardware_identity_sha256 == pstate.hardware_identity_sha256
    assert base.receipt_sha256 != pstate.receipt_sha256


@pytest.mark.parametrize(
    ("family", "host", "packages", "runtime_id", "framework", "provider", "device"),
    [
        (
            BackendFamily.CPU,
            HostIdentityRecord(os="Windows", os_release="11", machine="AMD64"),
            {"Pillow": "12.3.0"},
            "pillow-lanczos",
            "pillow",
            "pillow-cpu",
            "cpu",
        ),
        (
            BackendFamily.MLX,
            HostIdentityRecord(os="Darwin", os_release="26.0", machine="arm64"),
            {"mlx": "0.30.0", "mflux": "0.16.0"},
            "mflux-mlx",
            "mlx",
            "mlx-metal",
            "mlx",
        ),
    ],
)
def test_non_cuda_receipts_apply_backend_conditional_requirements(
    tmp_path: Path,
    family: BackendFamily,
    host: HostIdentityRecord,
    packages: dict[str, str],
    runtime_id: str,
    framework: str,
    provider: str,
    device: str,
) -> None:
    receipt = collect_hardware_receipt(
        scope=ReceiptScope.EXECUTION,
        backend_family=family,
        runtime_id=runtime_id,
        framework=framework,
        provider=provider,
        requested_device=device,
        resolved_device=device,
        requested_dtype="fp32",
        resolved_dtype="fp32",
        source_identity=_source_identity(tmp_path),
        package_versions=packages,
        host=host,
    )

    assert receipt.status is VerificationStatus.VERIFIED
    assert receipt.accelerator is None
    assert any("power mode" in warning for warning in receipt.warnings)


def test_performance_contract_retains_raw_samples_and_qualifies_execution_receipt(
    tmp_path: Path,
) -> None:
    receipt = _cuda_receipt(tmp_path)
    runtime_cache = _verified_performance_cache(receipt)
    protocol = PerformanceProtocolRecord(
        cuda_synchronization="before-and-after",
        warmup_count=1,
        measured_count=3,
    )
    samples = [
        PerformanceSampleRecord(phase="first", index=0, infer_seconds=0.5),
        PerformanceSampleRecord(phase="warmup", index=0, infer_seconds=0.4),
        PerformanceSampleRecord(phase="measured", index=0, infer_seconds=0.1),
        PerformanceSampleRecord(phase="measured", index=1, infer_seconds=0.2),
        PerformanceSampleRecord(phase="measured", index=2, infer_seconds=0.3),
    ]
    measurement = build_performance_measurement(
        measurement_id="fixture-s10",
        receipt=receipt,
        model_id="fixture-model",
        input_sha256="1" * 64,
        input_width=100,
        input_height=100,
        output_width=400,
        output_height=400,
        load_seconds=1.25,
        protocol=protocol,
        samples=samples,
        runtime_cache=runtime_cache,
        tile_size=96,
        tile_overlap=32,
        created_at=datetime(2026, 8, 15, 12, 0, tzinfo=timezone.utc),  # noqa: UP017
    )

    assert measurement.qualification.status is MeasurementQualificationStatus.QUALIFIED
    assert measurement.summary is not None
    assert measurement.summary.warm_p50_seconds == pytest.approx(0.2)
    assert measurement.summary.warm_p95_seconds == pytest.approx(0.29)
    assert measurement.summary.output_megapixels_per_second_at_p50_latency == pytest.approx(0.8)
    assert [sample.infer_seconds for sample in measurement.samples] == [0.5, 0.4, 0.1, 0.2, 0.3]
    assert measurement.backend_family is BackendFamily.CUDA
    assert isinstance(measurement.runtime_cache, RuntimeCacheIdentityRecord)
    assert measurement.runtime_cache.model_dump(mode="json") == runtime_cache.model_dump(
        mode="json"
    )

    for field in (
        "warm_p50_seconds",
        "warm_p95_seconds",
        "output_megapixels_per_second_at_p50_latency",
    ):
        payload = measurement.model_dump(mode="json")
        payload["summary"][field] += 0.01
        with pytest.raises(
            ValidationError,
            match="summary does not match raw samples and dimensions",
        ):
            type(measurement).model_validate(payload)

    payload = measurement.model_dump(mode="json")
    payload["output_width"] += 1
    with pytest.raises(
        ValidationError,
        match="summary does not match raw samples and dimensions",
    ):
        type(measurement).model_validate(payload)

    for cache_update, error in (
        ({"status": "unverified", "reasons": ["fixture"]}, "verified runtime cache"),
        (
            {
                "key_version": 1,
                "key_sha256": runtime_cache_key_sha256(
                    key_version=1,
                    key_fields=runtime_cache.key_fields,
                    material=runtime_cache.material,
                ),
            },
            "runtime cache key version 2",
        ),
    ):
        payload = measurement.model_dump(mode="json")
        payload["runtime_cache"].update(cache_update)
        with pytest.raises(
            ValidationError,
            match=error,
        ):
            type(measurement).model_validate(payload)

    minimal_material = {
        "hardware_identity_sha256": receipt.hardware_identity_sha256,
    }
    payload = measurement.model_dump(mode="json")
    payload["runtime_cache"] = {
        "key_version": 2,
        "status": "verified",
        "key_sha256": runtime_cache_key_sha256(
            key_version=2,
            key_fields=[],
            material=minimal_material,
        ),
        "scope": "unknown",
        "mode": "unknown",
        "isolation": "unverified",
        "key_fields": [],
        "material": minimal_material,
        "reasons": [],
    }
    with pytest.raises(ValidationError, match="omits required key fields"):
        type(measurement).model_validate(payload)

    for field, empty_value, error in (
        ("runtime", {}, "runtime material is incomplete"),
        ("shapes", {}, "shapes material is incomplete"),
    ):
        payload = measurement.model_dump(mode="json")
        cache_payload = payload["runtime_cache"]
        cache_payload["material"][field] = empty_value
        cache_payload["key_sha256"] = runtime_cache_key_sha256(
            key_version=2,
            key_fields=cache_payload["key_fields"],
            material=cache_payload["material"],
        )
        with pytest.raises(ValidationError, match=error):
            type(measurement).model_validate(payload)

    mismatched_cache = _verified_performance_cache(
        receipt,
        hardware_identity_sha256="f" * 64,
    )
    payload = measurement.model_dump(mode="json")
    payload["runtime_cache"] = mismatched_cache.model_dump(mode="json")
    with pytest.raises(
        ValidationError,
        match="hardware identity does not match the receipt",
    ):
        type(measurement).model_validate(payload)

    payload = measurement.model_dump(mode="json")
    payload["protocol"]["cuda_synchronization"] = "not-applicable"
    with pytest.raises(
        ValidationError,
        match="qualified CUDA measurement requires synchronization before and after",
    ):
        type(measurement).model_validate(payload)

    payload = measurement.model_dump(mode="json")
    payload["backend_family"] = "cpu"
    with pytest.raises(
        ValidationError,
        match="qualified non-CUDA measurement must mark CUDA synchronization not applicable",
    ):
        type(measurement).model_validate(payload)

    measurement.samples[-1].infer_seconds += 0.1
    with pytest.raises(
        ValueError,
        match="summary does not match raw samples and dimensions",
    ):
        measurement.model_dump(mode="json")


def test_performance_serialization_revalidates_mutated_cache_material(
    tmp_path: Path,
) -> None:
    receipt = _cuda_receipt(tmp_path)
    measurement = build_performance_measurement(
        measurement_id="fixture-mutated-cache",
        receipt=receipt,
        model_id="fixture-model",
        input_sha256="5" * 64,
        input_width=16,
        input_height=16,
        output_width=64,
        output_height=64,
        load_seconds=0.5,
        protocol=PerformanceProtocolRecord(
            cuda_synchronization="before-and-after",
            warmup_count=0,
            measured_count=3,
        ),
        samples=[
            PerformanceSampleRecord(phase="first", index=0, infer_seconds=0.2),
            PerformanceSampleRecord(phase="measured", index=0, infer_seconds=0.1),
            PerformanceSampleRecord(phase="measured", index=1, infer_seconds=0.1),
            PerformanceSampleRecord(phase="measured", index=2, infer_seconds=0.1),
        ],
        runtime_cache=_verified_performance_cache(receipt),
    )
    assert measurement.runtime_cache is not None
    measurement.runtime_cache.material["tiling"] = {"tile_size": 128}

    with pytest.raises(ValueError, match="runtime cache key SHA-256 does not match"):
        measurement.model_dump(mode="json")


def test_cuda_performance_without_linked_cache_v2_is_unqualified(tmp_path: Path) -> None:
    measurement = build_performance_measurement(
        measurement_id="fixture-cache-missing",
        receipt=_cuda_receipt(tmp_path),
        model_id="fixture-model",
        input_sha256="4" * 64,
        input_width=16,
        input_height=16,
        output_width=64,
        output_height=64,
        load_seconds=0.5,
        protocol=PerformanceProtocolRecord(
            cuda_synchronization="before-and-after",
            warmup_count=0,
            measured_count=3,
        ),
        samples=[
            PerformanceSampleRecord(phase="first", index=0, infer_seconds=0.2),
            PerformanceSampleRecord(phase="measured", index=0, infer_seconds=0.1),
            PerformanceSampleRecord(phase="measured", index=1, infer_seconds=0.1),
            PerformanceSampleRecord(phase="measured", index=2, infer_seconds=0.1),
        ],
    )

    assert measurement.qualification.status is MeasurementQualificationStatus.UNQUALIFIED
    assert "verified runtime cache" in measurement.qualification.reasons[0]


def test_inventory_receipt_cannot_qualify_performance(tmp_path: Path) -> None:
    receipt = _cuda_receipt(
        tmp_path,
        scope=ReceiptScope.INVENTORY,
        resolved_dtype=None,
    )
    measurement = build_performance_measurement(
        measurement_id="fixture-inventory",
        receipt=receipt,
        model_id="fixture-model",
        input_sha256="2" * 64,
        input_width=16,
        input_height=16,
        output_width=64,
        output_height=64,
        load_seconds=0.5,
        protocol=PerformanceProtocolRecord(
            cuda_synchronization="before-and-after",
            warmup_count=0,
            measured_count=3,
        ),
        samples=[
            PerformanceSampleRecord(phase="first", index=0, infer_seconds=0.2),
            PerformanceSampleRecord(phase="measured", index=0, infer_seconds=0.1),
            PerformanceSampleRecord(phase="measured", index=1, infer_seconds=0.1),
            PerformanceSampleRecord(phase="measured", index=2, infer_seconds=0.1),
        ],
    )

    assert measurement.qualification.status is MeasurementQualificationStatus.UNQUALIFIED
    assert "execution-scoped" in measurement.qualification.reasons[0]


def test_incomplete_performance_record_can_preserve_zero_samples(tmp_path: Path) -> None:
    receipt = _cuda_receipt(tmp_path)
    measurement = build_performance_measurement(
        measurement_id="fixture-interrupted-before-first-inference",
        receipt=receipt,
        model_id="fixture-model",
        input_sha256="3" * 64,
        input_width=16,
        input_height=16,
        output_width=64,
        output_height=64,
        load_seconds=0.5,
        protocol=PerformanceProtocolRecord(
            cuda_synchronization="before-and-after",
            warmup_count=1,
            measured_count=3,
        ),
        samples=[],
        complete=False,
    )

    assert measurement.status.value == "incomplete"
    assert measurement.samples == []
    assert measurement.summary is None
    assert measurement.qualification.status is MeasurementQualificationStatus.UNQUALIFIED

    payload = measurement.model_dump(mode="json")
    payload["summary"] = {
        "warm_p50_seconds": 999.0,
        "warm_p95_seconds": 999.0,
        "output_megapixels_per_second_at_p50_latency": 999.0,
    }
    with pytest.raises(
        ValidationError,
        match="incomplete performance measurement cannot contain a summary",
    ):
        type(measurement).model_validate(payload)


def test_typed_accelerator_memory_never_implies_total_vram() -> None:
    metric = AcceleratorMemoryMetricRecord(
        metric_id="torch.cuda.max_memory_allocated",
        source="torch.cuda.max_memory_allocated",
        scope="single-adapter-inference",
        definition="Peak allocator-owned tensor bytes since reset.",
        excludes=["total board VRAM"],
        value_bytes=32_000_000,
    )

    assert metric.unit == "bytes"
    assert metric.value_bytes == 32_000_000
    assert "total board VRAM" in metric.excludes


def test_receipt_serialization_contains_no_fixture_paths(tmp_path: Path) -> None:
    receipt = _cuda_receipt(tmp_path)
    serialized = json.dumps(receipt.model_dump(mode="json"), sort_keys=True)

    assert str(tmp_path) not in serialized
    assert "executable" not in serialized
    assert "model_cache" not in serialized


def test_receipt_timestamp_must_remain_timezone_aware(tmp_path: Path) -> None:
    receipt = _cuda_receipt(tmp_path)
    payload = receipt.model_dump(mode="json")
    payload["observed_at"] = (
        datetime.now(timezone.utc) + timedelta(days=1)  # noqa: UP017
    ).replace(
        tzinfo=None
    )

    with pytest.raises(ValidationError, match="timezone-aware"):
        type(receipt).model_validate(payload)


def test_measurement_modules_keep_python_310_grammar_and_worker_import_fallback() -> None:
    package = Path(collectors.__file__).parent
    for path in package.glob("*.py"):
        source = path.read_text(encoding="utf-8")
        ast.parse(source, filename=str(path), feature_version=(3, 10))
        assert "from datetime import UTC" not in source

    # Current-runtime imports complement the 3.10 grammar check; schema.py owns the
    # explicit sys.version_info fallback used by isolated worker environments.
    assert importlib.import_module("raster_upscale.measurement.schema").ReceiptScope.EXECUTION
    for worker in (
        "raster_upscale.workers.reference",
        "raster_upscale.workers.reference_persistent",
        "raster_upscale.workers.pisasr_persistent",
        "raster_upscale.workers.mflux_seedvr2_persistent",
    ):
        assert importlib.import_module(worker) is not None
    schema_source = (package / "schema.py").read_text(encoding="utf-8")
    assert "sys.version_info >= (3, 11)" in schema_source
