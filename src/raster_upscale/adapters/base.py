from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from raster_upscale.image.geometry import TargetGeometry
from raster_upscale.jobs.cancellation import CancellationToken
from raster_upscale.manifests.schema import ModelManifest


@dataclass(frozen=True)
class RuntimeContext:
    device: str
    dtype: str
    run_directory: Path
    cache_directory: Path | None = None
    cancellation: CancellationToken | None = None


@dataclass(frozen=True)
class ModelLoadRequest:
    """Stable model-loading inputs shared by one or more inference requests."""

    seed: int | None
    parameters: dict[str, Any] = field(default_factory=dict)
    model_path: Path | None = None


@dataclass(frozen=True)
class InferenceRequest:
    input_path: Path
    output_path: Path
    geometry: TargetGeometry
    seed: int | None
    parameters: dict[str, Any] = field(default_factory=dict)
    model_path: Path | None = None


@dataclass(frozen=True)
class AdapterResult:
    output_path: Path
    warnings: tuple[str, ...] = ()
    artifacts: dict[str, Path] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)


class ModelAdapter(ABC):
    @abstractmethod
    def availability(self, manifest: ModelManifest, runtime: RuntimeContext) -> tuple[bool, str]:
        """Return whether the adapter can run in the current environment."""

    @abstractmethod
    def load(
        self,
        manifest: ModelManifest,
        runtime: RuntimeContext,
        request: ModelLoadRequest,
    ) -> Any:
        """Load model state. Return an opaque value passed to infer and unload."""

    @abstractmethod
    def infer(
        self,
        loaded_model: Any,
        manifest: ModelManifest,
        runtime: RuntimeContext,
        request: InferenceRequest,
    ) -> AdapterResult:
        """Run one inference request."""

    def unload(self, loaded_model: Any) -> None:  # noqa: B027 - optional lifecycle hook
        """Release model state. Adapters may override."""
