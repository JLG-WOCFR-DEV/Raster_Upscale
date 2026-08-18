from pathlib import Path

import pytest
from PIL import Image
from pydantic import ValidationError

from raster_upscale.adapters.base import (
    InferenceRequest,
    ModelLoadRequest,
    RuntimeContext,
)
from raster_upscale.adapters.external import ExternalProcessAdapter, _worker_environment
from raster_upscale.image.geometry import resolve_target_geometry
from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.manifests.schema import ExternalWorkerSpec


def test_pisasr_availability_explains_missing_isolated_python(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.delenv("RASTER_UPSCALE_PISASR_PYTHON", raising=False)
    manifest = ManifestRepository().get("pisasr")
    available, reason = ExternalProcessAdapter().availability(
        manifest,
        RuntimeContext(device="cuda", dtype="fp16", run_directory=tmp_path),
    )
    assert available is False
    assert "RASTER_UPSCALE_PISASR_PYTHON" in reason


def test_worker_environment_excludes_tokens_and_allows_explicit_passthrough(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_environment = {
        "AWS_SECRET_ACCESS_KEY": "fake-aws-secret",
        "GITHUB_TOKEN": "fake-github-token",
        "HF_TOKEN": "fake-hf-token",
        "PYTHONPATH": "/tmp/should-not-reach-worker",
        "PROCESSOR_ARCHITECTURE": "AMD64",
        "PROCESSOR_ARCHITEW6432": "AMD64",
        "CUDA_VISIBLE_DEVICES": "7",
        "RASTER_UPSCALE_TEST_PASSTHROUGH": "explicit-value",
    }
    for name, value in fake_environment.items():
        monkeypatch.setenv(name, value)

    names = list(fake_environment)
    manifest = ManifestRepository().get("worker-reference")
    assert manifest.external_worker is not None
    inherited = _worker_environment(manifest.external_worker)
    assert inherited["PROCESSOR_ARCHITECTURE"] == "AMD64"
    assert inherited["PROCESSOR_ARCHITEW6432"] == "AMD64"
    source = tmp_path / "source.png"
    Image.new("RGB", (8, 8), (1, 2, 3)).save(source)

    def run(run_name: str, passthrough: list[str]) -> dict[str, object]:
        assert manifest.external_worker is not None
        worker = manifest.external_worker.model_copy(
            update={"environment_passthrough": passthrough}
        )
        configured = manifest.model_copy(
            update={"runtime": manifest.runtime.model_copy(update={"external_worker": worker})}
        )
        runtime = RuntimeContext(
            device="cpu",
            dtype="uint8",
            run_directory=tmp_path / run_name,
        )
        adapter = ExternalProcessAdapter()
        loaded = adapter.load(
            configured,
            runtime,
            ModelLoadRequest(seed=7, parameters={}),
        )
        result = adapter.infer(
            loaded,
            configured,
            runtime,
            InferenceRequest(
                input_path=source,
                output_path=runtime.run_directory / "artifacts" / "output.png",
                geometry=resolve_target_geometry(8, 8, scale=2),
                seed=7,
                parameters={"_report_environment": names},
            ),
        )
        return dict(result.metrics["reported_environment"])

    filtered = run("filtered", [])
    assert filtered["AWS_SECRET_ACCESS_KEY"] is None
    assert filtered["GITHUB_TOKEN"] is None
    assert filtered["HF_TOKEN"] is None
    assert filtered["PYTHONPATH"] is None
    assert filtered["PROCESSOR_ARCHITECTURE"] == "AMD64"
    # Windows may remove this special marker when a 64-bit child is created;
    # the direct environment assertion above proves the adapter inherited it.
    assert filtered["PROCESSOR_ARCHITEW6432"] in {"AMD64", None}
    assert filtered["RASTER_UPSCALE_TEST_PASSTHROUGH"] is None
    assert filtered["CUDA_VISIBLE_DEVICES"] == "7"

    explicit = run("explicit", ["RASTER_UPSCALE_TEST_PASSTHROUGH"])
    assert explicit["RASTER_UPSCALE_TEST_PASSTHROUGH"] == "explicit-value"
    assert explicit["HF_TOKEN"] is None


def test_worker_environment_passthrough_rejects_invalid_names() -> None:
    with pytest.raises(ValidationError, match="environment_passthrough"):
        ExternalWorkerSpec(environment_passthrough=["BAD=NAME"])


def test_worker_framework_caches_are_isolated_to_runtime_directory(
    tmp_path: Path,
) -> None:
    manifest = ManifestRepository().get("worker-reference")
    source = tmp_path / "source-cache.png"
    Image.new("RGB", (8, 8), (1, 2, 3)).save(source)
    cache = tmp_path / "isolated-runtime-cache"
    runtime = RuntimeContext(
        device="cpu",
        dtype="uint8",
        run_directory=tmp_path / "cache-run",
        cache_directory=cache,
    )
    adapter = ExternalProcessAdapter()
    loaded = adapter.load(manifest, runtime, ModelLoadRequest(seed=7, parameters={}))
    result = adapter.infer(
        loaded,
        manifest,
        runtime,
        InferenceRequest(
            input_path=source,
            output_path=runtime.run_directory / "artifacts" / "output.png",
            geometry=resolve_target_geometry(8, 8, scale=2),
            seed=7,
            parameters={
                "_report_environment": [
                    "RASTER_UPSCALE_RUNTIME_CACHE",
                    "CUDA_CACHE_PATH",
                    "TORCHINDUCTOR_CACHE_DIR",
                ]
            },
        ),
    )

    reported = result.metrics["reported_environment"]
    assert reported["RASTER_UPSCALE_RUNTIME_CACHE"] == str(cache.resolve())
    assert reported["CUDA_CACHE_PATH"] == str(cache.resolve() / "cuda")
    assert reported["TORCHINDUCTOR_CACHE_DIR"] == str(
        cache.resolve() / "torchinductor"
    )


def test_pickle_worker_requires_parent_verified_model_path(tmp_path: Path) -> None:
    manifest = ManifestRepository().get("pisasr")
    with pytest.raises(ValueError, match="--model-path is required"):
        ExternalProcessAdapter().load(
            manifest,
            RuntimeContext(device="cuda", dtype="fp16", run_directory=tmp_path),
            ModelLoadRequest(seed=7),
        )
