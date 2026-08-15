import json
from pathlib import Path
from unittest.mock import patch

import pytest

from raster_upscale.benchmark.runner import BenchmarkRunner
from raster_upscale.benchmark.schema import CaseBenchmarkStatus
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.image.io import sha256_file
from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted
from raster_upscale.jobs.fingerprint import build_job_fingerprint
from raster_upscale.jobs.journal import load_job_journal
from raster_upscale.jobs.schema import JobState
from raster_upscale.planning import build_benchmark_plan
from raster_upscale.runs.schema import RunStatus


def test_batch_benchmark_creates_aggregate_report(tmp_path: Path) -> None:
    _, manifest_path = generate_smoke_corpus(
        tmp_path / "corpus",
        seed=55,
        cases_per_family=1,
    )

    session, session_directory = BenchmarkRunner().run(
        corpus_manifest=manifest_path,
        model_id="lanczos",
        output_root=tmp_path / "benchmarks",
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        limit=2,
    )

    assert len(session.results) == 2
    assert all(result.status is CaseBenchmarkStatus.SUCCEEDED for result in session.results)
    assert session.requested_dtype == "uint8"
    assert session.actual_dtype == "uint8"
    assert session.precision_status == "verified"
    assert session.schema_version == 5
    assert session.runtime_cache.status == "disabled"
    assert (session_directory / "session.json").is_file()
    assert (session_directory / "summary.json").is_file()
    assert (session_directory / "results.csv").is_file()
    assert (session_directory / "report.html").is_file()
    stored_session = json.loads(
        (session_directory / "session.json").read_text(encoding="utf-8")
    )
    assert all("\\" not in result["run_directory"] for result in stored_session["results"])
    summary = json.loads((session_directory / "summary.json").read_text(encoding="utf-8"))
    assert summary["metric_registry"]["profile"]["id"] == "benchmark-core-v1"
    assert summary["observed_metric_registry"]["definitions"]
    assert summary["raw_results_source"] == "session.json"
    assert summary["overall"]["total_seconds"]["confidence_interval"] is not None
    first_run_directory = session_directory / session.results[0].run_directory
    assert (first_run_directory / "artifacts/rois/detail-a-output.png").is_file()
    first_run = (first_run_directory / "run.json").read_text(encoding="utf-8")
    assert '"roi_metrics"' in first_run
    run_report = (first_run_directory / "report.html").read_text(encoding="utf-8")
    assert "Fixed regions of interest" in run_report

    report = (session_directory / "report.html").read_text(encoding="utf-8")
    assert "Family summary" in report
    assert "clean-photo" in report
    assert "Fixed regions of interest" in report


def test_batch_benchmark_reports_load_cases_and_report_progress(tmp_path: Path) -> None:
    _, manifest_path = generate_smoke_corpus(
        tmp_path / "corpus-progress",
        seed=551,
        cases_per_family=1,
        include_technical=False,
    )
    updates = []

    session, _ = BenchmarkRunner().run(
        corpus_manifest=manifest_path,
        model_id="lanczos",
        output_root=tmp_path / "benchmarks-progress",
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        limit=1,
        progress=updates.append,
    )

    phases = [update.phase for update in updates]
    assert phases[0] == "model-load"
    assert "cases" in phases
    assert phases[-1] == "report"
    case_updates = [update for update in updates if update.phase == "cases"]
    assert case_updates[0].current == 0
    assert case_updates[-1].current == len(session.results) == 1
    assert case_updates[-1].event == "phase-completed"


def test_benchmark_interruption_preserves_verified_case_and_closes_session(
    tmp_path: Path,
) -> None:
    _, manifest_path = generate_smoke_corpus(
        tmp_path / "corpus-interrupt",
        seed=552,
        cases_per_family=1,
        include_technical=False,
    )
    output_root = tmp_path / "benchmarks-interrupt"
    plan = build_benchmark_plan(
        corpus_manifest=manifest_path,
        model_id="lanczos",
        output_root=output_root,
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        model_path=None,
        families=None,
        case_ids=None,
        limit=2,
        continue_on_error=True,
    )
    cancellation = CancellationToken()

    def cancel_after_first_case(update) -> None:
        if update.phase == "cases" and update.current == 1:
            cancellation.cancel("stop after first case", source="test")

    with pytest.raises(JobInterrupted, match="stop after first case") as raised:
        BenchmarkRunner().run(
            corpus_manifest=manifest_path,
            model_id="lanczos",
            output_root=output_root,
            device="cpu",
            dtype="uint8",
            seed=42,
            parameters={},
            limit=2,
            preflight_plan_hash=plan.plan_hash,
            job_fingerprint=build_job_fingerprint(plan),
            progress=cancel_after_first_case,
            cancellation=cancellation,
        )

    session_directory = Path(raised.value.details["session_directory"])
    session = json.loads((session_directory / "session.json").read_text(encoding="utf-8"))
    journal = load_job_journal(session_directory / "job.json")
    assert journal.state is JobState.INTERRUPTED
    assert journal.transitions[-1].details["succeeded"] == 1
    assert len(session["results"]) == 1
    assert session["results"][0]["status"] == "succeeded"
    assert session["completed_at"] is None
    assert session["model_session"]["unload_seconds"] >= 0


def test_benchmark_resume_reuses_only_verified_successes(tmp_path: Path) -> None:
    manifest_path, output_root, plan = _interrupted_benchmark(tmp_path, "resume")
    session_directory = next(output_root.iterdir())
    interrupted = json.loads((session_directory / "session.json").read_text(encoding="utf-8"))
    first_run_directory = interrupted["results"][0]["run_directory"]

    session, resumed_directory = BenchmarkRunner().run(
        corpus_manifest=manifest_path,
        model_id="lanczos",
        output_root=output_root,
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        limit=2,
        preflight_plan_hash=plan.plan_hash,
        job_fingerprint=build_job_fingerprint(plan),
        resume_session=session_directory,
    )

    assert resumed_directory == session_directory
    assert len(session.results) == 2
    assert all(result.status is CaseBenchmarkStatus.SUCCEEDED for result in session.results)
    assert session.results[0].run_directory == first_run_directory
    journal = load_job_journal(session_directory / "job.json")
    assert [attempt.state for attempt in journal.attempts] == [
        JobState.INTERRUPTED,
        JobState.SUCCEEDED,
    ]
    assert len(session.model_session["history"]) == 1
    assert "history" not in session.model_session["history"][0]


def test_benchmark_resume_invalidates_success_when_output_hash_changed(
    tmp_path: Path,
) -> None:
    manifest_path, output_root, plan = _interrupted_benchmark(tmp_path, "hash")
    session_directory = next(output_root.iterdir())
    interrupted = json.loads((session_directory / "session.json").read_text(encoding="utf-8"))
    first_result = interrupted["results"][0]
    first_run_directory = first_result["run_directory"]
    run_directory = session_directory / first_run_directory
    run_record = json.loads((run_directory / "run.json").read_text(encoding="utf-8"))
    output_path = run_directory / run_record["artifacts"]["output"]
    output_path.write_bytes(output_path.read_bytes() + b"changed")

    session, _ = BenchmarkRunner().run(
        corpus_manifest=manifest_path,
        model_id="lanczos",
        output_root=output_root,
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        limit=2,
        preflight_plan_hash=plan.plan_hash,
        job_fingerprint=build_job_fingerprint(plan),
        resume_session=session_directory,
    )

    assert len(session.results) == 2
    assert session.results[0].run_directory != first_run_directory
    attempts = session.model_session["case_attempts"][first_result["case_id"]]
    assert [attempt["status"] for attempt in attempts] == [
        "succeeded",
        "invalidated",
        "succeeded",
    ]
    assert "SHA-256 differs" in attempts[1]["error"]


def test_benchmark_resume_after_cases_finalizes_without_reloading_model(
    tmp_path: Path,
) -> None:
    _, manifest_path = generate_smoke_corpus(
        tmp_path / "corpus-report-resume",
        seed=554,
        cases_per_family=1,
        include_technical=False,
    )
    output_root = tmp_path / "benchmarks-report-resume"
    plan = build_benchmark_plan(
        corpus_manifest=manifest_path,
        model_id="lanczos",
        output_root=output_root,
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        model_path=None,
        families=None,
        case_ids=None,
        limit=1,
        continue_on_error=True,
    )
    cancellation = CancellationToken()

    def cancel_before_report(update) -> None:
        if update.phase == "report" and update.event == "phase-started":
            cancellation.cancel("stop before report", source="test")

    with pytest.raises(JobInterrupted) as raised:
        BenchmarkRunner().run(
            corpus_manifest=manifest_path,
            model_id="lanczos",
            output_root=output_root,
            device="cpu",
            dtype="uint8",
            seed=42,
            parameters={},
            limit=1,
            preflight_plan_hash=plan.plan_hash,
            job_fingerprint=build_job_fingerprint(plan),
            progress=cancel_before_report,
            cancellation=cancellation,
        )
    session_directory = Path(raised.value.details["session_directory"])
    runner = BenchmarkRunner()

    with patch.object(
        runner.orchestrator,
        "open_session",
        side_effect=AssertionError("model must not reload"),
    ):
        session, _ = runner.run(
            corpus_manifest=manifest_path,
            model_id="lanczos",
            output_root=output_root,
            device="cpu",
            dtype="uint8",
            seed=42,
            parameters={},
            limit=1,
            preflight_plan_hash=plan.plan_hash,
            job_fingerprint=build_job_fingerprint(plan),
            resume_session=session_directory,
        )

    assert session.completed_at is not None
    assert load_job_journal(session_directory / "job.json").state is JobState.SUCCEEDED


def test_benchmark_resume_refuses_a_different_fingerprint(tmp_path: Path) -> None:
    manifest_path, output_root, plan = _interrupted_benchmark(tmp_path, "fingerprint")
    session_directory = next(output_root.iterdir())
    journal_before = load_job_journal(session_directory / "job.json")
    different_plan = build_benchmark_plan(
        corpus_manifest=manifest_path,
        model_id="lanczos",
        output_root=output_root,
        device="cpu",
        dtype="uint8",
        seed=43,
        parameters={},
        model_path=None,
        families=None,
        case_ids=None,
        limit=2,
        continue_on_error=True,
    )

    with pytest.raises(ValueError, match="fingerprint differs"):
        BenchmarkRunner().run(
            corpus_manifest=manifest_path,
            model_id="lanczos",
            output_root=output_root,
            device="cpu",
            dtype="uint8",
            seed=43,
            parameters={},
            limit=2,
            preflight_plan_hash=different_plan.plan_hash,
            job_fingerprint=build_job_fingerprint(different_plan),
            resume_session=session_directory,
        )

    journal_after = load_job_journal(session_directory / "job.json")
    assert journal_after.revision == journal_before.revision
    assert journal_after.state is JobState.INTERRUPTED


def test_benchmark_retry_preserves_failed_attempt_then_succeeds(tmp_path: Path) -> None:
    _, manifest_path = generate_smoke_corpus(
        tmp_path / "corpus-retry",
        seed=553,
        cases_per_family=1,
        include_technical=False,
    )
    output_root = tmp_path / "benchmarks-retry"
    plan = build_benchmark_plan(
        corpus_manifest=manifest_path,
        model_id="lanczos",
        output_root=output_root,
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        model_path=None,
        families=None,
        case_ids=None,
        limit=1,
        continue_on_error=True,
    )
    from raster_upscale.benchmark.runner import attach_roi_artifacts as real_attach

    calls = 0

    def fail_once(*args, **kwargs) -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise ValueError("transient ROI failure")
        real_attach(*args, **kwargs)

    with patch(
        "raster_upscale.benchmark.runner.attach_roi_artifacts",
        side_effect=fail_once,
    ):
        session, session_directory = BenchmarkRunner().run(
            corpus_manifest=manifest_path,
            model_id="lanczos",
            output_root=output_root,
            device="cpu",
            dtype="uint8",
            seed=42,
            parameters={},
            limit=1,
            preflight_plan_hash=plan.plan_hash,
            job_fingerprint=build_job_fingerprint(plan),
            retry=1,
        )

    assert session.results[0].status is CaseBenchmarkStatus.SUCCEEDED
    attempts = session.model_session["case_attempts"][session.results[0].case_id]
    assert [attempt["status"] for attempt in attempts] == ["failed", "succeeded"]
    journal = load_job_journal(session_directory / "job.json")
    assert [attempt.state for attempt in journal.attempts] == [
        JobState.PARTIAL,
        JobState.SUCCEEDED,
    ]
    fresh, fresh_directory = BenchmarkRunner().run(
        corpus_manifest=manifest_path,
        model_id="lanczos",
        output_root=tmp_path / "benchmarks-retry-fresh",
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        limit=1,
    )
    assert session.results[0].quality_metrics == fresh.results[0].quality_metrics
    resumed_run = session_directory / session.results[0].run_directory
    fresh_run = fresh_directory / fresh.results[0].run_directory
    resumed_record = json.loads((resumed_run / "run.json").read_text(encoding="utf-8"))
    fresh_record = json.loads((fresh_run / "run.json").read_text(encoding="utf-8"))
    assert sha256_file(resumed_run / resumed_record["artifacts"]["output"]) == sha256_file(
        fresh_run / fresh_record["artifacts"]["output"]
    )


def _interrupted_benchmark(
    tmp_path: Path,
    suffix: str,
) -> tuple[Path, Path, object]:
    _, manifest_path = generate_smoke_corpus(
        tmp_path / f"corpus-{suffix}",
        seed=552,
        cases_per_family=1,
        include_technical=False,
    )
    output_root = tmp_path / f"benchmarks-{suffix}"
    plan = build_benchmark_plan(
        corpus_manifest=manifest_path,
        model_id="lanczos",
        output_root=output_root,
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        model_path=None,
        families=None,
        case_ids=None,
        limit=2,
        continue_on_error=True,
    )
    cancellation = CancellationToken()

    def cancel_after_first_case(update) -> None:
        if update.phase == "cases" and update.current == 1:
            cancellation.cancel("stop after first case", source="test")

    with pytest.raises(JobInterrupted):
        BenchmarkRunner().run(
            corpus_manifest=manifest_path,
            model_id="lanczos",
            output_root=output_root,
            device="cpu",
            dtype="uint8",
            seed=42,
            parameters={},
            limit=2,
            preflight_plan_hash=plan.plan_hash,
            job_fingerprint=build_job_fingerprint(plan),
            progress=cancel_after_first_case,
            cancellation=cancellation,
        )
    return manifest_path, output_root, plan


def test_batch_benchmark_can_select_exact_case_ids(tmp_path: Path) -> None:
    corpus, manifest_path = generate_smoke_corpus(
        tmp_path / "corpus-cases",
        seed=56,
        cases_per_family=1,
    )
    selected_case = corpus.cases[-1]

    session, _ = BenchmarkRunner().run(
        corpus_manifest=manifest_path,
        model_id="lanczos",
        output_root=tmp_path / "benchmarks-cases",
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        case_ids=[selected_case.id],
    )

    assert session.selected_cases == [selected_case.id]
    assert [result.case_id for result in session.results] == [selected_case.id]


def test_batch_benchmark_rejects_unknown_case_ids(tmp_path: Path) -> None:
    _, manifest_path = generate_smoke_corpus(
        tmp_path / "corpus-missing-case",
        seed=57,
        cases_per_family=1,
    )

    with pytest.raises(ValueError, match="Unknown corpus case"):
        BenchmarkRunner().run(
            corpus_manifest=manifest_path,
            model_id="lanczos",
            output_root=tmp_path / "benchmarks-missing-case",
            device="cpu",
            dtype="uint8",
            seed=42,
            parameters={},
            case_ids=["does-not-exist"],
        )


def test_post_inference_failure_marks_run_and_case_failed(tmp_path: Path) -> None:
    _, manifest_path = generate_smoke_corpus(
        tmp_path / "corpus-post-fail",
        seed=58,
        cases_per_family=1,
        include_technical=False,
    )

    with patch(
        "raster_upscale.benchmark.runner.attach_roi_artifacts",
        side_effect=ValueError("roi boom"),
    ):
        session, session_directory = BenchmarkRunner().run(
            corpus_manifest=manifest_path,
            model_id="lanczos",
            output_root=tmp_path / "benchmarks-post-fail",
            device="cpu",
            dtype="uint8",
            seed=42,
            parameters={},
            limit=1,
            continue_on_error=True,
        )

    assert len(session.results) == 1
    result = session.results[0]
    assert result.status is CaseBenchmarkStatus.FAILED
    assert result.run_directory is not None
    assert "roi boom" in (result.error or "")

    run_path = session_directory / result.run_directory / "run.json"
    run_payload = json.loads(run_path.read_text(encoding="utf-8"))
    assert run_payload["status"] == RunStatus.FAILED.value
    assert run_payload["error"]["message"] == "roi boom"
    assert run_payload["output"] is not None
