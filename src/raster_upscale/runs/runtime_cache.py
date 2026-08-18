from __future__ import annotations

import hashlib
import hmac
import json
import shutil
import tempfile
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from raster_upscale.manifests.schema import AdapterKind, ModelManifest
from raster_upscale.measurement import HardwareReceiptRecord
from raster_upscale.measurement.schema import (
    BackendFamily,
    ReceiptScope,
    VerificationStatus,
    hardware_receipt_missing,
    runtime_cache_v2_contract_errors,
)
from raster_upscale.models.provenance import ReproducibilityRecord
from raster_upscale.runs.runtime import RuntimeResolutionRecord, RuntimeResolutionStatus


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RuntimeCacheStatus(StrEnum):
    DISABLED = "disabled"
    VERIFIED = "verified"
    UNVERIFIED = "unverified"


class RuntimeCacheIdentity(StrictModel):
    key_version: Literal[1, 2] = 2
    status: RuntimeCacheStatus
    key_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    scope: str
    mode: str
    isolation: str
    key_fields: list[str] = Field(default_factory=list)
    material: dict[str, Any] = Field(default_factory=dict)
    reasons: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_status(self) -> RuntimeCacheIdentity:
        if self.key_sha256 is not None:
            expected = runtime_cache_key_sha256(
                key_version=self.key_version,
                key_fields=self.key_fields,
                material=self.material,
            )
            if not hmac.compare_digest(self.key_sha256, expected):
                raise ValueError(
                    "runtime cache key SHA-256 does not match its canonical material"
                )
        if self.status is RuntimeCacheStatus.VERIFIED:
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
        elif self.status is RuntimeCacheStatus.UNVERIFIED and not self.reasons:
            raise ValueError("unverified runtime cache requires at least one reason")
        elif self.status is RuntimeCacheStatus.DISABLED:
            if self.key_sha256 is not None or self.material or self.reasons:
                raise ValueError("disabled runtime cache cannot contain key material")
        return self


def disabled_runtime_cache() -> RuntimeCacheIdentity:
    return RuntimeCacheIdentity(
        key_version=2,
        status=RuntimeCacheStatus.DISABLED,
        scope="request",
        mode="none",
        isolation="not-applicable",
    )


def unresolved_runtime_cache(reason: str) -> RuntimeCacheIdentity:
    return RuntimeCacheIdentity(
        key_version=2,
        status=RuntimeCacheStatus.UNVERIFIED,
        scope="unknown",
        mode="unknown",
        isolation="unverified",
        reasons=[reason],
    )


def create_session_cache_directory(manifest: ModelManifest) -> Path | None:
    """Isolate filesystem-backed framework caches for one loaded model session."""

    cache = manifest.runtime.cache
    if cache.scope != "session" or cache.mode not in {"filesystem", "hybrid"}:
        return None
    return Path(tempfile.mkdtemp(prefix=f"raster-upscale-{manifest.id}-runtime-"))


def remove_session_cache_directory(path: Path | None) -> None:
    if path is None:
        return
    resolved = path.resolve()
    temporary_root = Path(tempfile.gettempdir()).resolve()
    try:
        resolved.relative_to(temporary_root)
    except ValueError as exc:
        raise ValueError(
            f"refusing to remove runtime cache outside the temporary root: {resolved}"
        ) from exc
    if not resolved.name.startswith("raster-upscale-") or "-runtime-" not in resolved.name:
        raise ValueError(f"refusing to remove unexpected runtime cache path: {resolved}")
    shutil.rmtree(resolved, ignore_errors=False)


def resolve_runtime_cache_identity(
    *,
    manifest: ModelManifest,
    runtime: RuntimeResolutionRecord,
    provenance: ReproducibilityRecord,
    parameters: dict[str, Any],
    model_path_sha256: str | None,
    hardware_receipt: HardwareReceiptRecord | None = None,
) -> RuntimeCacheIdentity:
    cache = manifest.runtime.cache
    if cache.mode == "none":
        return disabled_runtime_cache()

    reasons: list[str] = []
    required_fields = {"runtime", "provider", "device", "driver", "dtype", "shapes"}
    if manifest.runtime.conversion.cacheable:
        required_fields.add("weights")
    missing_key_fields = sorted(required_fields.difference(cache.key_fields))
    if missing_key_fields:
        reasons.append(
            "runtime cache declaration omits required key fields: "
            + ", ".join(missing_key_fields)
        )
    resolved = runtime.resolved
    if runtime.status is not RuntimeResolutionStatus.VERIFIED or resolved is None:
        reasons.append("runtime resolution is not verified")

    assets = sorted(
        (
            {
                "id": asset.id,
                "role": asset.role.value,
                "sha256": asset.sha256,
                "revision": asset.revision,
            }
            for asset in provenance.assets
        ),
        key=lambda item: (item["role"], item["id"]),
    )
    if model_path_sha256 and not any(item["sha256"] == model_path_sha256 for item in assets):
        assets.append(
            {
                "id": "model-path",
                "role": "checkpoint",
                "sha256": model_path_sha256,
                "revision": None,
            }
        )
    if manifest.runtime.conversion.cacheable and not assets:
        reasons.append("cacheable conversion has no resolved asset fingerprint")
    if any(not item["sha256"] for item in assets):
        reasons.append("one or more runtime assets lack a content fingerprint")

    effective_device = (
        resolved.device if resolved is not None else runtime.requested.device
    )
    hardware_identity_sha256: str | None = None
    if _device_family(effective_device) == "cuda":
        hardware_identity_sha256, receipt_reasons = _hardware_receipt_identity(
            hardware_receipt,
            resolved_dtype=resolved.dtype if resolved is not None else runtime.requested.dtype,
        )
        reasons.extend(receipt_reasons)

    environment = (
        provenance.worker_environment
        if manifest.adapter is AdapterKind.EXTERNAL
        else provenance.environment
    )
    if environment is None:
        reasons.append("runtime environment fingerprint is missing")
    environment_hash = environment.sha256 if environment is not None else None
    if _device_family(effective_device) == "cuda":
        driver = _cuda_driver_material(hardware_identity_sha256)
    else:
        driver = _driver_material(
            effective_device,
            environment.details if environment is not None else {},
        )
    if driver["status"] != "verified":
        reasons.append(str(driver["reason"]))

    if cache.scope == "global" and cache.mode in {"filesystem", "hybrid"}:
        reasons.append("global filesystem runtime cache is not managed yet")
        isolation = "global-reuse-refused"
    elif cache.scope == "session" and cache.mode in {"filesystem", "hybrid"}:
        if resolved is not None and resolved.device.split(":", maxsplit=1)[0] == "mlx":
            reasons.append(
                "Metal kernel cache is system managed and cannot be isolated by MLX"
            )
            isolation = "isolated-session-directory-partial"
        else:
            isolation = "isolated-session-directory"
    elif cache.scope == "session" and cache.mode == "memory":
        isolation = "loaded-session-instance"
    else:
        isolation = f"{cache.scope}-{cache.mode}"

    weights = [item for item in assets if item["role"] != "code"]
    code = [item for item in assets if item["role"] == "code"]
    material: dict[str, Any] = {
        "hardware_identity_sha256": hardware_identity_sha256,
        "weights": weights,
        "code": code,
        "runtime": {
            "id": resolved.runtime_id if resolved is not None else manifest.runtime.id,
            "framework": resolved.framework if resolved is not None else manifest.runtime.framework,
            "execution": (
                resolved.execution if resolved is not None else manifest.runtime.execution.value
            ),
            "environment_sha256": environment_hash,
            "conversion": manifest.runtime.conversion.model_dump(mode="json"),
        },
        "provider": resolved.provider if resolved is not None else None,
        "device": {
            "requested": runtime.requested.device,
            "resolved": resolved.device if resolved is not None else None,
            "fingerprint": driver,
        },
        "driver": driver,
        "dtype": resolved.dtype if resolved is not None else runtime.requested.dtype,
        "quantization": _selected_parameters(parameters, ("quant",)),
        "tiling": _selected_parameters(parameters, ("tile", "overlap")),
        "shapes": {"profile": "dynamic-per-request"},
    }
    key_sha256 = runtime_cache_key_sha256(
        key_version=2,
        key_fields=list(cache.key_fields),
        material=material,
    )
    unique_reasons = list(dict.fromkeys(reasons))
    return RuntimeCacheIdentity(
        key_version=2,
        status=(
            RuntimeCacheStatus.UNVERIFIED
            if unique_reasons
            else RuntimeCacheStatus.VERIFIED
        ),
        key_sha256=key_sha256,
        scope=cache.scope,
        mode=cache.mode,
        isolation=isolation,
        key_fields=list(cache.key_fields),
        material=material,
        reasons=unique_reasons,
    )


def _selected_parameters(
    parameters: dict[str, Any],
    fragments: tuple[str, ...],
) -> dict[str, Any]:
    return {
        key: parameters[key]
        for key in sorted(parameters)
        if any(fragment in key.lower() for fragment in fragments)
    }


def _hardware_receipt_identity(
    receipt: HardwareReceiptRecord | Any | None,
    *,
    resolved_dtype: str,
) -> tuple[str | None, list[str]]:
    """Resolve the immutable CUDA identity used by cache keys.

    The measurement package owns the receipt contract and its canonical hashes.
    Only the immutable hardware identity is consumed here; timestamps, power
    state and observed power draw deliberately never enter the cache key.
    """

    if receipt is None:
        return None, ["CUDA hardware receipt is missing"]
    try:
        typed = (
            receipt
            if isinstance(receipt, HardwareReceiptRecord)
            else HardwareReceiptRecord.model_validate(receipt)
        )
    except ValueError as exc:
        return None, [f"CUDA hardware receipt is incompatible or incomplete: {exc}"]
    missing = hardware_receipt_missing(typed)
    if not typed.memory_definitions:
        missing.append("memory definitions")
    if typed.status is not VerificationStatus.VERIFIED:
        missing.append("verified receipt status")
    if typed.backend_family is not BackendFamily.CUDA:
        return None, ["CUDA hardware receipt is incompatible: backend is not CUDA"]
    if typed.scope is not ReceiptScope.EXECUTION:
        return None, ["CUDA hardware receipt is incompatible: scope is not execution"]
    if (
        typed.runtime.resolved_device is None
        or _device_family(typed.runtime.resolved_device) != "cuda"
    ):
        missing.append("CUDA resolved device")
    if resolved_dtype != "auto" and typed.runtime.resolved_dtype != resolved_dtype:
        return None, [
            "CUDA hardware receipt is incompatible: resolved dtype does not match runtime"
        ]
    if missing:
        return None, [
            "CUDA hardware receipt is incomplete: " + ", ".join(dict.fromkeys(missing))
        ]
    return typed.hardware_identity_sha256, []


def _cuda_driver_material(identity: str | None) -> dict[str, Any]:
    if identity is None:
        return {
            "family": "cuda",
            "status": "unverified",
            "reason": "CUDA cache identity requires a verified hardware receipt",
        }
    return {
        "family": "cuda",
        "status": "verified",
        "source": "hardware-receipt",
        "hardware_identity_sha256": identity,
    }


def _driver_material(device: str, details: dict[str, Any]) -> dict[str, Any]:
    family = device.lower().split(":", maxsplit=1)[0]
    runtime_value = details.get("runtime")
    runtime: dict[str, Any] = runtime_value if isinstance(runtime_value, dict) else {}
    base = {
        "family": family,
        "os_release": details.get("os_release"),
        "machine": details.get("machine"),
    }
    if family == "cuda":
        driver = runtime.get("driver")
        cuda = runtime.get("cuda")
        device_name = runtime.get("device")
        if not driver or not cuda or not device_name:
            return {
                **base,
                "status": "unverified",
                "driver": driver,
                "runtime": cuda,
                "device": device_name,
                "reason": "CUDA cache identity lacks driver, runtime, or device fingerprint",
            }
        return {
            **base,
            "status": "verified",
            "driver": driver,
            "runtime": cuda,
            "device": device_name,
        }
    if family in {"mlx", "mps"}:
        if not base["os_release"] or not base["machine"]:
            return {
                **base,
                "status": "unverified",
                "reason": "Metal cache identity lacks OS or machine fingerprint",
            }
        return {**base, "status": "verified"}
    if not base["os_release"] or not base["machine"]:
        return {
            **base,
            "status": "unverified",
            "reason": "runtime cache identity lacks OS or machine fingerprint",
        }
    return {**base, "status": "verified"}


def _device_family(value: str) -> str:
    return value.lower().split(":", maxsplit=1)[0]


def runtime_cache_key_sha256(
    *,
    key_version: int,
    key_fields: list[str],
    material: dict[str, Any],
) -> str:
    """Hash runtime-cache material with the selected immutable key contract."""

    if key_version == 1:
        envelope = _runtime_cache_key_v1(key_fields=key_fields, material=material)
    elif key_version == 2:
        envelope = _runtime_cache_key_v2(key_fields=key_fields, material=material)
    else:
        raise ValueError(f"unsupported runtime cache key version: {key_version}")
    return _canonical_sha256(envelope)


def _runtime_cache_key_v1(
    *,
    key_fields: list[str],
    material: dict[str, Any],
) -> dict[str, Any]:
    # Historical v1 records used this exact envelope. Keep it byte-compatible.
    return {
        "key_version": 1,
        "key_fields": list(key_fields),
        "material": material,
    }


def _runtime_cache_key_v2(
    *,
    key_fields: list[str],
    material: dict[str, Any],
) -> dict[str, Any]:
    return {
        "key_version": 2,
        "key_fields": list(key_fields),
        "material": material,
    }


def _canonical_sha256(value: Any) -> str:
    payload = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()
