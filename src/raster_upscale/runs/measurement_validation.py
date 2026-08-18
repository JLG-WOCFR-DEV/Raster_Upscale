from __future__ import annotations

from typing import Any

from pydantic import BaseModel, SerializerFunctionWrapHandler

from raster_upscale.measurement import (
    BackendFamily,
    HardwareReceiptRecord,
    MeasurementQualificationRecord,
    MeasurementQualificationStatus,
    ReceiptScope,
    VerificationStatus,
    runtime_cache_v2_contract_errors,
)
from raster_upscale.runs.runtime import RuntimeResolutionRecord, RuntimeResolutionStatus
from raster_upscale.runs.runtime_cache import RuntimeCacheIdentity, RuntimeCacheStatus


def measurement_qualification_errors(
    *,
    qualification: MeasurementQualificationRecord,
    hardware_receipt: HardwareReceiptRecord | None,
    runtime: RuntimeResolutionRecord,
    runtime_cache: RuntimeCacheIdentity,
) -> list[str]:
    """Return evidence-contract failures for a claimed qualified measurement.

    Non-measured and explicitly unqualified records remain readable. A qualified
    record, however, must be self-sufficient when parsed outside a bundle.
    """

    if qualification.status is not MeasurementQualificationStatus.QUALIFIED:
        return []

    errors: list[str] = []
    receipt = hardware_receipt
    if receipt is None:
        return ["qualified measurement requires a hardware receipt"]
    if receipt.status is not VerificationStatus.VERIFIED:
        errors.append("qualified measurement requires a verified hardware receipt")
    if receipt.scope is not ReceiptScope.EXECUTION:
        errors.append("qualified measurement requires an execution hardware receipt")
    if receipt.source_identity.status is not VerificationStatus.VERIFIED:
        errors.append("qualified measurement requires a verified source identity")

    if runtime.status is not RuntimeResolutionStatus.VERIFIED or runtime.resolved is None:
        errors.append("qualified measurement requires a verified runtime resolution")
        return errors

    resolved = runtime.resolved
    expected_backend = _backend_for_device(resolved.device)
    if receipt.backend_family is not expected_backend:
        errors.append("hardware receipt backend does not match the resolved runtime")
    comparisons = (
        ("runtime id", receipt.runtime.runtime_id, resolved.runtime_id),
        ("framework", receipt.runtime.framework, resolved.framework),
        ("provider", receipt.runtime.provider, resolved.provider),
        ("resolved device", receipt.runtime.resolved_device, resolved.device),
        ("resolved dtype", receipt.runtime.resolved_dtype, resolved.dtype),
    )
    for label, observed, expected in comparisons:
        if observed != expected:
            errors.append(f"hardware receipt {label} does not match the resolved runtime")

    if expected_backend is BackendFamily.CUDA:
        if runtime_cache.key_version != 2:
            errors.append("qualified CUDA measurement requires runtime cache key version 2")
        if runtime_cache.status is not RuntimeCacheStatus.VERIFIED:
            errors.append("qualified CUDA measurement requires a verified runtime cache")
        errors.extend(
            runtime_cache_v2_contract_errors(
                key_fields=runtime_cache.key_fields,
                material=runtime_cache.material,
                scope=runtime_cache.scope,
                mode=runtime_cache.mode,
                isolation=runtime_cache.isolation,
            )
        )
        cached_hardware = runtime_cache.material.get("hardware_identity_sha256")
        if cached_hardware != receipt.hardware_identity_sha256:
            errors.append("CUDA runtime cache hardware identity does not match the receipt")
        if runtime_cache.material.get("provider") != resolved.provider:
            errors.append("CUDA runtime cache provider does not match the resolved runtime")
        if runtime_cache.material.get("dtype") != resolved.dtype:
            errors.append("CUDA runtime cache dtype does not match the resolved runtime")
        cached_runtime = runtime_cache.material.get("runtime")
        if not isinstance(cached_runtime, dict) or (
            cached_runtime.get("id") != resolved.runtime_id
            or cached_runtime.get("framework") != resolved.framework
            or cached_runtime.get("execution") != resolved.execution
        ):
            errors.append("CUDA runtime cache runtime identity does not match the resolved runtime")
        cached_device = runtime_cache.material.get("device")
        if not isinstance(cached_device, dict) or cached_device.get("resolved") != resolved.device:
            errors.append("CUDA runtime cache device does not match the resolved runtime")
        cached_driver = runtime_cache.material.get("driver")
        if not isinstance(cached_driver, dict) or (
            cached_driver.get("family") != "cuda"
            or cached_driver.get("status") != "verified"
            or cached_driver.get("hardware_identity_sha256")
            != receipt.hardware_identity_sha256
        ):
            errors.append("CUDA runtime cache driver fingerprint does not match the receipt")
    return list(dict.fromkeys(errors))


def revalidate_evidence_serialization(
    model: BaseModel,
    handler: SerializerFunctionWrapHandler,
) -> Any:
    """Re-run nested evidence contracts immediately before serialization.

    Pydantic validates construction but mutable nested dictionaries can later be
    changed without assignment validation. The serializer's default handler
    first produces the exact payload that would be written; parsing that payload
    again makes every nested hash and cross-record qualification gate fail closed.
    """

    payload = handler(model)
    if not isinstance(payload, dict):
        raise ValueError("evidence serialization must produce a JSON object")
    for field_name in ("schema_version", "document_type"):
        field = type(model).model_fields.get(field_name)
        if field is None:
            continue
        expected = field.default
        if payload.get(field_name) != expected:
            raise ValueError(
                f"serialized {field_name} does not match the current evidence contract"
            )
    type(model).model_validate(payload)
    return payload


def validate_measurement_qualification_contract(
    *,
    qualification: MeasurementQualificationRecord,
    hardware_receipt: HardwareReceiptRecord | None,
    runtime: RuntimeResolutionRecord,
    runtime_cache: RuntimeCacheIdentity,
) -> None:
    errors = measurement_qualification_errors(
        qualification=qualification,
        hardware_receipt=hardware_receipt,
        runtime=runtime,
        runtime_cache=runtime_cache,
    )
    if errors:
        raise ValueError("invalid measurement qualification: " + "; ".join(errors))


def _backend_for_device(device: str) -> BackendFamily:
    family = device.lower().split(":", maxsplit=1)[0]
    try:
        return BackendFamily(family)
    except ValueError:
        return BackendFamily.OTHER
