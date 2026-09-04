from __future__ import annotations

from typing import Any

from PIL import Image, ImageFilter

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
        if runtime.device not in {"auto", "cpu"}:
            raise ValueError("Lanczos requires device='cpu' or 'auto'")
        if runtime.dtype not in {"auto", "uint8"}:
            raise ValueError("Lanczos currently supports only uint8 execution")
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
            working: Image.Image = source
            if working.mode not in {"L", "LA", "RGB", "RGBA"}:
                working = working.convert("RGBA" if "A" in working.getbands() else "RGB")
            output = working.resize(
                (request.geometry.target_width, request.geometry.target_height),
                resample=Image.Resampling.LANCZOS,
                reducing_gap=request.parameters.get("reducing_gap", 3.0),
            )
            sharpening = request.parameters.get("sharpening", 0.0)
            if sharpening > 0:
                output = _apply_bounded_sharpening(output, sharpening)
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


def _apply_bounded_sharpening(image: Image.Image, amount: float) -> Image.Image:
    alpha = image.getchannel("A") if "A" in image.getbands() else None
    color = image.convert("L" if image.mode == "LA" else "RGB") if alpha else image
    sharpened = color.filter(
        ImageFilter.UnsharpMask(
            radius=1.0,
            percent=max(1, round(amount * 150)),
            threshold=2,
        )
    )
    if alpha is not None:
        sharpened.putalpha(alpha)
    return sharpened
