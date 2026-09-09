from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from raster_upscale.adapters.base import ModelAdapter
from raster_upscale.manifests.schema import ModelManifest
from raster_upscale.measurement import HardwareReceiptRecord
from raster_upscale.models.provenance import ReproducibilityRecord
from raster_upscale.runs.runtime import RuntimeResolutionRecord
from raster_upscale.runs.runtime_cache import (
    RuntimeCacheIdentity,
    remove_session_cache_directory,
)


def load_identity_parameters(model_id: str, parameters: dict[str, Any]) -> dict[str, Any]:
    """Lanczos sharpening/reducing_gap are inference-only; neural engines reload on any param."""
    if model_id == "lanczos":
        return {}
    return dict(parameters)


@dataclass(frozen=True)
class ModelSessionKey:
    model_id: str
    device: str
    dtype: str
    seed: int | None
    load_parameters: str
    model_path: str | None
    model_path_sha256: str | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "device": self.device,
            "dtype": self.dtype,
            "seed": self.seed,
            "load_parameters": json.loads(self.load_parameters),
            "model_path": self.model_path,
            "model_path_sha256": self.model_path_sha256,
        }


def model_session_key(
    *,
    model_id: str,
    device: str,
    dtype: str,
    seed: int | None,
    parameters: dict[str, Any],
    model_path: Path | None,
    model_path_sha256: str | None,
) -> ModelSessionKey:
    load_parameters = load_identity_parameters(model_id, parameters)
    return ModelSessionKey(
        model_id=model_id,
        device=device,
        dtype=dtype,
        seed=seed,
        load_parameters=json.dumps(
            load_parameters,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ),
        model_path=str(model_path.resolve()) if model_path else None,
        model_path_sha256=model_path_sha256,
    )


@dataclass
class ModelSession:
    """A loaded adapter/model instance that may serve multiple image runs."""

    manifest: ModelManifest
    adapter: ModelAdapter
    loaded_model: Any
    device: str
    dtype: str
    actual_dtype: str | None
    seed: int | None
    parameters: dict[str, Any]
    model_path: Path | None
    model_path_sha256: str | None
    model_security: dict[str, Any] | None
    reproducibility_status: Literal["qualified", "unqualified"]
    provenance: ReproducibilityRecord
    runtime: RuntimeResolutionRecord
    runtime_cache: RuntimeCacheIdentity
    hardware_receipt: HardwareReceiptRecord | None
    runtime_cache_directory: Path | None
    directory: Path
    load_seconds: float
    session_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    reuse_count: int = 0
    unload_seconds: float = 0.0
    closed: bool = False

    def assert_compatible(
        self,
        *,
        model_id: str,
        device: str,
        dtype: str,
        seed: int | None,
        parameters: dict[str, Any],
        model_path: Path | None,
        model_path_sha256: str | None,
    ) -> None:
        if self.closed:
            raise RuntimeError("model session is already closed")
        expected_path = self.model_path.resolve() if self.model_path else None
        actual_path = model_path.resolve() if model_path else None
        mismatches: list[str] = []
        if self.manifest.id != model_id:
            mismatches.append(f"model {model_id!r} != {self.manifest.id!r}")
        if self.device != device:
            mismatches.append(f"device {device!r} != {self.device!r}")
        if self.dtype != dtype:
            mismatches.append(f"dtype {dtype!r} != {self.dtype!r}")
        if self.seed != seed:
            mismatches.append(f"seed {seed!r} != {self.seed!r}")
        if load_identity_parameters(self.manifest.id, self.parameters) != load_identity_parameters(
            model_id, parameters
        ):
            mismatches.append("resolved load parameters differ")
        if expected_path != actual_path:
            mismatches.append("model path differs")
        if self.model_path_sha256 != model_path_sha256:
            mismatches.append("model checkpoint hash differs")
        if mismatches:
            raise ValueError("incompatible model session: " + "; ".join(mismatches))

    def mark_used(self) -> int:
        self.reuse_count += 1
        return self.reuse_count

    def close(self) -> None:
        if self.closed:
            return
        started = time.perf_counter()
        try:
            self.adapter.unload(self.loaded_model)
        finally:
            remove_session_cache_directory(self.runtime_cache_directory)
            self.unload_seconds = time.perf_counter() - started
            self.closed = True

    def __enter__(self) -> ModelSession:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()
