from __future__ import annotations

import pytest

from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.runs.runtime import (
    RuntimeResolutionError,
    RuntimeResolutionStatus,
    resolve_loaded_runtime,
    resolve_result_runtime,
)


def test_declared_lanczos_runtime_resolves_requested_and_actual_values() -> None:
    manifest = ManifestRepository().get("lanczos")

    resolution = resolve_loaded_runtime(
        manifest,
        None,
        requested_device="auto",
        requested_dtype="auto",
    )

    assert resolution.status is RuntimeResolutionStatus.VERIFIED
    assert resolution.requested.device == "auto"
    assert resolution.requested.dtype == "auto"
    assert resolution.resolved is not None
    assert resolution.resolved.provider == "pillow-cpu"
    assert resolution.resolved.device == "cpu"
    assert resolution.resolved.dtype == "uint8"


def test_explicit_runtime_fallback_is_rejected() -> None:
    manifest = ManifestRepository().get("lanczos")
    payload = {
        "runtime_id": "pillow-lanczos",
        "framework": "pillow",
        "execution": "in-process",
        "provider": "pillow-cpu",
        "device": "cpu",
        "dtype": "uint8",
        "conversion": manifest.runtime.conversion.model_dump(mode="json"),
        "cache": manifest.runtime.cache.model_dump(mode="json"),
    }

    with pytest.raises(RuntimeResolutionError, match="differs from requested"):
        resolve_result_runtime(
            manifest,
            {"runtime_resolution": payload},
            requested_device="cpu",
            requested_dtype="fp32",
        )


def test_runtime_payload_cannot_substitute_an_undeclared_provider() -> None:
    manifest = ManifestRepository().get("lanczos")
    payload = {
        "runtime_id": "pillow-lanczos",
        "framework": "pillow",
        "execution": "in-process",
        "provider": "mystery-provider",
        "device": "cpu",
        "dtype": "uint8",
        "conversion": manifest.runtime.conversion.model_dump(mode="json"),
        "cache": manifest.runtime.cache.model_dump(mode="json"),
    }

    with pytest.raises(RuntimeResolutionError, match="not declared"):
        resolve_result_runtime(
            manifest,
            {"runtime_resolution": payload},
            requested_device="cpu",
            requested_dtype="uint8",
        )
