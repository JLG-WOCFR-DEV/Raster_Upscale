from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from raster_upscale.manifests.schema import (
    AdapterKind,
    ModelManifest,
    RuntimeContractStatus,
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RuntimeResolutionError(RuntimeError):
    """The loaded runtime contradicts its request or manifest declaration."""


class RuntimeResolutionStatus(StrEnum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"


class RuntimeRequestRecord(StrictModel):
    provider: str = "auto"
    device: str
    dtype: str


class RuntimeResolvedRecord(StrictModel):
    runtime_id: str
    framework: str
    execution: str
    provider: str
    device: str
    dtype: str
    conversion: dict[str, Any]
    cache: dict[str, Any]


class RuntimeResolutionRecord(StrictModel):
    status: RuntimeResolutionStatus
    requested: RuntimeRequestRecord
    resolved: RuntimeResolvedRecord | None = None
    reasons: list[str] = Field(default_factory=list)
    fallbacks: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_status(self) -> RuntimeResolutionRecord:
        if self.status is RuntimeResolutionStatus.VERIFIED:
            if self.resolved is None:
                raise ValueError("verified runtime resolution requires resolved values")
            if self.reasons:
                raise ValueError("verified runtime resolution cannot contain failure reasons")
            if self.fallbacks:
                raise ValueError("verified runtime resolution cannot contain fallbacks")
        elif not self.reasons:
            raise ValueError("unverified runtime resolution requires at least one reason")
        return self


def unresolved_runtime(
    *,
    device: str,
    dtype: str,
    reason: str,
    provider: str = "auto",
) -> RuntimeResolutionRecord:
    return RuntimeResolutionRecord(
        status=RuntimeResolutionStatus.UNVERIFIED,
        requested=RuntimeRequestRecord(provider=provider, device=device, dtype=dtype),
        reasons=[reason],
    )


def resolve_loaded_runtime(
    manifest: ModelManifest,
    loaded_model: Any,
    *,
    requested_device: str,
    requested_dtype: str,
) -> RuntimeResolutionRecord:
    payload = _runtime_payload(manifest, loaded_model, requested_device, requested_dtype)
    return _validate_resolution(
        manifest,
        payload,
        requested_device=requested_device,
        requested_dtype=requested_dtype,
    )


def resolve_result_runtime(
    manifest: ModelManifest,
    metrics: dict[str, Any],
    *,
    requested_device: str,
    requested_dtype: str,
) -> RuntimeResolutionRecord:
    payload = metrics.get("runtime_resolution")
    return _validate_resolution(
        manifest,
        payload,
        requested_device=requested_device,
        requested_dtype=requested_dtype,
    )


def _runtime_payload(
    manifest: ModelManifest,
    loaded_model: Any,
    requested_device: str,
    requested_dtype: str,
) -> Any:
    ready_metrics = getattr(loaded_model, "ready_metrics", None)
    if isinstance(ready_metrics, dict) and "runtime_resolution" in ready_metrics:
        return ready_metrics["runtime_resolution"]
    if manifest.adapter is AdapterKind.LANCZOS:
        return _declared_payload(
            manifest,
            device="cpu",
            dtype="uint8" if requested_dtype == "auto" else requested_dtype,
        )
    if manifest.adapter is AdapterKind.SPANDREL and isinstance(loaded_model, dict):
        device = str(loaded_model.get("device") or requested_device)
        dtype = _normalise_dtype(str(loaded_model.get("model_dtype") or ""))
        if not dtype:
            return None
        return _declared_payload(manifest, device=device, dtype=dtype)
    return None


def _declared_payload(
    manifest: ModelManifest,
    *,
    device: str,
    dtype: str,
) -> dict[str, Any]:
    provider = _provider_for_device(manifest, device)
    if provider is None:
        raise RuntimeResolutionError(
            f"runtime {manifest.runtime.id!r} has no provider for resolved device {device!r}"
        )
    return {
        "runtime_id": manifest.runtime.id,
        "framework": manifest.runtime.framework,
        "execution": manifest.runtime.execution.value,
        "provider": provider.id,
        "device": device,
        "dtype": dtype,
        "conversion": manifest.runtime.conversion.model_dump(mode="json"),
        "cache": manifest.runtime.cache.model_dump(mode="json"),
    }


def _validate_resolution(
    manifest: ModelManifest,
    payload: Any,
    *,
    requested_device: str,
    requested_dtype: str,
) -> RuntimeResolutionRecord:
    request = RuntimeRequestRecord(
        provider="auto",
        device=requested_device,
        dtype=requested_dtype,
    )
    if manifest.runtime.contract_status is not RuntimeContractStatus.DECLARED:
        return RuntimeResolutionRecord(
            status=RuntimeResolutionStatus.UNVERIFIED,
            requested=request,
            reasons=["runtime contract was migrated from a legacy manifest"],
        )
    if not isinstance(payload, dict):
        return RuntimeResolutionRecord(
            status=RuntimeResolutionStatus.UNVERIFIED,
            requested=request,
            reasons=["runtime did not report resolved load values"],
        )
    try:
        resolved = RuntimeResolvedRecord.model_validate(payload)
    except ValueError as exc:
        return RuntimeResolutionRecord(
            status=RuntimeResolutionStatus.UNVERIFIED,
            requested=request,
            reasons=[f"runtime reported invalid resolved values: {exc}"],
        )

    expected = manifest.runtime
    contradictions: list[str] = []
    if resolved.runtime_id != expected.id:
        contradictions.append(
            f"runtime_id {resolved.runtime_id!r} != declared {expected.id!r}"
        )
    if resolved.framework != expected.framework:
        contradictions.append(
            f"framework {resolved.framework!r} != declared {expected.framework!r}"
        )
    if resolved.execution != expected.execution.value:
        contradictions.append(
            f"execution {resolved.execution!r} != declared {expected.execution.value!r}"
        )
    provider = next(
        (candidate for candidate in expected.providers if candidate.id == resolved.provider),
        None,
    )
    if provider is None:
        contradictions.append(f"provider {resolved.provider!r} is not declared")
    else:
        if _device_family(resolved.device) != _device_family(provider.device):
            contradictions.append(
                f"device {resolved.device!r} does not match provider {provider.id!r}"
            )
        if resolved.dtype not in provider.dtypes:
            contradictions.append(
                f"dtype {resolved.dtype!r} is not declared for provider {provider.id!r}"
            )
    if resolved.conversion != expected.conversion.model_dump(mode="json"):
        contradictions.append("resolved conversion does not match its declaration")
    if resolved.cache != expected.cache.model_dump(mode="json"):
        contradictions.append("resolved cache does not match its declaration")
    if requested_device != "auto" and (
        _device_family(resolved.device) != _device_family(requested_device)
    ):
        contradictions.append(
            f"resolved device {resolved.device!r} differs from requested {requested_device!r}"
        )
    if requested_dtype != "auto" and resolved.dtype != requested_dtype:
        contradictions.append(
            f"resolved dtype {resolved.dtype!r} differs from requested {requested_dtype!r}"
        )
    if contradictions:
        raise RuntimeResolutionError("; ".join(contradictions))
    return RuntimeResolutionRecord(
        status=RuntimeResolutionStatus.VERIFIED,
        requested=request,
        resolved=resolved,
    )


def _provider_for_device(manifest: ModelManifest, device: str):
    family = _device_family(device)
    return next(
        (
            provider
            for provider in manifest.runtime.providers
            if _device_family(provider.device) == family
        ),
        None,
    )


def _device_family(value: str) -> str:
    return value.lower().split(":", maxsplit=1)[0]


def _normalise_dtype(value: str) -> str:
    lowered = value.lower()
    if "bfloat16" in lowered or lowered == "bf16":
        return "bf16"
    if "float16" in lowered or lowered == "fp16":
        return "fp16"
    if "float32" in lowered or lowered == "fp32":
        return "fp32"
    return lowered
