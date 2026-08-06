from __future__ import annotations

from typing import Any

from PIL import Image

from raster_upscale.adapters.base import (
    AdapterResult,
    InferenceRequest,
    ModelAdapter,
    ModelLoadRequest,
    RuntimeContext,
)
from raster_upscale.image.io import save_with_source_metadata
from raster_upscale.manifests.schema import ModelManifest


class LanczosAdapter(ModelAdapter):
    def availability(self, manifest: ModelManifest, runtime: RuntimeContext) -> tuple[bool, str]:
        return True, "Pillow Lanczos baseline is available"

    def load(
        self,
        manifest: ModelManifest,
        runtime: RuntimeContext,
        request: ModelLoadRequest,
    ) -> None:
        return None

    def infer(
        self,
        loaded_model: Any,
        manifest: ModelManifest,
        runtime: RuntimeContext,
        request: InferenceRequest,
    ) -> AdapterResult:
        del loaded_model, manifest, runtime
        with Image.open(request.input_path) as source:
            source.load()
            output = source.resize(
                (request.geometry.target_width, request.geometry.target_height),
                resample=Image.Resampling.LANCZOS,
                reducing_gap=request.parameters.get("reducing_gap", 3.0),
            )
            save_with_source_metadata(output, request.input_path, request.output_path)

        return AdapterResult(
            output_path=request.output_path,
            warnings=(
                "Lanczos is a deterministic resampling baseline, not a learned restoration model.",
                "Profile-encoded pixels are resized directly; scene-linear colour processing "
                "is not enabled.",
                "EXIF is recorded from the source but not reconstructed on resized output.",
            ),
        )
