from __future__ import annotations

import csv
import hashlib
import importlib
import importlib.metadata
import io
import platform
import subprocess
import unicodedata
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from raster_upscale.measurement.schema import (
    AcceleratorIdentityRecord,
    AcceleratorMemoryMetricRecord,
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
    canonical_sha256,
    hardware_identity_material,
    hardware_receipt_missing,
)

NvidiaSmiQuery = Callable[[tuple[str, ...]], str]

_CORE_NVIDIA_FIELDS = (
    "index",
    "uuid",
    "pci.bus_id",
    "name",
    "driver_version",
    "memory.total",
)
_POWER_NVIDIA_FIELDS = (
    "index",
    "uuid",
    "persistence_mode",
    "pstate",
    "power.limit",
    "power.default_limit",
    "compute_mode",
)
_TREE_IGNORED_PARTS = frozenset({"__pycache__", ".mypy_cache", ".pytest_cache"})
_TREE_IGNORED_SUFFIXES = frozenset({".pyc", ".pyo"})
CUDA_ALLOCATED_MEMORY_DEFINITION = MemoryMetricDefinition(
    metric_id="torch.cuda.max_memory_allocated",
    source="torch.cuda.max_memory_allocated",
    scope="single-adapter-inference",
    definition=(
        "Peak tensor bytes allocated by the PyTorch CUDA allocator since statistics "
        "were reset immediately before inference."
    ),
    excludes=[
        "CUDA context",
        "driver allocations",
        "other processes",
        "free VRAM",
        "total board VRAM",
    ],
)


def cuda_allocated_memory_metric(value_bytes: int) -> AcceleratorMemoryMetricRecord:
    """Bind the shared CUDA allocator definition to one observed peak."""
    return AcceleratorMemoryMetricRecord(
        **CUDA_ALLOCATED_MEMORY_DEFINITION.model_dump(),
        value_bytes=value_bytes,
    )


def collect_source_identity(
    *,
    project_root: Path | None = None,
    package_root: Path | None = None,
    package_version: str | None = None,
) -> SourceIdentityRecord:
    """Fingerprint exact imported bytes and, when present, the scoped Git checkout."""

    package = (package_root or Path(__file__).resolve().parents[1]).resolve()
    root = project_root.resolve() if project_root is not None else _discover_project_root(package)
    version = package_version if package_version is not None else _package_version("raster-upscale")
    reasons: list[str] = []
    warnings: list[str] = []
    package_tree_sha256: str | None = None
    try:
        package_tree_sha256 = hash_source_tree(package)
    except (OSError, ValueError) as exc:
        reasons.append(_private_failure_reason("package tree fingerprint failed", exc))
    if not version:
        reasons.append("raster-upscale package version is unavailable")

    git_revision: str | None = None
    git_dirty: bool | None = None
    source_tree_sha256: str | None = None
    if root is not None and (root / ".git").exists():
        source_mode = SourceMode.GIT_CHECKOUT
        source = root / "src" / "raster_upscale"
        try:
            git_revision = _git_output(root, "rev-parse", "--verify", "HEAD").lower()
            if len(git_revision) not in {40, 64} or any(
                character not in "0123456789abcdef" for character in git_revision
            ):
                raise ValueError("Git did not return a full object id")
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            reasons.append(_private_failure_reason("Git revision unavailable", exc))
            git_revision = None
        try:
            status = _git_output(
                root,
                "status",
                "--porcelain=v1",
                "--untracked-files=all",
                "--",
                "src/raster_upscale",
            )
            git_dirty = bool(status)
            if git_dirty:
                warnings.append("source checkout is dirty under src/raster_upscale")
        except (OSError, subprocess.SubprocessError) as exc:
            reasons.append(_private_failure_reason("Git dirty status unavailable", exc))
        try:
            source_tree_sha256 = hash_source_tree(source)
        except (OSError, ValueError) as exc:
            reasons.append(_private_failure_reason("source tree fingerprint failed", exc))
    elif root is not None and _same_path_or_false(package, root / "src" / "raster_upscale"):
        source_mode = SourceMode.SOURCE_EXPORT
    else:
        source_mode = SourceMode.INSTALLED_PACKAGE

    unique_reasons = list(dict.fromkeys(reasons))
    payload: dict[str, Any] = {
        "schema_version": 1,
        "document_type": "source-identity",
        "project": "raster-upscale",
        "status": (
            VerificationStatus.UNVERIFIED.value
            if unique_reasons
            else VerificationStatus.VERIFIED.value
        ),
        "source_mode": source_mode.value,
        "package_version": version,
        "package_tree_sha256": package_tree_sha256,
        "git_revision": git_revision,
        "git_dirty": git_dirty,
        "source_tree_sha256": source_tree_sha256,
        "reasons": unique_reasons,
        "warnings": list(dict.fromkeys(warnings)),
    }
    payload["source_identity_sha256"] = canonical_sha256(payload)
    return SourceIdentityRecord.model_validate(payload)


def collect_hardware_receipt(
    *,
    scope: ReceiptScope | str,
    backend_family: BackendFamily | str,
    runtime_id: str,
    framework: str,
    provider: str,
    requested_device: str,
    resolved_device: str | None,
    requested_dtype: str,
    resolved_dtype: str | None,
    source_identity: SourceIdentityRecord | None = None,
    package_versions: dict[str, str | None] | None = None,
    torch_module: Any | None = None,
    device_index: int = 0,
    nvidia_smi: NvidiaSmiQuery | None = None,
    host: HostIdentityRecord | None = None,
    observed_at: datetime | None = None,
) -> HardwareReceiptRecord:
    """Collect a backend-conditional receipt without serializing local filesystem paths."""

    receipt_scope = ReceiptScope(scope)
    family = BackendFamily(backend_family)
    source = source_identity or collect_source_identity()
    versions = dict(package_versions) if package_versions is not None else _runtime_packages()
    host_record = host or HostIdentityRecord(
        os=platform.system() or "unknown",
        os_release=platform.release() or "unknown",
        machine=platform.machine() or "unknown",
        processor=platform.processor() or None,
    )
    reasons: list[str] = []
    for field_name, value in (
        ("host OS", host_record.os),
        ("host OS release", host_record.os_release),
        ("host machine", host_record.machine),
    ):
        if value == "unknown":
            reasons.append(f"{field_name} is unavailable")
    warnings: list[str] = []
    accelerator: AcceleratorIdentityRecord | None = None
    power = PowerObservationRecord(
        status=PowerObservationStatus.UNAVAILABLE,
        reason="power mode was not observable for this backend",
    )
    torch_cuda_build: str | None = None
    torch_cuda_compiled_api: int | None = None

    if family is BackendFamily.CUDA:
        torch_runtime = torch_module
        if torch_runtime is None:
            try:
                torch_runtime = importlib.import_module("torch")
            except Exception as exc:
                reasons.append(_private_failure_reason("PyTorch CUDA probe unavailable", exc))
        if torch_runtime is not None:
            try:
                torch_cuda_build = str(torch_runtime.version.cuda or "") or None
            except AttributeError:
                torch_cuda_build = None
            try:
                compiled = torch_runtime._C._cuda_getCompiledVersion()
                torch_cuda_compiled_api = int(compiled) if compiled is not None else None
            except (AttributeError, TypeError, ValueError):
                torch_cuda_compiled_api = None
            try:
                properties = torch_runtime.cuda.get_device_properties(device_index)
                accelerator = _accelerator_from_torch(properties, device_index=device_index)
            except Exception as exc:
                reasons.append(_private_failure_reason("Torch CUDA device probe failed", exc))

        query = nvidia_smi or _query_nvidia_smi
        core_record: dict[str, str | None] | None = None
        try:
            core_records = _parse_nvidia_csv(query(_CORE_NVIDIA_FIELDS), _CORE_NVIDIA_FIELDS)
            core_record = _match_nvidia_record(core_records, accelerator)
            if core_record is None:
                reasons.append(
                    "nvidia-smi did not safely correlate the selected Torch CUDA device"
                )
            elif accelerator is not None:
                accelerator = accelerator.model_copy(
                    update={
                        "uuid": accelerator.uuid or _normalise_uuid(core_record.get("uuid")),
                        "pci_bus_id": (
                            accelerator.pci_bus_id
                            or _normalise_pci_bus_id(core_record.get("pci.bus_id"))
                        ),
                        "driver_version": core_record.get("driver_version"),
                        "nvidia_smi_index": _optional_int(core_record.get("index")),
                    }
                )
        except Exception as exc:
            reasons.append(_private_failure_reason("nvidia-smi core probe unavailable", exc))

        if core_record is not None:
            try:
                power_records = _parse_nvidia_csv(
                    query(_POWER_NVIDIA_FIELDS),
                    _POWER_NVIDIA_FIELDS,
                )
                power_record = _match_by_uuid(power_records, core_record.get("uuid"))
                if power_record is None:
                    raise ValueError("power probe did not contain the selected GPU UUID")
                power = _power_from_nvidia(power_record)
                if power.status is not PowerObservationStatus.OBSERVED:
                    warnings.append("NVIDIA power mode was only partially observable")
            except Exception as exc:
                power = PowerObservationRecord(
                    status=PowerObservationStatus.UNAVAILABLE,
                    source="nvidia-smi",
                    reason=_private_failure_reason("power mode unavailable", exc),
                )
                warnings.append("NVIDIA power mode was not observable")
        else:
            warnings.append("NVIDIA power mode was not observable")
    else:
        warnings.append("power mode was not observable")

    runtime = RuntimeIdentityRecord(
        runtime_id=runtime_id,
        framework=framework,
        provider=provider,
        requested_device=requested_device,
        resolved_device=resolved_device,
        requested_dtype=requested_dtype,
        resolved_dtype=resolved_dtype,
        packages=versions,
        torch_cuda_build=torch_cuda_build,
        torch_cuda_compiled_api=torch_cuda_compiled_api,
    )
    memory_definitions = (
        [CUDA_ALLOCATED_MEMORY_DEFINITION]
        if family is BackendFamily.CUDA
        else []
    )
    draft = HardwareReceiptRecord.model_construct(
        schema_version=1,
        document_type="hardware-receipt",
        # datetime.UTC does not exist in Python 3.10 worker environments.
        observed_at=observed_at or datetime.now(timezone.utc),  # noqa: UP017
        status=VerificationStatus.UNVERIFIED,
        scope=receipt_scope,
        backend_family=family,
        host=host_record,
        source_identity=source,
        runtime=runtime,
        accelerator=accelerator,
        power=power,
        memory_definitions=memory_definitions,
        hardware_identity_sha256="0" * 64,
        receipt_sha256="0" * 64,
        reasons=["draft"],
        warnings=list(dict.fromkeys(warnings)),
    )
    missing = hardware_receipt_missing(draft)
    if source.status is VerificationStatus.UNVERIFIED:
        reasons.extend(f"source identity: {reason}" for reason in source.reasons)
    reasons.extend(f"missing {item}" for item in missing)
    unique_reasons = list(dict.fromkeys(reasons))
    draft = draft.model_copy(
        update={
            "status": (
                VerificationStatus.UNVERIFIED
                if unique_reasons
                else VerificationStatus.VERIFIED
            ),
            "reasons": unique_reasons,
        }
    )
    hardware_sha256 = canonical_sha256(hardware_identity_material(draft))
    payload = _hardware_receipt_hash_material(draft)
    payload["hardware_identity_sha256"] = hardware_sha256
    payload["receipt_sha256"] = canonical_sha256(payload)
    return HardwareReceiptRecord.model_validate(payload)


def hash_source_tree(
    root: Path,
    *,
    exclude_relative_paths: tuple[str, ...] = (),
) -> str:
    """Hash relative names, sizes, and exact file bytes without newline normalization."""

    resolved = root.resolve(strict=True)
    if not resolved.is_dir():
        raise ValueError(f"source tree is not a directory: {resolved.name}")
    excluded = {
        unicodedata.normalize("NFC", value.replace("\\", "/"))
        for value in exclude_relative_paths
    }
    files: list[Path] = []
    portable_paths: dict[str, str] = {}
    for path in resolved.rglob("*"):
        relative = path.relative_to(resolved)
        if any(part in _TREE_IGNORED_PARTS for part in relative.parts):
            continue
        if unicodedata.normalize("NFC", relative.as_posix()) in excluded:
            continue
        if path.is_symlink():
            raise ValueError(f"source tree contains a symbolic link: {relative.as_posix()}")
        if path.is_file() and path.suffix not in _TREE_IGNORED_SUFFIXES:
            portable_key = unicodedata.normalize("NFC", relative.as_posix()).casefold()
            previous = portable_paths.get(portable_key)
            if previous is not None:
                raise ValueError(
                    "source tree contains a portable path collision: "
                    f"{previous!r} and {relative.as_posix()!r}"
                )
            portable_paths[portable_key] = relative.as_posix()
            files.append(path)
    digest = hashlib.sha256()
    for path in sorted(files, key=lambda item: item.relative_to(resolved).as_posix()):
        relative_bytes = unicodedata.normalize(
            "NFC", path.relative_to(resolved).as_posix()
        ).encode("utf-8")
        size = path.stat().st_size
        file_sha256 = _sha256_file(path).encode("ascii")
        digest.update(len(relative_bytes).to_bytes(8, "big"))
        digest.update(relative_bytes)
        digest.update(size.to_bytes(8, "big"))
        digest.update(file_sha256)
    return digest.hexdigest()


def _accelerator_from_torch(properties: Any, *, device_index: int) -> AcceleratorIdentityRecord:
    uuid = _normalise_uuid(getattr(properties, "uuid", None))
    pci_bus_id = _torch_pci_bus_id(properties)
    major = getattr(properties, "major", None)
    minor = getattr(properties, "minor", None)
    capability = f"{int(major)}.{int(minor)}" if major is not None and minor is not None else None
    return AcceleratorIdentityRecord(
        torch_ordinal=device_index,
        name=str(properties.name),
        uuid=uuid,
        pci_bus_id=pci_bus_id,
        compute_capability=capability,
        multiprocessor_count=_optional_int(getattr(properties, "multi_processor_count", None)),
        total_memory_bytes=_optional_int(getattr(properties, "total_memory", None)),
    )


def _torch_pci_bus_id(properties: Any) -> str | None:
    domain = _optional_int(getattr(properties, "pci_domain_id", None))
    bus = _optional_int(getattr(properties, "pci_bus_id", None))
    device = _optional_int(getattr(properties, "pci_device_id", None))
    if domain is None or bus is None or device is None:
        return None
    return _normalise_pci_bus_id(f"{domain:08x}:{bus:02x}:{device:02x}.0")


def _query_nvidia_smi(fields: tuple[str, ...]) -> str:
    completed = subprocess.run(
        [
            "nvidia-smi",
            "--query-gpu=" + ",".join(fields),
            "--format=csv,noheader,nounits",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=5,
    )
    return completed.stdout


def _parse_nvidia_csv(
    payload: str,
    fields: tuple[str, ...],
) -> list[dict[str, str | None]]:
    rows: list[dict[str, str | None]] = []
    for values in csv.reader(io.StringIO(payload)):
        if not values or all(not value.strip() for value in values):
            continue
        if len(values) != len(fields):
            raise ValueError("nvidia-smi returned an unexpected number of CSV fields")
        rows.append(
            {
                field: _optional_text(value)
                for field, value in zip(fields, values, strict=True)
            }
        )
    if not rows:
        raise ValueError("nvidia-smi returned no GPU records")
    return rows


def _match_nvidia_record(
    records: list[dict[str, str | None]],
    accelerator: AcceleratorIdentityRecord | None,
) -> dict[str, str | None] | None:
    if accelerator is None:
        return None
    if accelerator.uuid is not None:
        matched = _match_by_uuid(records, accelerator.uuid)
        if matched is None:
            return None
        torch_pci = _normalise_pci_bus_id(accelerator.pci_bus_id)
        nvidia_pci = _normalise_pci_bus_id(matched.get("pci.bus_id"))
        if torch_pci is not None and nvidia_pci is not None and torch_pci != nvidia_pci:
            return None
        return matched
    expected_pci = _normalise_pci_bus_id(accelerator.pci_bus_id)
    if expected_pci is None:
        return None
    matches = [
        record
        for record in records
        if _normalise_pci_bus_id(record.get("pci.bus_id")) == expected_pci
    ]
    return matches[0] if len(matches) == 1 and matches[0].get("uuid") else None


def _match_by_uuid(
    records: list[dict[str, str | None]],
    expected: str | None,
) -> dict[str, str | None] | None:
    normalised = _normalise_uuid(expected)
    matches = [record for record in records if _normalise_uuid(record.get("uuid")) == normalised]
    return matches[0] if normalised is not None and len(matches) == 1 else None


def _power_from_nvidia(record: dict[str, str | None]) -> PowerObservationRecord:
    persistence = record.get("persistence_mode")
    performance = record.get("pstate")
    compute = record.get("compute_mode")
    limit = _optional_float(record.get("power.limit"))
    default_limit = _optional_float(record.get("power.default_limit"))
    available = [persistence, performance, compute, limit, default_limit]
    if not any(value is not None for value in available):
        return PowerObservationRecord(
            status=PowerObservationStatus.UNAVAILABLE,
            source="nvidia-smi",
            reason="nvidia-smi exposes no power-policy fields for the selected GPU",
        )
    unavailable_count = sum(value is None for value in available)
    return PowerObservationRecord(
        status=(
            PowerObservationStatus.PARTIAL
            if unavailable_count
            else PowerObservationStatus.OBSERVED
        ),
        source="nvidia-smi",
        persistence_mode=persistence,
        performance_state=performance,
        compute_mode=compute,
        power_limit_watts=limit,
        default_power_limit_watts=default_limit,
    )


def _runtime_packages() -> dict[str, str | None]:
    return {
        name: _package_version(name)
        for name in ("raster-upscale", "torch", "spandrel", "mlx", "mflux", "Pillow")
    }


def _package_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _discover_project_root(package_root: Path) -> Path | None:
    for parent in (package_root, *package_root.parents):
        if (parent / ".git").exists() and (parent / "src" / "raster_upscale").is_dir():
            return parent
    for parent in (package_root, *package_root.parents):
        if (parent / "src" / "raster_upscale").is_dir() and (parent / "pyproject.toml").is_file():
            return parent
    return None


def _git_output(root: Path, *arguments: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(root), *arguments],
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    return completed.stdout.strip()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _normalise_uuid(value: Any) -> str | None:
    if value is None:
        return None
    normalised = str(value).strip().lower()
    if normalised.startswith("gpu-"):
        normalised = normalised[4:]
    return normalised or None


def _normalise_pci_bus_id(value: Any) -> str | None:
    text = _optional_text(value)
    if text is None:
        return None
    parts = text.lower().split(":")
    if len(parts) != 3:
        return text.lower()
    domain = parts[0].lstrip("0") or "0"
    bus = parts[1].lstrip("0") or "0"
    return f"{domain}:{bus}:{parts[2]}"


def _private_failure_reason(operation: str, error: BaseException) -> str:
    """Describe a failed private probe without serializing its message or local paths."""

    return f"{operation} ({type(error).__name__})"


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"n/a", "[n/a]", "not supported"}:
        return None
    return text


def _optional_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    return int(value)


def _optional_float(value: Any) -> float | None:
    text = _optional_text(value)
    return float(text) if text is not None else None


def _same_path_or_false(left: Path, right: Path) -> bool:
    try:
        return left.samefile(right)
    except OSError:
        return False
