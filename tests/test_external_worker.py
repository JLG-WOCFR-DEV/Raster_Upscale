from pathlib import Path

import pytest
from PIL import Image

from raster_upscale.adapters import external as external_module
from raster_upscale.adapters.base import InferenceRequest, ModelLoadRequest, RuntimeContext
from raster_upscale.adapters.external import (
    ExternalProcessAdapter,
    PersistentWorkerSession,
    PersistentWorkerState,
    WorkerExecutionError,
    WorkerProtocolError,
)
from raster_upscale.image.geometry import resolve_target_geometry
from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.runs.orchestrator import RunOrchestrator
from raster_upscale.workers.protocol import PersistentEvent, WorkerStatus


def test_external_worker_protocol_runs_in_subprocess(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    Image.new("RGB", (24, 16), (100, 120, 140)).save(source)

    record, run_directory = RunOrchestrator().run(
        model_id="worker-reference",
        source_path=source,
        output_root=tmp_path / "runs",
        scale=2,
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=7,
        parameters={},
    )

    assert record.adapter_metrics["worker_protocol_version"] == 1
    assert record.adapter_metrics["protocol_fixture"] is True
    assert (run_directory / record.artifacts["worker_request"]).is_file()
    assert (run_directory / record.artifacts["worker_response"]).is_file()
    assert (run_directory / record.artifacts["worker_stdout"]).is_file()
    assert (run_directory / record.artifacts["worker_stderr"]).is_file()


def _open_reference_worker(
    tmp_path: Path,
) -> tuple[ExternalProcessAdapter, PersistentWorkerSession, object, RuntimeContext]:
    manifest = ManifestRepository().get("worker-reference-persistent")
    runtime = RuntimeContext(
        device="cpu",
        dtype="uint8",
        run_directory=tmp_path / "run",
    )
    adapter = ExternalProcessAdapter()
    loaded = adapter.load(
        manifest,
        runtime,
        ModelLoadRequest(seed=7, parameters={}),
    )
    assert isinstance(loaded, PersistentWorkerSession)
    return adapter, loaded, manifest, runtime


def _inference_request(runtime: RuntimeContext, source: Path) -> InferenceRequest:
    return InferenceRequest(
        input_path=source,
        output_path=runtime.run_directory / "artifacts" / "output.png",
        geometry=resolve_target_geometry(8, 8, scale=2),
        seed=7,
        parameters={},
    )


def test_persistent_timeout_poisons_and_terminates_session(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter, loaded, manifest, runtime = _open_reference_worker(tmp_path)
    source = tmp_path / "source.png"
    Image.new("RGB", (8, 8), (1, 2, 3)).save(source)

    def timeout(*args, **kwargs):
        raise TimeoutError("synthetic request timeout")

    original_wait_for_event = external_module._wait_for_event
    monkeypatch.setattr("raster_upscale.adapters.external._wait_for_event", timeout)
    with pytest.raises(TimeoutError, match="synthetic request timeout"):
        adapter.infer(loaded, manifest, runtime, _inference_request(runtime, source))

    assert loaded.state is PersistentWorkerState.POISONED
    assert loaded.process.poll() is not None
    assert loaded.poison_reason and "synthetic request timeout" in loaded.poison_reason
    assert (runtime.run_directory / "worker" / "stdout.txt").is_file()
    assert (runtime.run_directory / "worker" / "stderr.txt").is_file()
    with pytest.raises(RuntimeError, match="session is poisoned"):
        adapter.infer(loaded, manifest, runtime, _inference_request(runtime, source))

    adapter.unload(loaded)
    assert loaded.state is PersistentWorkerState.CLOSED

    # Restart is deliberate: a new load creates a new process; the poisoned process is
    # never revived or reused implicitly.
    monkeypatch.setattr(
        "raster_upscale.adapters.external._wait_for_event",
        original_wait_for_event,
    )
    replacement = adapter.load(
        manifest,
        runtime,
        ModelLoadRequest(seed=7, parameters={}),
    )
    assert isinstance(replacement, PersistentWorkerSession)
    try:
        assert replacement.state is PersistentWorkerState.HEALTHY
        assert replacement.process.pid != loaded.process.pid
        result = adapter.infer(
            replacement,
            manifest,
            runtime,
            _inference_request(runtime, source),
        )
        assert result.output_path.is_file()
    finally:
        adapter.unload(replacement)


def test_request_failure_keeps_persistent_session_healthy(tmp_path: Path) -> None:
    adapter, loaded, manifest, runtime = _open_reference_worker(tmp_path)
    missing_source = tmp_path / "missing.png"

    try:
        with pytest.raises(WorkerExecutionError, match="External worker failed"):
            adapter.infer(
                loaded,
                manifest,
                runtime,
                _inference_request(runtime, missing_source),
            )
        assert loaded.state is PersistentWorkerState.HEALTHY

        source = tmp_path / "source.png"
        Image.new("RGB", (8, 8), (1, 2, 3)).save(source)
        result = adapter.infer(
            loaded,
            manifest,
            runtime,
            _inference_request(runtime, source),
        )
        assert result.output_path.is_file()
        assert loaded.state is PersistentWorkerState.HEALTHY
    finally:
        adapter.unload(loaded)


def test_protocol_mismatch_poisons_persistent_session(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter, loaded, manifest, runtime = _open_reference_worker(tmp_path)
    source = tmp_path / "source.png"
    Image.new("RGB", (8, 8), (1, 2, 3)).save(source)

    def completed(*args, request_id=None, **kwargs) -> PersistentEvent:
        return PersistentEvent(
            event="completed",
            request_id=request_id,
            status=WorkerStatus.SUCCEEDED,
        )

    def mismatch(*args, **kwargs):
        raise WorkerProtocolError("synthetic protocol mismatch")

    monkeypatch.setattr("raster_upscale.adapters.external._wait_for_event", completed)
    monkeypatch.setattr(
        "raster_upscale.adapters.external._read_and_validate_response",
        mismatch,
    )
    with pytest.raises(WorkerProtocolError, match="synthetic protocol mismatch"):
        adapter.infer(loaded, manifest, runtime, _inference_request(runtime, source))

    assert loaded.state is PersistentWorkerState.POISONED
    assert loaded.process.poll() is not None
    adapter.unload(loaded)
    assert loaded.state is PersistentWorkerState.CLOSED


def test_process_exit_poisons_persistent_session(tmp_path: Path) -> None:
    adapter, loaded, manifest, runtime = _open_reference_worker(tmp_path)
    source = tmp_path / "source.png"
    Image.new("RGB", (8, 8), (1, 2, 3)).save(source)
    loaded.process.terminate()
    loaded.process.wait(timeout=5)

    with pytest.raises(WorkerProtocolError, match="exited with code"):
        adapter.infer(loaded, manifest, runtime, _inference_request(runtime, source))

    assert loaded.state is PersistentWorkerState.POISONED
    adapter.unload(loaded)
    assert loaded.state is PersistentWorkerState.CLOSED
