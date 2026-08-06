from pathlib import Path

from raster_upscale.benchmark.runner import BenchmarkRunner
from raster_upscale.corpus.generate import generate_smoke_corpus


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
