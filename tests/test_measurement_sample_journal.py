from __future__ import annotations

import json
import selectors
import subprocess
import sys
from pathlib import Path

import pytest

from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.jobs.cancellation import JobInterrupted
from raster_upscale.measurement import runner
from raster_upscale.measurement.sample_journal import SampleJournal
from raster_upscale.measurement.schema import PerformanceSampleRecord


def _corpus(path: Path) -> Path:
    return generate_smoke_corpus(path, seed=77, cases_per_family=1, include_technical=False)[1]


def test_sample_journal_preserves_raw_mlx_metrics_separately(tmp_path: Path) -> None:
    path = tmp_path / "sample.json"
    journal = SampleJournal(path, {"case_id": "known"})
    sample = PerformanceSampleRecord(
        phase="first",
        index=0,
        infer_seconds=0.5,
        output_sha256="a" * 64,
        allocated_memory_bytes=None,
    )
    metrics = {"mlx_active_memory_mb": 12.0, "mlx_peak_memory_mb": 18.0, "mlx_cache_memory_mb": 3.0}
    journal.append(sample, metrics)
    saved = json.loads(path.read_text())
    assert saved["status"] == "running"
    assert saved["samples"][0]["adapter_metrics"] == metrics
    assert saved["samples"][0]["sample"]["allocated_memory_bytes"] is None
    assert saved["samples"][0]["recorded_at_utc"]
    with pytest.raises(FileExistsError, match="already exists"):
        SampleJournal(path, {"case_id": "other"})


def test_measurement_killed_mid_case_keeps_completed_samples_without_an_aggregate(
    tmp_path: Path,
) -> None:
    corpus = _corpus(tmp_path / "corpus")
    output = tmp_path / "measure"
    code = """
import sys, time
from pathlib import Path
from raster_upscale.measurement import runner
original = runner._time_inference
count = 0
def blocked(**kwargs):
    global count
    if count == 2:
        print('blocked-after-two-samples', flush=True)
        time.sleep(60)
    result = original(**kwargs)
    count += 1
    return result
runner._time_inference = blocked
runner.run_repeated_measurement(corpus_manifest=Path(sys.argv[1]), model_id='lanczos',
    output_root=Path(sys.argv[2]), device='cpu', dtype='uint8', seed=42, parameters={},
    warmup=1, repeats=3, case_ids=['clean-photo-01'])
"""
    process = subprocess.Popen(
        [sys.executable, "-u", "-c", code, str(corpus), str(output)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert process.stdout is not None
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            assert selector.select(timeout=20), "measurement did not reach the controlled stop"
            line = process.stdout.readline().strip()
            assert line == "blocked-after-two-samples", (
                process.stderr.read() if process.poll() is not None else line
            )
        (journal_path,) = output.glob("*/model-session/sample-journals/clean-photo-01.json")
        before = journal_path.read_bytes()
        journal = json.loads(before)
        assert journal["status"] == "running"
        assert journal["identity"]["expected_samples"] == 5
        assert journal["identity"]["source_identity_sha256"]
        assert [row["sample"]["phase"] for row in journal["samples"]] == ["first", "warmup"]
        assert all(row["sample"]["infer_seconds"] > 0 for row in journal["samples"])
        process.kill()
        process.wait(timeout=5)
        assert journal_path.read_bytes() == before
        assert not list(output.glob("*/measurements/*.json"))
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)


def test_interruption_and_explicit_resume_keep_separate_sample_attempts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    corpus = _corpus(tmp_path / "corpus")
    original = runner._time_inference
    count = 0

    def interrupted(**kwargs: object) -> PerformanceSampleRecord:
        nonlocal count
        if count == 2:
            raise JobInterrupted("controlled interruption")
        count += 1
        return original(**kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(runner, "_time_inference", interrupted)
    arguments = dict(
        corpus_manifest=corpus,
        model_id="lanczos",
        output_root=tmp_path / "measure",
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        warmup=1,
        repeats=3,
        case_ids=["clean-photo-01"],
    )
    with pytest.raises(JobInterrupted, match="controlled interruption"):
        runner.run_repeated_measurement(**arguments)  # type: ignore[arg-type]
    (first_path,) = (tmp_path / "measure").glob(
        "*/model-session/sample-journals/clean-photo-01.json"
    )
    first_bytes = first_path.read_bytes()
    first = json.loads(first_bytes)
    assert first["status"] == "interrupted"
    assert len(first["samples"]) == 2
    monkeypatch.setattr(runner, "_time_inference", original)
    session_directory = first_path.parents[2]
    session, _ = runner.run_repeated_measurement(**arguments, resume_session=session_directory)  # type: ignore[arg-type]
    assert session.status == "succeeded"
    second_path = session_directory / "model-session-2/sample-journals/clean-photo-01.json"
    second = json.loads(second_path.read_text())
    assert second["status"] == "complete"
    assert len(second["samples"]) == 5
    assert first_path.read_bytes() == first_bytes
