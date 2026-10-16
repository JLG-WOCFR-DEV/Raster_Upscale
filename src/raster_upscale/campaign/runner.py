"""Execute campaign benchmarks and/or judges."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from raster_upscale.benchmark.runner import (
    BenchmarkRunner,
    validate_reusable_benchmark_session,
)
from raster_upscale.benchmark.schema import CaseBenchmarkStatus
from raster_upscale.campaign.io import CampaignError, load_campaign, resolve_campaign_path
from raster_upscale.campaign.judge_runner import run_judges
from raster_upscale.campaign.schema import CampaignBenchmark, CampaignManifest
from raster_upscale.image.io import sha256_file
from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted
from raster_upscale.jobs.fingerprint import build_job_fingerprint
from raster_upscale.jobs.journal import JobJournalError, load_job_journal
from raster_upscale.jobs.schema import RETRYABLE_JOB_STATES, JobState
from raster_upscale.planning import build_benchmark_plan
from raster_upscale.progress import ProgressCallback, ProgressTracker
from raster_upscale.runs.orchestrator import RunExecutionError
from raster_upscale.storage import write_json_atomic

_CAMPAIGN_RUN_HONEST = {None, "campaign-run-honest"}
_TWO_SESSION_REINJECT = "two-session-reinject"


def assert_campaign_run_execute_via(bench: CampaignBenchmark) -> None:
    """Refuse arms that would lie if executed as a single campaign session."""

    execute_via = bench.parameters.get("execute_via")
    if execute_via in _CAMPAIGN_RUN_HONEST:
        return
    if execute_via == _TWO_SESSION_REINJECT:
        raise CampaignError(
            f"Benchmark {bench.id} is a two-session reinject arm; "
            "campaign run would target the corpus reference in one pass"
        )
    raise CampaignError(f"Unknown execute_via for {bench.id}: {execute_via!r}")


def _latest_session(output_root: Path) -> Path | None:
    if not output_root.is_dir():
        return None
    candidates = [
        path
        for path in output_root.iterdir()
        if path.is_dir() and (path / "session.json").is_file()
    ]
    if not candidates:
        return None
    return sorted(candidates, key=lambda p: p.name)[-1]


def run_campaign_benchmarks(
    campaign_path: Path,
    *,
    only: list[str] | None = None,
    continue_on_error: bool = True,
    benchmark_plan_hashes: dict[str, str] | None = None,
    progress: ProgressCallback | None = None,
    operation_id: str | None = None,
    cancellation: CancellationToken | None = None,
    resume_benchmarks: dict[str, Any] | None = None,
    rerun_failed: bool = False,
    retry: int = 0,
) -> dict[str, Any]:
    """Run configured benchmarks; return session paths per benchmark id."""
    campaign_path = campaign_path.resolve()
    campaign = load_campaign(campaign_path)
    corpus = resolve_campaign_path(campaign_path, campaign.corpus)
    if not corpus.is_file():
        raise CampaignError(f"Corpus not found: {corpus}")

    report: dict[str, Any] = {
        "campaign_id": campaign.id,
        "corpus": str(corpus),
        "benchmarks": {},
    }
    selected = campaign.benchmarks
    if only:
        selected = [b for b in campaign.benchmarks if b.id in only]
        missing = set(only) - {b.id for b in selected}
        if missing:
            raise CampaignError(f"Unknown benchmark ids: {sorted(missing)}")

    progress_tracker = ProgressTracker(progress, operation_id=operation_id)
    progress_tracker.begin(
        "campaign-benchmarks",
        total=len(selected),
        unit="benchmarks",
        message=f"Running {len(selected)} campaign benchmarks",
    )

    for index, bench in enumerate(selected, start=1):
        _check_benchmark_campaign_cancellation(cancellation, report)
        assert_campaign_run_execute_via(bench)
        output_root = resolve_campaign_path(campaign_path, bench.output_root)
        child_plan = build_benchmark_plan(
            corpus_manifest=corpus,
            model_id=bench.model,
            output_root=output_root,
            device=bench.device,
            dtype=bench.dtype,
            seed=bench.seed,
            parameters=dict(bench.parameters),
            model_path=None,
            families=bench.families or None,
            case_ids=bench.case_ids or None,
            limit=bench.limit,
            continue_on_error=continue_on_error,
        )
        expected_plan_hash = (benchmark_plan_hashes or {}).get(bench.id)
        if expected_plan_hash is not None and expected_plan_hash != child_plan.plan_hash:
            raise CampaignError(
                f"Benchmark plan changed for {bench.id}: expected {expected_plan_hash}, "
                f"resolved {child_plan.plan_hash}"
            )
        child_fingerprint = build_job_fingerprint(child_plan)
        previous = (resume_benchmarks or {}).get(bench.id)
        resume_session: Path | None = None
        if isinstance(previous, dict):
            previous_session = previous.get("session_path")
            if previous.get("ok") and isinstance(previous_session, str):
                candidate = Path(previous_session).expanduser().resolve()
                if candidate.parent != output_root.expanduser().resolve():
                    raise CampaignError(
                        f"Benchmark session for {bench.id} is outside its output root"
                    )
                try:
                    child_journal = load_job_journal(candidate / "job.json")
                    if child_journal.fingerprint != child_fingerprint:
                        raise CampaignError(f"Benchmark fingerprint changed for {bench.id}")
                    if child_journal.state is JobState.SUCCEEDED:
                        reused_session = validate_reusable_benchmark_session(
                            candidate,
                            child_fingerprint,
                        )
                        succeeded = len(reused_session.results)
                        report["benchmarks"][bench.id] = {
                            **previous,
                            "succeeded": succeeded,
                            "failed": 0,
                            "reused": True,
                        }
                        progress_tracker.update(index, message=f"{bench.id}: reused")
                        _check_benchmark_campaign_cancellation(cancellation, report)
                        continue
                    if child_journal.state in RETRYABLE_JOB_STATES:
                        resume_session = candidate
                    else:
                        raise CampaignError(
                            f"Benchmark {bench.id} job state {child_journal.state.value} "
                            "cannot be resumed"
                        )
                except (JobJournalError, OSError, ValueError):
                    # A terminal success with damaged evidence is never reused. Preserve
                    # it for audit and allocate a fresh child session.
                    resume_session = None
            elif not previous.get("ok") and not rerun_failed:
                report["benchmarks"][bench.id] = {**previous, "reused": True}
                progress_tracker.update(index, message=f"{bench.id}: retained failure")
                _check_benchmark_campaign_cancellation(cancellation, report)
                continue
        try:
            session, session_directory = BenchmarkRunner().run(
                corpus_manifest=corpus,
                model_id=bench.model,
                output_root=output_root,
                device=bench.device,
                dtype=bench.dtype,
                seed=bench.seed,
                parameters=dict(bench.parameters),
                families=bench.families or None,
                case_ids=bench.case_ids or None,
                limit=bench.limit,
                continue_on_error=continue_on_error,
                preflight_plan_hash=child_plan.plan_hash,
                job_fingerprint=child_fingerprint,
                progress=progress,
                cancellation=cancellation,
                resume_session=resume_session,
                rerun_failed=rerun_failed,
                retry=retry,
            )
        except JobInterrupted as exc:
            exc.details.setdefault(
                "completed_benchmarks",
                dict(report["benchmarks"]),
            )
            raise
        except RunExecutionError as exc:
            report["benchmarks"][bench.id] = {
                "ok": False,
                "error": str(exc),
                "diagnostics": str(exc.run_directory),
            }
            if not continue_on_error:
                raise
            progress_tracker.update(index, message=f"{bench.id}: failed")
            _check_benchmark_campaign_cancellation(cancellation, report)
            continue
        except Exception as exc:
            report["benchmarks"][bench.id] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            if not continue_on_error:
                raise
            progress_tracker.update(index, message=f"{bench.id}: failed")
            _check_benchmark_campaign_cancellation(cancellation, report)
            continue

        succeeded = sum(r.status is CaseBenchmarkStatus.SUCCEEDED for r in session.results)
        report["benchmarks"][bench.id] = {
            "ok": True,
            "session_id": session.session_id,
            "session_path": str(session_directory),
            "succeeded": succeeded,
            "failed": len(session.results) - succeeded,
            "reused": False,
        }
        progress_tracker.update(index, message=f"{bench.id}: completed")
        _check_benchmark_campaign_cancellation(cancellation, report)
    return report


def run_campaign_judges(
    campaign_path: Path,
    *,
    session_overrides: dict[str, Path] | None = None,
    judges: list[str] | None = None,
    progress: ProgressCallback | None = None,
    operation_id: str | None = None,
    cancellation: CancellationToken | None = None,
    resume_results: dict[str, Any] | None = None,
    rerun_failed: bool = False,
    retry: int = 0,
) -> dict[str, Any]:
    """Judge sessions declared or discovered for a campaign."""
    campaign_path = campaign_path.resolve()
    campaign = load_campaign(campaign_path)
    sessions: list[Path] = []
    resolved_map: dict[str, str] = {}
    overrides = session_overrides or {}

    for bench in campaign.benchmarks:
        if bench.id in overrides:
            path = overrides[bench.id]
        elif bench.session_path:
            path = resolve_campaign_path(campaign_path, bench.session_path)
        else:
            root = resolve_campaign_path(campaign_path, bench.output_root)
            found = _latest_session(root)
            if found is None:
                raise CampaignError(
                    f"No session for benchmark {bench.id!r} under {root}; "
                    "run campaign benchmarks first or set session_path"
                )
            path = found
        if not (path / "session.json").is_file():
            raise CampaignError(f"Invalid session for {bench.id}: {path}")
        sessions.append(path)
        resolved_map[bench.id] = str(path)

    if not sessions:
        raise CampaignError("Campaign has no benchmarks/sessions to judge")

    eval_root = resolve_campaign_path(campaign_path, campaign.evaluation_output)
    output = eval_root / campaign.id
    judge_list = list(judges) if judges is not None else list(campaign.judges)
    # Always append matrix_slice + summary when not already requested
    for extra in ("matrix_slice", "summary"):
        if extra not in judge_list:
            judge_list.append(extra)

    annotations_dir = None
    if campaign.annotations_dir:
        annotations_dir = resolve_campaign_path(campaign_path, campaign.annotations_dir)
    results = run_judges(
        sessions=sessions,
        output_directory=output,
        judges=judge_list,
        annotations_dir=annotations_dir,
        progress=progress,
        operation_id=operation_id,
        cancellation=cancellation,
        resume_results=resume_results,
        rerun_failed=rerun_failed,
        retry=retry,
    )
    results["campaign_id"] = campaign.id
    results["sessions"] = resolved_map
    _check_cancellation(cancellation)
    # Refresh human SUMMARY with session map
    try:
        from raster_upscale.campaign.summary import write_campaign_summary

        human = write_campaign_summary(
            output,
            campaign_id=campaign.id,
            sessions=resolved_map,
            judge_results=results.get("judges"),
        )
        results["summary_md"] = str(human)
        summary_judge = (results.get("judges") or {}).get("summary")
        if isinstance(summary_judge, dict) and summary_judge.get("ok"):
            summary_judge["artifacts_sha256"] = {human.name: sha256_file(human)}
    except Exception as exc:
        results["summary_md_error"] = f"{type(exc).__name__}: {exc}"
    _check_cancellation(cancellation)
    summary_path = output / "campaign-judge-summary.json"
    write_json_atomic(summary_path, results)
    _check_cancellation(cancellation)
    results["summary_path"] = str(summary_path)
    return results


def _check_cancellation(cancellation: CancellationToken | None) -> None:
    if cancellation is not None:
        cancellation.raise_if_requested()


def _check_benchmark_campaign_cancellation(
    cancellation: CancellationToken | None,
    report: dict[str, Any],
) -> None:
    try:
        _check_cancellation(cancellation)
    except JobInterrupted as exc:
        exc.details.setdefault(
            "completed_benchmarks",
            dict(report.get("benchmarks") or {}),
        )
        raise


def validate_campaign_file(campaign_path: Path) -> CampaignManifest:
    campaign = load_campaign(campaign_path)
    corpus = resolve_campaign_path(campaign_path, campaign.corpus)
    if not corpus.is_file():
        raise CampaignError(f"Corpus path does not exist: {corpus}")
    if not campaign.benchmarks:
        raise CampaignError("Campaign has no benchmarks")
    return campaign
