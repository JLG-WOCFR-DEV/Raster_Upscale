from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from raster_upscale.adapters.base import (
    AdapterResult,
    InferenceRequest,
    ModelAdapter,
    ModelLoadRequest,
    RuntimeContext,
)
from raster_upscale.adapters.registry import AdapterRegistry
from raster_upscale.benchmark.runner import BenchmarkRunner
from raster_upscale.benchmark.schema import BenchmarkSessionRecord
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.image.io import save_with_source_metadata
from raster_upscale.manifests.schema import AdapterKind, ModelManifest
from raster_upscale.runs.orchestrator import RunOrchestrator
from raster_upscale.runs.schema import RunRecord


class CountingAdapter(ModelAdapter):
    def __init__(self) -> None:
        self.loads = 0
        self.infers = 0
        self.unloads = 0

    def availability(self, manifest: ModelManifest, runtime: RuntimeContext) -> tuple[bool, str]:
        return True, "test adapter"

    def load(
        self,
        manifest: ModelManifest,
        runtime: RuntimeContext,
        request: ModelLoadRequest,
    ) -> dict[str, Any]:
        self.loads += 1
        return {"loaded": True}

    def infer(
        self,
        loaded_model: Any,
        manifest: ModelManifest,
        runtime: RuntimeContext,
        request: InferenceRequest,
    ) -> AdapterResult:
        assert loaded_model["loaded"]
        self.infers += 1
        with Image.open(request.input_path) as source:
            output = source.resize(
                (request.geometry.target_width, request.geometry.target_height),
                Image.Resampling.LANCZOS,
            )
            save_with_source_metadata(output, request.input_path, request.output_path)
        return AdapterResult(output_path=request.output_path)

    def unload(self, loaded_model: Any) -> None:
        assert loaded_model["loaded"]
        self.unloads += 1


def test_benchmark_reuses_one_loaded_model(tmp_path: Path) -> None:
    corpus_dir = tmp_path / "corpus"
    _, manifest_path = generate_smoke_corpus(
        corpus_dir,
        cases_per_family=1,
        include_technical=False,
    )
    adapter = CountingAdapter()
    registry = AdapterRegistry()
    registry._adapters[AdapterKind.LANCZOS] = adapter
    runner = BenchmarkRunner(RunOrchestrator(adapters=registry))

    session, directory = runner.run(
        corpus_manifest=manifest_path,
        model_id="lanczos",
        output_root=tmp_path / "benchmarks",
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        limit=2,
    )

    assert adapter.loads == 1
    assert adapter.infers == 2
    assert adapter.unloads == 1
    assert session.model_session["reuse_count"] == 2
    assert session.model_session["load_seconds"] >= 0
    assert session.model_session["unload_seconds"] >= 0
    assert session.hardware_receipt is not None
    assert session.hardware_receipt.scope == "execution"
    assert session.hardware_receipt.backend_family == "cpu"
    assert session.model_session["hardware_receipt"]["receipt_sha256"] == (
        session.hardware_receipt.receipt_sha256
    )

    for result in session.results:
        run = json.loads((directory / result.run_directory / "run.json").read_text())
        assert run["adapter_metrics"]["model_session_reused"] is True
        assert run["timings"]["load_seconds"] == 0
        assert run["timings"]["unload_seconds"] == 0
        assert run["hardware_receipt"]["receipt_sha256"] == (
            session.hardware_receipt.receipt_sha256
        )
        assert run["measurement_qualification"]["status"] == "not-measured"

    qualified = {
        "profile_id": "s10-warm-v1",
        "status": "qualified",
        "reasons": [],
        "warnings": [],
    }
    session_payload = session.model_dump(mode="json")
    session_payload["measurement_qualification"] = qualified
    BenchmarkSessionRecord.model_validate(session_payload)
    without_receipt = {**session_payload, "hardware_receipt": None}
    with pytest.raises(ValueError, match="qualified measurement requires a hardware receipt"):
        BenchmarkSessionRecord.model_validate(without_receipt)

    mismatched_runtime = json.loads(json.dumps(session_payload))
    mismatched_runtime["runtime"]["resolved"]["provider"] = "different-provider"
    with pytest.raises(ValueError, match="receipt provider"):
        BenchmarkSessionRecord.model_validate(mismatched_runtime)

    run_payload = json.loads(
        (directory / session.results[0].run_directory / "run.json").read_text()
    )
    run_payload["measurement_qualification"] = qualified
    RunRecord.model_validate(run_payload)
    run_payload["hardware_receipt"] = None
    with pytest.raises(ValueError, match="qualified measurement requires a hardware receipt"):
        RunRecord.model_validate(run_payload)
