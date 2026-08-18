from __future__ import annotations

import hashlib
import json
import math
import sys
from datetime import datetime
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

if sys.version_info >= (3, 11):  # noqa: UP036 - isolated workers may use Python 3.10
    from enum import StrEnum
else:  # Python 3.10 worker environments
    from enum import Enum

    class StrEnum(str, Enum):  # noqa: UP042 - worker envs may still use Python 3.10
        pass


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class VerificationStatus(StrEnum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"


class BackendFamily(StrEnum):
    CPU = "cpu"
    CUDA = "cuda"
    MLX = "mlx"
    MPS = "mps"
    OTHER = "other"


class ReceiptScope(StrEnum):
    INVENTORY = "inventory"
    EXECUTION = "execution"


class SourceMode(StrEnum):
    GIT_CHECKOUT = "git-checkout"
    INSTALLED_PACKAGE = "installed-package"
    SOURCE_EXPORT = "source-export"


class PowerObservationStatus(StrEnum):
    OBSERVED = "observed"
    PARTIAL = "partial"
    UNAVAILABLE = "unavailable"


class MeasurementQualificationStatus(StrEnum):
    NOT_MEASURED = "not-measured"
    UNQUALIFIED = "unqualified"
    QUALIFIED = "qualified"


class PerformanceMeasurementStatus(StrEnum):
    INCOMPLETE = "incomplete"
    COMPLETE = "complete"


RUNTIME_CACHE_V2_REQUIRED_KEY_FIELDS = frozenset(
    {"runtime", "provider", "device", "driver", "dtype", "shapes"}
)


class SourceIdentityRecord(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["source-identity"] = "source-identity"
    project: Literal["raster-upscale"] = "raster-upscale"
    status: VerificationStatus
    source_mode: SourceMode
    package_version: str | None = None
    package_tree_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    git_revision: str | None = Field(
        default=None,
        pattern=r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$",
    )
    git_dirty: bool | None = None
    source_tree_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    source_identity_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_identity(self) -> SourceIdentityRecord:
        missing = _source_identity_missing(self)
        if self.status is VerificationStatus.VERIFIED:
            if self.reasons:
                raise ValueError("verified source identity cannot contain failure reasons")
            if missing:
                raise ValueError("verified source identity is incomplete: " + ", ".join(missing))
        elif not self.reasons:
            raise ValueError("unverified source identity requires at least one reason")
        expected = canonical_sha256(_source_identity_hash_material(self))
        if self.source_identity_sha256 != expected:
            raise ValueError("source_identity_sha256 does not match the canonical record")
        return self

    @model_serializer(mode="wrap")
    def revalidate_serialization(self, handler: SerializerFunctionWrapHandler) -> Any:
        return _revalidate_serialization(self, handler, _source_identity_payload(self))


class HostIdentityRecord(StrictModel):
    os: str = Field(min_length=1)
    os_release: str = Field(min_length=1)
    machine: str = Field(min_length=1)
    processor: str | None = None


class RuntimeIdentityRecord(StrictModel):
    runtime_id: str = Field(min_length=1)
    framework: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    requested_device: str = Field(min_length=1)
    resolved_device: str | None = None
    requested_dtype: str = Field(min_length=1)
    resolved_dtype: str | None = None
    packages: dict[str, str | None] = Field(default_factory=dict)
    torch_cuda_build: str | None = None
    torch_cuda_compiled_api: int | None = Field(default=None, ge=0)


class AcceleratorIdentityRecord(StrictModel):
    torch_ordinal: int = Field(ge=0)
    name: str = Field(min_length=1)
    uuid: str | None = None
    pci_bus_id: str | None = None
    compute_capability: str | None = None
    multiprocessor_count: int | None = Field(default=None, ge=1)
    total_memory_bytes: int | None = Field(default=None, ge=1)
    driver_version: str | None = None
    nvidia_smi_index: int | None = Field(default=None, ge=0)


class PowerObservationRecord(StrictModel):
    status: PowerObservationStatus
    source: str | None = None
    persistence_mode: str | None = None
    performance_state: str | None = None
    compute_mode: str | None = None
    power_limit_watts: float | None = Field(default=None, ge=0)
    default_power_limit_watts: float | None = Field(default=None, ge=0)
    reason: str | None = None

    @model_validator(mode="after")
    def validate_observation(self) -> PowerObservationRecord:
        values = (
            self.persistence_mode,
            self.performance_state,
            self.compute_mode,
            self.power_limit_watts,
            self.default_power_limit_watts,
        )
        if self.status is PowerObservationStatus.UNAVAILABLE:
            if not self.reason:
                raise ValueError("unavailable power observation requires a reason")
            if any(value is not None for value in values):
                raise ValueError("unavailable power observation cannot contain measurements")
        elif not any(value is not None for value in values):
            raise ValueError("observed power information requires at least one measurement")
        return self


class MemoryMetricDefinition(StrictModel):
    metric_id: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]*$")
    source: str = Field(min_length=1)
    unit: Literal["bytes"] = "bytes"
    scope: str = Field(min_length=1)
    definition: str = Field(min_length=1)
    excludes: list[str] = Field(default_factory=list)


class AcceleratorMemoryMetricRecord(StrictModel):
    metric_id: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]*$")
    source: str = Field(min_length=1)
    unit: Literal["bytes"] = "bytes"
    scope: str = Field(min_length=1)
    definition: str = Field(min_length=1)
    excludes: list[str] = Field(default_factory=list)
    value_bytes: int = Field(ge=0)


class HardwareReceiptRecord(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["hardware-receipt"] = "hardware-receipt"
    observed_at: datetime
    status: VerificationStatus
    scope: ReceiptScope
    backend_family: BackendFamily
    host: HostIdentityRecord
    source_identity: SourceIdentityRecord
    runtime: RuntimeIdentityRecord
    accelerator: AcceleratorIdentityRecord | None = None
    power: PowerObservationRecord
    memory_definitions: list[MemoryMetricDefinition] = Field(default_factory=list)
    hardware_identity_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    receipt_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_receipt(self) -> HardwareReceiptRecord:
        if self.observed_at.utcoffset() is None:
            raise ValueError("hardware receipt observed_at must be timezone-aware")
        missing = hardware_receipt_missing(self)
        if self.status is VerificationStatus.VERIFIED:
            if self.reasons:
                raise ValueError("verified hardware receipt cannot contain failure reasons")
            if missing:
                raise ValueError("verified hardware receipt is incomplete: " + ", ".join(missing))
        elif not self.reasons:
            raise ValueError("unverified hardware receipt requires at least one reason")
        expected_hardware = canonical_sha256(hardware_identity_material(self))
        if self.hardware_identity_sha256 != expected_hardware:
            raise ValueError(
                "hardware_identity_sha256 does not match the backend-specific identity"
            )
        expected_receipt = canonical_sha256(_hardware_receipt_hash_material(self))
        if self.receipt_sha256 != expected_receipt:
            raise ValueError("receipt_sha256 does not match the canonical record")
        return self

    @model_serializer(mode="wrap")
    def revalidate_serialization(self, handler: SerializerFunctionWrapHandler) -> Any:
        return _revalidate_serialization(self, handler, _hardware_receipt_payload(self))


class MeasurementQualificationRecord(StrictModel):
    profile_id: str | None = None
    status: MeasurementQualificationStatus = MeasurementQualificationStatus.NOT_MEASURED
    reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_qualification(self) -> MeasurementQualificationRecord:
        if self.status is MeasurementQualificationStatus.QUALIFIED:
            if not self.profile_id:
                raise ValueError("qualified measurement requires a profile id")
            if self.reasons:
                raise ValueError("qualified measurement cannot contain failure reasons")
        elif self.status is MeasurementQualificationStatus.UNQUALIFIED:
            if not self.profile_id:
                raise ValueError("unqualified measurement requires a profile id")
            if not self.reasons:
                raise ValueError("unqualified measurement requires at least one reason")
        elif self.reasons:
            raise ValueError("not-measured qualification cannot contain failure reasons")
        return self


class PerformanceProtocolRecord(StrictModel):
    clock: Literal["time.perf_counter"] = "time.perf_counter"
    timing_scope: Literal["adapter-infer"] = "adapter-infer"
    percentile_method: Literal["linear-interpolation"] = "linear-interpolation"
    cuda_synchronization: Literal["before-and-after", "not-applicable", "missing"]
    first_inference_count: Literal[1] = 1
    warmup_count: int = Field(ge=0)
    measured_count: int = Field(ge=3)


class PerformanceSampleRecord(StrictModel):
    phase: Literal["first", "warmup", "measured"]
    index: int = Field(ge=0)
    infer_seconds: float = Field(gt=0, allow_inf_nan=False)
    output_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    allocated_memory_bytes: int | None = Field(default=None, ge=0)


class PerformanceSummaryRecord(StrictModel):
    warm_p50_seconds: float = Field(ge=0, allow_inf_nan=False)
    warm_p95_seconds: float = Field(ge=0, allow_inf_nan=False)
    output_megapixels_per_second_at_p50_latency: float = Field(
        ge=0,
        allow_inf_nan=False,
    )


class RuntimeCacheIdentityRecord(StrictModel):
    """Portable cache identity embedded in a performance measurement.

    This mirrors the persisted runtime-cache contract without importing the run
    package, which already depends on measurement records.
    """

    key_version: Literal[1, 2] = 2
    status: Literal["disabled", "verified", "unverified"]
    key_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    scope: str
    mode: str
    isolation: str
    key_fields: list[str] = Field(default_factory=list)
    material: dict[str, Any] = Field(default_factory=dict)
    reasons: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_identity(self) -> RuntimeCacheIdentityRecord:
        if self.key_sha256 is not None:
            expected = runtime_cache_key_sha256(
                key_version=self.key_version,
                key_fields=self.key_fields,
                material=self.material,
            )
            if self.key_sha256 != expected:
                raise ValueError(
                    "runtime cache key SHA-256 does not match its canonical material"
                )
        if self.status == "verified":
            if self.key_sha256 is None:
                raise ValueError("verified runtime cache requires a key")
            if self.reasons:
                raise ValueError("verified runtime cache cannot contain failure reasons")
            if self.key_version == 2:
                contract_errors = runtime_cache_v2_contract_errors(
                    key_fields=self.key_fields,
                    material=self.material,
                    scope=self.scope,
                    mode=self.mode,
                    isolation=self.isolation,
                )
                if contract_errors:
                    raise ValueError("; ".join(contract_errors))
        elif self.status == "unverified" and not self.reasons:
            raise ValueError("unverified runtime cache requires at least one reason")
        elif self.status == "disabled":
            if self.key_sha256 is not None or self.material or self.reasons:
                raise ValueError("disabled runtime cache cannot contain key material")
        return self

    @model_serializer(mode="wrap")
    def revalidate_serialization(self, handler: SerializerFunctionWrapHandler) -> Any:
        return _revalidate_serialization(
            self,
            handler,
            _runtime_cache_identity_payload(self),
        )


class PerformanceMeasurementRecord(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["performance-measurement"] = "performance-measurement"
    measurement_id: str = Field(min_length=1)
    created_at: datetime
    status: PerformanceMeasurementStatus
    qualification: MeasurementQualificationRecord
    backend_family: BackendFamily
    hardware_receipt_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    hardware_identity_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_identity_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    runtime_cache: RuntimeCacheIdentityRecord | None = None
    model_id: str = Field(min_length=1)
    input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    input_width: int = Field(ge=1)
    input_height: int = Field(ge=1)
    output_width: int = Field(ge=1)
    output_height: int = Field(ge=1)
    provider: str = Field(min_length=1)
    resolved_dtype: str = Field(min_length=1)
    tile_size: int | None = Field(default=None, ge=0)
    tile_overlap: int | None = Field(default=None, ge=0)
    load_seconds: float = Field(ge=0, allow_inf_nan=False)
    protocol: PerformanceProtocolRecord
    samples: list[PerformanceSampleRecord] = Field(default_factory=list)
    summary: PerformanceSummaryRecord | None = None
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_measurement(self) -> PerformanceMeasurementRecord:
        if self.created_at.utcoffset() is None:
            raise ValueError("performance measurement created_at must be timezone-aware")
        phase_counts = {
            phase: sum(sample.phase == phase for sample in self.samples)
            for phase in ("first", "warmup", "measured")
        }
        expected = {
            "first": self.protocol.first_inference_count,
            "warmup": self.protocol.warmup_count,
            "measured": self.protocol.measured_count,
        }
        if self.status is PerformanceMeasurementStatus.COMPLETE and phase_counts != expected:
            raise ValueError(
                f"performance sample counts {phase_counts} do not match protocol {expected}"
            )
        if self.status is PerformanceMeasurementStatus.INCOMPLETE and any(
            phase_counts[phase] > expected[phase] for phase in expected
        ):
            raise ValueError("incomplete measurement has more samples than its protocol")
        for phase in expected:
            indexes = [sample.index for sample in self.samples if sample.phase == phase]
            if indexes != list(range(phase_counts[phase])):
                raise ValueError(f"{phase} sample indexes must be contiguous from zero")
        if self.status is PerformanceMeasurementStatus.COMPLETE:
            if self.summary is None:
                raise ValueError("complete performance measurement requires a summary")
            if self.qualification.status is MeasurementQualificationStatus.NOT_MEASURED:
                raise ValueError("complete performance measurement must be qualified or unqualified")
            expected_summary = _performance_summary_for(
                self.samples,
                output_width=self.output_width,
                output_height=self.output_height,
            )
            if self.summary != expected_summary:
                raise ValueError(
                    "performance summary does not match raw samples and dimensions"
                )
        else:
            if self.qualification.status is MeasurementQualificationStatus.QUALIFIED:
                raise ValueError("incomplete performance measurement cannot be qualified")
            if self.summary is not None:
                raise ValueError("incomplete performance measurement cannot contain a summary")
        if self.qualification.status is MeasurementQualificationStatus.QUALIFIED:
            if self.backend_family is BackendFamily.CUDA:
                if self.protocol.cuda_synchronization != "before-and-after":
                    raise ValueError(
                        "qualified CUDA measurement requires synchronization before and "
                        "after inference"
                    )
                cache = self.runtime_cache
                if cache is None or cache.status != "verified":
                    raise ValueError(
                        "qualified CUDA measurement requires a verified runtime cache"
                    )
                if cache.key_version != 2:
                    raise ValueError(
                        "qualified CUDA measurement requires runtime cache key version 2"
                    )
                if (
                    cache.material.get("hardware_identity_sha256")
                    != self.hardware_identity_sha256
                ):
                    raise ValueError(
                        "CUDA runtime cache hardware identity does not match the receipt"
                    )
                if cache.material.get("provider") != self.provider:
                    raise ValueError(
                        "CUDA runtime cache provider does not match the measurement"
                    )
                if cache.material.get("dtype") != self.resolved_dtype:
                    raise ValueError(
                        "CUDA runtime cache dtype does not match the measurement"
                    )
                driver = cache.material.get("driver")
                if not isinstance(driver, dict) or (
                    driver.get("family") != "cuda"
                    or driver.get("status") != "verified"
                    or driver.get("hardware_identity_sha256")
                    != self.hardware_identity_sha256
                ):
                    raise ValueError(
                        "CUDA runtime cache driver fingerprint does not match the receipt"
                    )
                device = cache.material.get("device")
                if not isinstance(device, dict):
                    raise ValueError(
                        "CUDA runtime cache device fingerprint is not a verified CUDA device"
                    )
                resolved_device = device.get("resolved")
                if (
                    not isinstance(resolved_device, str)
                    or resolved_device.split(":", maxsplit=1)[0].lower() != "cuda"
                    or device.get("fingerprint") != driver
                ):
                    raise ValueError(
                        "CUDA runtime cache device fingerprint is not a verified CUDA device"
                    )
            elif self.protocol.cuda_synchronization != "not-applicable":
                raise ValueError(
                    "qualified non-CUDA measurement must mark CUDA synchronization "
                    "not applicable"
                )
        return self

    @model_serializer(mode="wrap")
    def revalidate_serialization(self, handler: SerializerFunctionWrapHandler) -> Any:
        return _revalidate_serialization(
            self,
            handler,
            _performance_measurement_payload(self),
        )


def _revalidate_serialization(
    model: StrictModel,
    handler: SerializerFunctionWrapHandler,
    validation_payload: dict[str, Any],
) -> Any:
    """Validate full model state before applying caller include/exclude options."""

    type(model).model_validate(validation_payload)
    return handler(model)


def _source_identity_payload(identity: SourceIdentityRecord) -> dict[str, Any]:
    return {
        "schema_version": identity.schema_version,
        "document_type": identity.document_type,
        "project": identity.project,
        "status": identity.status.value,
        "source_mode": identity.source_mode.value,
        "package_version": identity.package_version,
        "package_tree_sha256": identity.package_tree_sha256,
        "git_revision": identity.git_revision,
        "git_dirty": identity.git_dirty,
        "source_tree_sha256": identity.source_tree_sha256,
        "source_identity_sha256": identity.source_identity_sha256,
        "reasons": identity.reasons,
        "warnings": identity.warnings,
    }


def _source_identity_hash_material(identity: SourceIdentityRecord) -> dict[str, Any]:
    payload = _source_identity_payload(identity)
    payload.pop("source_identity_sha256")
    return payload


def _hardware_receipt_payload(receipt: HardwareReceiptRecord) -> dict[str, Any]:
    return {
        "schema_version": receipt.schema_version,
        "document_type": receipt.document_type,
        "observed_at": _datetime_json(receipt.observed_at),
        "status": receipt.status.value,
        "scope": receipt.scope.value,
        "backend_family": receipt.backend_family.value,
        "host": receipt.host.model_dump(mode="json"),
        "source_identity": _source_identity_payload(receipt.source_identity),
        "runtime": receipt.runtime.model_dump(mode="json"),
        "accelerator": (
            receipt.accelerator.model_dump(mode="json") if receipt.accelerator else None
        ),
        "power": receipt.power.model_dump(mode="json"),
        "memory_definitions": [
            definition.model_dump(mode="json") for definition in receipt.memory_definitions
        ],
        "hardware_identity_sha256": receipt.hardware_identity_sha256,
        "receipt_sha256": receipt.receipt_sha256,
        "reasons": receipt.reasons,
        "warnings": receipt.warnings,
    }


def _hardware_receipt_hash_material(receipt: HardwareReceiptRecord) -> dict[str, Any]:
    payload = _hardware_receipt_payload(receipt)
    payload.pop("receipt_sha256")
    return payload


def _runtime_cache_identity_payload(
    identity: RuntimeCacheIdentityRecord,
) -> dict[str, Any]:
    return {
        "key_version": identity.key_version,
        "status": identity.status,
        "key_sha256": identity.key_sha256,
        "scope": identity.scope,
        "mode": identity.mode,
        "isolation": identity.isolation,
        "key_fields": identity.key_fields,
        "material": identity.material,
        "reasons": identity.reasons,
    }


def _performance_measurement_payload(
    measurement: PerformanceMeasurementRecord,
) -> dict[str, Any]:
    return {
        "schema_version": measurement.schema_version,
        "document_type": measurement.document_type,
        "measurement_id": measurement.measurement_id,
        "created_at": _datetime_json(measurement.created_at),
        "status": measurement.status.value,
        "qualification": measurement.qualification.model_dump(mode="json"),
        "backend_family": measurement.backend_family.value,
        "hardware_receipt_sha256": measurement.hardware_receipt_sha256,
        "hardware_identity_sha256": measurement.hardware_identity_sha256,
        "source_identity_sha256": measurement.source_identity_sha256,
        "runtime_cache": (
            _runtime_cache_identity_payload(measurement.runtime_cache)
            if measurement.runtime_cache is not None
            else None
        ),
        "model_id": measurement.model_id,
        "input_sha256": measurement.input_sha256,
        "input_width": measurement.input_width,
        "input_height": measurement.input_height,
        "output_width": measurement.output_width,
        "output_height": measurement.output_height,
        "provider": measurement.provider,
        "resolved_dtype": measurement.resolved_dtype,
        "tile_size": measurement.tile_size,
        "tile_overlap": measurement.tile_overlap,
        "load_seconds": measurement.load_seconds,
        "protocol": measurement.protocol.model_dump(mode="json"),
        "samples": [sample.model_dump(mode="json") for sample in measurement.samples],
        "summary": (
            measurement.summary.model_dump(mode="json")
            if measurement.summary is not None
            else None
        ),
        "warnings": measurement.warnings,
    }


def _datetime_json(value: datetime) -> str:
    serialized = value.isoformat()
    if serialized.endswith("+00:00"):
        return serialized[:-6] + "Z"
    return serialized


def runtime_cache_v2_contract_errors(
    *,
    key_fields: list[str],
    material: dict[str, Any],
    scope: str,
    mode: str,
    isolation: str,
) -> list[str]:
    """Validate the semantic envelope required by every verified cache-v2 identity."""

    errors: list[str] = []
    if len(key_fields) != len(set(key_fields)):
        errors.append("runtime cache v2 key fields must be unique")
    missing_fields = sorted(RUNTIME_CACHE_V2_REQUIRED_KEY_FIELDS.difference(key_fields))
    if missing_fields:
        errors.append(
            "runtime cache v2 omits required key fields: " + ", ".join(missing_fields)
        )
    missing_material = sorted(
        field
        for field in RUNTIME_CACHE_V2_REQUIRED_KEY_FIELDS
        if field not in material or material[field] is None
    )
    if missing_material:
        errors.append(
            "runtime cache v2 omits required material: " + ", ".join(missing_material)
        )
    runtime = material.get("runtime")
    if not isinstance(runtime, dict) or not all(
        isinstance(runtime.get(field), str) and bool(runtime[field])
        for field in ("id", "framework", "execution")
    ):
        errors.append("runtime cache v2 runtime material is incomplete")
    elif (
        not isinstance(runtime.get("environment_sha256"), str)
        or len(runtime["environment_sha256"]) != 64
        or any(character not in "0123456789abcdef" for character in runtime["environment_sha256"])
        or not isinstance(runtime.get("conversion"), dict)
        or not runtime["conversion"]
    ):
        errors.append("runtime cache v2 runtime environment or conversion is incomplete")
    if not isinstance(material.get("provider"), str) or not material["provider"]:
        errors.append("runtime cache v2 provider material is incomplete")
    if not isinstance(material.get("dtype"), str) or not material["dtype"]:
        errors.append("runtime cache v2 dtype material is incomplete")
    driver = material.get("driver")
    if not isinstance(driver, dict) or driver.get("status") != "verified":
        errors.append("runtime cache v2 driver material is not verified")
    device = material.get("device")
    if not isinstance(device, dict) or not all(
        isinstance(device.get(field), str) and bool(device[field])
        for field in ("requested", "resolved")
    ):
        errors.append("runtime cache v2 device material is incomplete")
    elif device.get("fingerprint") != driver:
        errors.append("runtime cache v2 device fingerprint does not match its driver")
    shapes = material.get("shapes")
    if (
        not isinstance(shapes, dict)
        or not isinstance(shapes.get("profile"), str)
        or not shapes["profile"]
    ):
        errors.append("runtime cache v2 shapes material is incomplete")
    if scope not in {"request", "session", "global"}:
        errors.append("verified runtime cache v2 has an unknown scope")
    if mode not in {"memory", "filesystem", "hybrid"}:
        errors.append("verified runtime cache v2 has an unknown mode")
    if not isolation or isolation == "unverified":
        errors.append("verified runtime cache v2 has unverified isolation")
    return errors


def canonical_sha256(value: Any) -> str:
    payload = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def runtime_cache_key_sha256(
    *,
    key_version: int,
    key_fields: list[str],
    material: dict[str, Any],
) -> str:
    """Hash the portable v1/v2 runtime-cache identity envelope."""

    if key_version not in {1, 2}:
        raise ValueError(f"unsupported runtime cache key version: {key_version}")
    return canonical_sha256(
        {
            "key_version": key_version,
            "key_fields": list(key_fields),
            "material": material,
        }
    )


def hardware_identity_material(receipt: HardwareReceiptRecord) -> dict[str, Any]:
    runtime = receipt.runtime
    accelerator = receipt.accelerator
    return {
        "identity_version": 1,
        "scope": receipt.scope.value,
        "backend_family": receipt.backend_family.value,
        "host": {
            "os": receipt.host.os,
            "os_release": receipt.host.os_release,
            "machine": receipt.host.machine,
            "processor": receipt.host.processor,
        },
        "runtime": {
            "runtime_id": runtime.runtime_id,
            "framework": runtime.framework,
            "provider": runtime.provider,
            "resolved_device": runtime.resolved_device,
            "resolved_dtype": runtime.resolved_dtype,
            "packages": runtime.packages,
            "torch_cuda_build": runtime.torch_cuda_build,
            "torch_cuda_compiled_api": runtime.torch_cuda_compiled_api,
        },
        "accelerator": accelerator.model_dump(mode="json") if accelerator else None,
    }


def hardware_receipt_missing(receipt: HardwareReceiptRecord) -> list[str]:
    missing: list[str] = []
    if receipt.source_identity.status is not VerificationStatus.VERIFIED:
        missing.append("verified source identity")
    for name, value in (
        ("host OS", receipt.host.os),
        ("host OS release", receipt.host.os_release),
        ("host machine", receipt.host.machine),
    ):
        if not value or value == "unknown":
            missing.append(name)
    runtime = receipt.runtime
    for name, value in (
        ("runtime id", runtime.runtime_id),
        ("framework", runtime.framework),
        ("provider", runtime.provider),
    ):
        if not value:
            missing.append(name)
    if receipt.scope is ReceiptScope.EXECUTION:
        if not runtime.resolved_device:
            missing.append("resolved device")
        if not runtime.resolved_dtype:
            missing.append("resolved dtype")
    if receipt.backend_family is BackendFamily.CUDA:
        accelerator = receipt.accelerator
        if accelerator is None:
            missing.append("CUDA accelerator identity")
        else:
            for name, accelerator_value in (
                ("CUDA accelerator UUID", accelerator.uuid),
                ("CUDA PCI bus id", accelerator.pci_bus_id),
                ("CUDA compute capability", accelerator.compute_capability),
                ("CUDA total memory", accelerator.total_memory_bytes),
                ("NVIDIA driver", accelerator.driver_version),
                ("nvidia-smi index", accelerator.nvidia_smi_index),
            ):
                if accelerator_value is None or accelerator_value == "":
                    missing.append(name)
        if not runtime.torch_cuda_build:
            missing.append("Torch CUDA build")
        if not runtime.packages.get("torch"):
            missing.append("Torch package version")
        if runtime.runtime_id == "spandrel-pytorch" and not runtime.packages.get("spandrel"):
            missing.append("Spandrel package version")
    elif receipt.backend_family is BackendFamily.MLX:
        if receipt.host.os != "Darwin":
            missing.append("macOS host for MLX")
        if receipt.host.machine.lower() not in {"arm64", "aarch64"}:
            missing.append("Apple Silicon machine for MLX")
        if not runtime.packages.get("mlx"):
            missing.append("MLX package version")
    elif receipt.backend_family is BackendFamily.MPS:
        if receipt.host.os != "Darwin":
            missing.append("macOS host for MPS")
        if not runtime.packages.get("torch"):
            missing.append("Torch package version")
    elif receipt.backend_family is BackendFamily.OTHER:
        missing.append("supported backend family")
    return missing


def linear_percentile(values: list[float], quantile: float) -> float:
    if not values:
        raise ValueError("percentile requires at least one value")
    if not 0.0 <= quantile <= 1.0:
        raise ValueError("quantile must be between zero and one")
    finite = sorted(float(value) for value in values)
    if not all(math.isfinite(value) and value >= 0 for value in finite):
        raise ValueError("performance samples must be finite and non-negative")
    position = (len(finite) - 1) * quantile
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return finite[lower]
    fraction = position - lower
    return finite[lower] * (1.0 - fraction) + finite[upper] * fraction


def _performance_summary_for(
    samples: list[PerformanceSampleRecord],
    *,
    output_width: int,
    output_height: int,
) -> PerformanceSummaryRecord:
    measured = [sample.infer_seconds for sample in samples if sample.phase == "measured"]
    p50 = linear_percentile(measured, 0.50)
    p95 = linear_percentile(measured, 0.95)
    output_megapixels = (output_width * output_height) / 1_000_000
    throughput = output_megapixels / p50 if p50 > 0 else 0.0
    return PerformanceSummaryRecord(
        warm_p50_seconds=round(p50, 9),
        warm_p95_seconds=round(p95, 9),
        output_megapixels_per_second_at_p50_latency=round(throughput, 9),
    )


def _source_identity_missing(identity: SourceIdentityRecord) -> list[str]:
    missing: list[str] = []
    if not identity.package_version:
        missing.append("package version")
    if not identity.package_tree_sha256:
        missing.append("package tree SHA-256")
    if identity.source_mode is SourceMode.GIT_CHECKOUT:
        if not identity.git_revision:
            missing.append("Git revision")
        if identity.git_dirty is None:
            missing.append("Git dirty status")
        if not identity.source_tree_sha256:
            missing.append("source tree SHA-256")
    return missing
