from pathlib import Path

import numpy as np
from PIL import Image

from raster_upscale.adapters.base import (
    AdapterResult,
    InferenceRequest,
    ModelAdapter,
    ModelLoadRequest,
    RuntimeContext,
)
from raster_upscale.manifests.schema import ModelManifest
from raster_upscale.postprocess.diagnostics import load_postprocess_diagnostics
from raster_upscale.runs.orchestrator import RunOrchestrator

_MANIFEST = ModelManifest.model_validate(
    {
        "schema_version": 1,
        "id": "test-tiled",
        "display_name": "Test tiled adapter",
        "family": "test",
        "status": "experimental",
        "adapter": "lanczos",
        "implementation": {"code_license": "Apache-2.0"},
        "capabilities": {
            "scales": [2],
            "arbitrary_target_size": True,
            "devices": ["cpu"],
            "dtypes": ["uint8"],
            "deterministic_seed": True,
            "alpha": "unsupported",
            "tiling": {"pixel": True, "latent": False, "vae": False},
        },
        "parameters": {},
    }
)


class _ManifestRepository:
    def get(self, model_id: str) -> ModelManifest:
        assert model_id == _MANIFEST.id
        return _MANIFEST


class _TiledAdapter(ModelAdapter):
    def availability(self, manifest: ModelManifest, runtime: RuntimeContext):
        return True, "test"

    def load(self, manifest: ModelManifest, runtime: RuntimeContext, request: ModelLoadRequest):
        return None

    def infer(
        self,
        loaded_model,
        manifest: ModelManifest,
        runtime: RuntimeContext,
        request: InferenceRequest,
    ) -> AdapterResult:
        with Image.open(request.input_path) as source:
            output = source.convert("RGB").resize(
                (request.geometry.target_width, request.geometry.target_height),
                Image.Resampling.BICUBIC,
            )
        array = np.asarray(output, dtype=np.int16).copy()
        boundary = request.geometry.target_width // 2
        array[:, boundary:, :] += 15
        Image.fromarray(np.clip(array, 0, 255).astype(np.uint8), mode="RGB").save(
            request.output_path
        )
        return AdapterResult(
            output_path=request.output_path,
            metrics={
                "tile_vertical_boundaries_px": [boundary],
                "tile_horizontal_boundaries_px": [],
            },
        )


class _AdapterRegistry:
    def get(self, kind):
        return _TiledAdapter()


def test_run_attaches_seam_metrics_and_preview(tmp_path: Path) -> None:
    reference_array = np.zeros((64, 96, 3), dtype=np.uint8)
    reference_array[..., 0] = np.linspace(10, 230, 96, dtype=np.uint8)[None, :]
    reference_array[..., 1] = 90
    reference_array[..., 2] = 140
    reference = Image.fromarray(reference_array, mode="RGB")
    source = reference.resize((48, 32), Image.Resampling.BOX)
    source_path = tmp_path / "source.png"
    reference_path = tmp_path / "reference.png"
    source.save(source_path)
    reference.save(reference_path)

    record, run_directory = RunOrchestrator(
        manifests=_ManifestRepository(),
        adapters=_AdapterRegistry(),
    ).run(
        model_id="test-tiled",
        source_path=source_path,
        output_root=tmp_path / "runs",
        scale=2,
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        reference_path=reference_path,
    )

    assert record.quality_metrics["seam_boundary_count"] == 1
    assert record.quality_metrics["seam_max_boundary_mean_excess_luma"] > 5
    assert record.adapter_metrics["seam_diagnostics_generated"] is True
    assert (run_directory / record.artifacts["seam_analysis_preview"]).is_file()
    diagnostics = load_postprocess_diagnostics(run_directory, record)
    assert diagnostics is not None
    source_seams = [
        signal
        for signal in diagnostics.signals
        if signal.signal_id.startswith("source_seam_max")
    ]
    assert len(source_seams) == 3
    assert all(signal.evidence["comparison_mode"] == "bicubic-source-residual" for signal in source_seams)
    assert (run_directory / record.artifacts["postprocess_seam_preview"]).is_file()
    report = (run_directory / record.artifacts["report"]).read_text(encoding="utf-8")
    assert "Declared tile-boundary diagnostics" in report
    assert "Source-only tile-boundary diagnostic" in report
