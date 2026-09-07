from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from raster_upscale.cli import app
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.measurement import CUDA_ALLOCATED_MEMORY_DEFINITION
from raster_upscale.measurement.collectors import cuda_allocated_memory_metric
from raster_upscale.measurement.runner import (
    RepeatedMeasurementError,
    run_repeated_measurement,
)
from raster_upscale.measurement.session import RepeatedMeasurementSessionRecord


def _one_case_corpus(tmp_path: Path) -> Path:
    _, manifest_path = generate_smoke_corpus(
        tmp_path / "corpus",
        seed=77,
        cases_per_family=1,
        include_technical=False,
    )
    return manifest_path


def test_cuda_memory_metric_reuses_the_shared_definition() -> None:
    metric = cuda_allocated_memory_metric(128)
    dumped = metric.model_dump(mode="json")
    dumped.pop("value_bytes")
    assert dumped == CUDA_ALLOCATED_MEMORY_DEFINITION.model_dump(mode="json")


def test_repeated_measurement_publishes_p50_only_with_identity(tmp_path: Path) -> None:
    manifest_path = _one_case_corpus(tmp_path)
    session, session_directory = run_repeated_measurement(
        corpus_manifest=manifest_path,
        model_id="lanczos",
        output_root=tmp_path / "measure",
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        warmup=0,
        repeats=3,
        case_ids=["clean-photo-01"],
    )

    assert session.status == "succeeded"
    assert (session_directory / "session.json").is_file()
    assert (session_directory / "machine-summary.json").is_file()
    assert (session_directory / "measurements" / "clean-photo-01.json").is_file()
    assert (session_directory / "outputs" / "clean-photo-01" / "output.png").is_file()
    assert not (session_directory / "scratch").exists()
    assert len(session.published_timings) == 1
    row = session.published_timings[0]
    assert row.case_id == "clean-photo-01"
    assert row.model_id == "lanczos"
    assert row.resolved_dtype == "uint8"
    assert row.warmup_count == 0
    assert row.measured_count == 3
    assert row.input_width >= 1
    assert row.output_width == row.input_width * 4
    assert row.warm_p50_seconds > 0
    assert row.warm_p95_seconds >= row.warm_p50_seconds
    payload = json.loads((session_directory / "machine-summary.json").read_text(encoding="utf-8"))
    assert "pareto" not in json.dumps(payload).lower()
    assert payload["published_timings"][0]["measured_count"] == 3
    stored = RepeatedMeasurementSessionRecord.model_validate(payload)
    assert stored.identity_sha256 == session.identity_sha256
    assert all("\\" not in item.measurement_path for item in stored.cases)


def test_repeated_measurement_resume_skips_completed_cases(tmp_path: Path) -> None:
    manifest_path = _one_case_corpus(tmp_path)
    first, session_directory = run_repeated_measurement(
        corpus_manifest=manifest_path,
        model_id="lanczos",
        output_root=tmp_path / "measure",
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        warmup=0,
        repeats=3,
        case_ids=["clean-photo-01"],
    )
    measurement = session_directory / "measurements" / "clean-photo-01.json"
    original = measurement.read_text(encoding="utf-8")
    second, resumed_directory = run_repeated_measurement(
        corpus_manifest=manifest_path,
        model_id="lanczos",
        output_root=tmp_path / "measure",
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        warmup=0,
        repeats=3,
        case_ids=["clean-photo-01"],
        resume_session=session_directory,
    )

    assert resumed_directory == session_directory
    assert second.identity_sha256 == first.identity_sha256
    assert measurement.read_text(encoding="utf-8") == original
    assert not (session_directory / "model-session-2").exists()


def test_repeated_measurement_resume_rejects_identity_drift(tmp_path: Path) -> None:
    manifest_path = _one_case_corpus(tmp_path)
    _, session_directory = run_repeated_measurement(
        corpus_manifest=manifest_path,
        model_id="lanczos",
        output_root=tmp_path / "measure",
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        warmup=0,
        repeats=3,
        case_ids=["clean-photo-01"],
    )

    with pytest.raises(ValueError, match="identity"):
        run_repeated_measurement(
            corpus_manifest=manifest_path,
            model_id="lanczos",
            output_root=tmp_path / "measure",
            device="cpu",
            dtype="uint8",
            seed=42,
            parameters={},
            warmup=1,
            repeats=3,
            case_ids=["clean-photo-01"],
            resume_session=session_directory,
        )


def test_repeated_measurement_requires_three_measured_samples(tmp_path: Path) -> None:
    manifest_path = _one_case_corpus(tmp_path)
    with pytest.raises(ValueError, match="at least 3"):
        run_repeated_measurement(
            corpus_manifest=manifest_path,
            model_id="lanczos",
            output_root=tmp_path / "measure",
            device="cpu",
            dtype="uint8",
            seed=42,
            parameters={},
            warmup=0,
            repeats=2,
            case_ids=["clean-photo-01"],
        )


def test_benchmark_measure_cli_emits_machine_envelope(tmp_path: Path) -> None:
    manifest_path = _one_case_corpus(tmp_path)
    result = CliRunner().invoke(
        app,
        [
            "benchmark",
            "measure",
            "--corpus",
            str(manifest_path),
            "--model",
            "lanczos",
            "--device",
            "cpu",
            "--dtype",
            "uint8",
            "--output-root",
            str(tmp_path / "measure"),
            "--case",
            "clean-photo-01",
            "--warmup",
            "0",
            "--repeats",
            "3",
            "--json",
        ],
        prog_name="raster-upscale",
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["command"] == "benchmark.measure"
    assert payload["status"] == "succeeded"
    assert payload["result"]["published_timings"][0]["measured_count"] == 3
    assert payload["result"]["published_timings"][0]["model_id"] == "lanczos"
    assert "pareto" not in result.stdout.lower()


def test_repeated_measurement_unknown_case_is_configuration_error(tmp_path: Path) -> None:
    manifest_path = _one_case_corpus(tmp_path)
    with pytest.raises(ValueError, match="Unknown corpus case"):
        run_repeated_measurement(
            corpus_manifest=manifest_path,
            model_id="lanczos",
            output_root=tmp_path / "measure",
            device="cpu",
            dtype="uint8",
            seed=42,
            parameters={},
            warmup=0,
            repeats=3,
            case_ids=["missing-case"],
        )


def test_measurement_scratch_stays_inside_the_worker_run_directory(tmp_path: Path) -> None:
    from raster_upscale.adapters.external import _require_run_artifact

    case_directory = tmp_path / "outputs" / "clean-photo-01"
    confined = case_directory / "scratch" / "warmup-0.png"
    confined.parent.mkdir(parents=True)
    confined.write_bytes(b"png")
    _require_run_artifact(confined, case_directory)

    escaped = tmp_path / "scratch" / "clean-photo-01" / "warmup-0.png"
    escaped.parent.mkdir(parents=True)
    escaped.write_bytes(b"png")
    with pytest.raises(ValueError, match="escapes the run directory"):
        _require_run_artifact(escaped, case_directory)


def test_repeated_measurement_error_exposes_session_directory() -> None:
    error = RepeatedMeasurementError("boom", Path("benchmarks/demo"))
    assert error.session_directory == Path("benchmarks/demo")
