from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel

from raster_upscale.measurement.schema import (
    BackendFamily,
    HardwareReceiptRecord,
    MeasurementQualificationRecord,
    MeasurementQualificationStatus,
    PerformanceMeasurementRecord,
    PerformanceMeasurementStatus,
    PerformanceProtocolRecord,
    PerformanceSampleRecord,
    PerformanceSummaryRecord,
    ReceiptScope,
    RuntimeCacheIdentityRecord,
    VerificationStatus,
    _performance_summary_for,
)


def build_performance_measurement(
    *,
    measurement_id: str,
    receipt: HardwareReceiptRecord,
    model_id: str,
    input_sha256: str,
    input_width: int,
    input_height: int,
    output_width: int,
    output_height: int,
    load_seconds: float,
    protocol: PerformanceProtocolRecord,
    samples: list[PerformanceSampleRecord],
    runtime_cache: RuntimeCacheIdentityRecord | BaseModel | dict[str, Any] | None = None,
    tile_size: int | None = None,
    tile_overlap: int | None = None,
    complete: bool = True,
    created_at: datetime | None = None,
) -> PerformanceMeasurementRecord:
    """Build a descriptive S10 warm profile while retaining every raw timing sample."""

    # Fail closed if a caller mutated one of the receipt's auto-hashed fields.
    receipt.model_dump(mode="json")
    cache_identity = _portable_runtime_cache_identity(runtime_cache)
    reasons: list[str] = []
    if receipt.scope is not ReceiptScope.EXECUTION:
        reasons.append("S10 performance measurement requires an execution-scoped receipt")
    if receipt.status is not VerificationStatus.VERIFIED:
        reasons.extend(f"hardware receipt: {reason}" for reason in receipt.reasons)
    if receipt.source_identity.status is not VerificationStatus.VERIFIED:
        reasons.extend(
            f"source identity: {reason}" for reason in receipt.source_identity.reasons
        )
    if receipt.backend_family is BackendFamily.CUDA:
        if protocol.cuda_synchronization != "before-and-after":
            reasons.append("CUDA timings require synchronization before and after inference")
        if cache_identity is None or cache_identity.status != "verified":
            reasons.append("qualified CUDA measurement requires a verified runtime cache")
        elif cache_identity.key_version != 2:
            reasons.append("qualified CUDA measurement requires runtime cache key version 2")
        elif (
            cache_identity.material.get("hardware_identity_sha256")
            != receipt.hardware_identity_sha256
        ):
            reasons.append("CUDA runtime cache hardware identity does not match the receipt")
    elif protocol.cuda_synchronization != "not-applicable":
        reasons.append("non-CUDA timings must mark CUDA synchronization not applicable")
    if not complete:
        reasons.append("performance measurement is incomplete")

    measured = [sample.infer_seconds for sample in samples if sample.phase == "measured"]
    summary: PerformanceSummaryRecord | None = None
    if complete and measured:
        summary = _performance_summary_for(
            samples,
            output_width=output_width,
            output_height=output_height,
        )
    elif complete:
        reasons.append("performance measurement contains no measured samples")

    unique_reasons = list(dict.fromkeys(reasons))
    qualification = MeasurementQualificationRecord(
        profile_id="s10-warm-v1",
        status=(
            MeasurementQualificationStatus.UNQUALIFIED
            if unique_reasons
            else MeasurementQualificationStatus.QUALIFIED
        ),
        reasons=unique_reasons,
        warnings=list(receipt.warnings),
    )
    runtime = receipt.runtime
    return PerformanceMeasurementRecord(
        measurement_id=measurement_id,
        # datetime.UTC does not exist in Python 3.10 worker environments.
        created_at=created_at or datetime.now(timezone.utc),  # noqa: UP017
        status=(
            PerformanceMeasurementStatus.COMPLETE
            if complete
            else PerformanceMeasurementStatus.INCOMPLETE
        ),
        qualification=qualification,
        backend_family=receipt.backend_family,
        hardware_receipt_sha256=receipt.receipt_sha256,
        hardware_identity_sha256=receipt.hardware_identity_sha256,
        source_identity_sha256=receipt.source_identity.source_identity_sha256,
        runtime_cache=cache_identity,
        model_id=model_id,
        input_sha256=input_sha256,
        input_width=input_width,
        input_height=input_height,
        output_width=output_width,
        output_height=output_height,
        provider=runtime.provider,
        resolved_dtype=runtime.resolved_dtype or "unresolved",
        tile_size=tile_size,
        tile_overlap=tile_overlap,
        load_seconds=load_seconds,
        protocol=protocol,
        samples=samples,
        summary=summary,
        warnings=list(receipt.warnings),
    )


def _portable_runtime_cache_identity(
    runtime_cache: RuntimeCacheIdentityRecord | BaseModel | dict[str, Any] | None,
) -> RuntimeCacheIdentityRecord | None:
    if runtime_cache is None:
        return None
    if isinstance(runtime_cache, BaseModel):
        payload = runtime_cache.model_dump(mode="json")
    else:
        payload = runtime_cache
    return RuntimeCacheIdentityRecord.model_validate(payload).model_copy(deep=True)
