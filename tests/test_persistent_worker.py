import json
import subprocess
import sys
from pathlib import Path

from raster_upscale.benchmark.runner import BenchmarkRunner
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.workers.protocol import (
    PersistentCommand,
    WorkerStatus,
    decode_persistent_event,
    encode_persistent_message,
    read_response,
)


def test_persistent_worker_reuses_one_process_across_benchmark(tmp_path: Path) -> None:
    _, manifest_path = generate_smoke_corpus(
        tmp_path / "corpus",
        seed=123,
        cases_per_family=1,
    )

    session, session_directory = BenchmarkRunner().run(
        corpus_manifest=manifest_path,
        model_id="worker-reference-persistent",
        output_root=tmp_path / "benchmarks",
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        limit=2,
    )

    assert len(session.results) == 2
    assert session.model_session["reuse_count"] == 2
    assert session.hardware_receipt is not None
    assert session.hardware_receipt.scope == "execution"
    assert session.hardware_receipt.backend_family == "cpu"
    assert session.model_session["unload_seconds"] >= 0

    runs = []
    for result in session.results:
        run_directory = session_directory / str(result.run_directory)
        from raster_upscale.runs.schema import RunRecord

        record = RunRecord.model_validate_json(
            (run_directory / "run.json").read_text(encoding="utf-8")
        )
        runs.append(record)
        assert record.adapter_metrics["model_load_count"] == 1
        assert record.adapter_metrics["worker_mode"] == "persistent"
        assert record.adapter_metrics["worker_protocol_version"] == 2
        assert (run_directory / record.artifacts["worker_request"]).is_file()
        assert (run_directory / record.artifacts["worker_response"]).is_file()

    assert runs[0].adapter_metrics["worker_pid"] == runs[1].adapter_metrics["worker_pid"]
    assert [record.adapter_metrics["persistent_request_index"] for record in runs] == [1, 2]
    assert [record.adapter_metrics["model_session_use_index"] for record in runs] == [1, 2]

    first_request = json.loads(
        (
            session_directory
            / str(session.results[0].run_directory)
            / "worker"
            / "request.json"
        ).read_text(encoding="utf-8")
    )
    second_stdout = (
        session_directory
        / str(session.results[1].run_directory)
        / "worker"
        / "stdout.txt"
    ).read_text(encoding="utf-8")
    assert first_request["request_id"] not in second_stdout


def test_persistent_worker_survives_malformed_request(tmp_path: Path) -> None:
    process = subprocess.Popen(
        [sys.executable, "-m", "raster_upscale.workers.reference_persistent"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    assert process.stdin is not None
    assert process.stdout is not None

    def send(command: PersistentCommand) -> None:
        process.stdin.write(encode_persistent_message(command) + "\n")
        process.stdin.flush()

    try:
        send(
            PersistentCommand(
                event="load",
                model_id="worker-reference-persistent",
                session_directory=str(tmp_path),
                device="cpu",
                dtype="uint8",
                manifest=ManifestRepository()
                .get("worker-reference-persistent")
                .model_dump(mode="json"),
            )
        )
        assert decode_persistent_event(process.stdout.readline()).event == "ready"

        request_path = tmp_path / "malformed-request.json"
        response_path = tmp_path / "response.json"
        request_path.write_text("{truncated", encoding="utf-8")
        send(
            PersistentCommand(
                event="run",
                request_id="malformed-1",
                request_path=str(request_path),
                response_path=str(response_path),
            )
        )

        completed = decode_persistent_event(process.stdout.readline())
        assert completed.event == "completed"
        assert completed.request_id == "malformed-1"
        assert completed.status is WorkerStatus.FAILED
        response = read_response(response_path)
        assert response.request_id == "malformed-1"
        assert response.status is WorkerStatus.FAILED

        send(PersistentCommand(event="shutdown"))
        assert decode_persistent_event(process.stdout.readline()).event == "stopped"
        assert process.wait(timeout=5) == 0
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=5)
