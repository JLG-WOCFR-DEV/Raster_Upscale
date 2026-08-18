from __future__ import annotations

import re
import time
import uuid
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from raster_upscale.benchmark.report import build_benchmark_report
from raster_upscale.benchmark.roi import attach_roi_artifacts
from raster_upscale.benchmark.schema import (
    BenchmarkSessionRecord,
    CaseBenchmarkRecord,
    CaseBenchmarkStatus,
)
from raster_upscale.benchmark.summary import write_benchmark_exports
from raster_upscale.corpus.repository import load_corpus, validate_corpus_files
from raster_upscale.corpus.schema import CorpusCase
from raster_upscale.image.io import sha256_file
from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted
from raster_upscale.jobs.journal import (
    JobJournal,
    JobJournalError,
    load_job_journal,
)
from raster_upscale.jobs.schema import JobFingerprint, JobState
from raster_upscale.measurement import MeasurementQualificationRecord
from raster_upscale.progress import ProgressCallback, ProgressTracker
from raster_upscale.reporting.html import build_report
from raster_upscale.runs.orchestrator import RunExecutionError, RunOrchestrator
from raster_upscale.runs.schema import ErrorRecord, RunRecord, RunStatus
from raster_upscale.runs.session import ModelSession
from raster_upscale.storage import write_json_atomic


class BenchmarkRunner:
    def __init__(self, orchestrator: RunOrchestrator | None = None) -> None:
        self.orchestrator = orchestrator or RunOrchestrator()

    def run(
        self,
        *,
        corpus_manifest: Path,
        model_id: str,
        output_root: Path,
        device: str,
        dtype: str,
        seed: int | None,
        parameters: dict[str, Any],
        model_path: Path | None = None,
        families: list[str] | None = None,
        case_ids: list[str] | None = None,
        limit: int | None = None,
        continue_on_error: bool = True,
        preflight_plan_hash: str | None = None,
        require_qualified: bool = False,
        job_fingerprint: JobFingerprint | None = None,
        progress: ProgressCallback | None = None,
        cancellation: CancellationToken | None = None,
        resume_session: Path | None = None,
        rerun_failed: bool = False,
        retry: int = 0,
    ) -> tuple[BenchmarkSessionRecord, Path]:
        if retry < 0:
            raise ValueError("retry cannot be negative")
        if retry > 0 and job_fingerprint is None:
            raise ValueError("benchmark retry requires a job fingerprint")
        manifest_path = corpus_manifest.resolve()
        corpus = load_corpus(manifest_path)
        errors = validate_corpus_files(manifest_path, corpus)
        if errors:
            raise ValueError("Corpus validation failed:\n" + "\n".join(errors))
        requested_case_ids = set(case_ids or [])
        if requested_case_ids:
            available_case_ids = {case.id for case in corpus.cases}
            missing_case_ids = sorted(requested_case_ids - available_case_ids)
            if missing_case_ids:
                raise ValueError("Unknown corpus case id(s): " + ", ".join(missing_case_ids))
        selected = [
            case
            for case in corpus.cases
            if (not families or case.family in families)
            and (not requested_case_ids or case.id in requested_case_ids)
        ]
        if limit is not None:
            selected = selected[:limit]
        if not selected:
            raise ValueError("No corpus cases match the selected filters")
        if job_fingerprint is not None and job_fingerprint.command != "benchmark.run":
            raise ValueError("benchmark execution requires a benchmark.run job fingerprint")
        if job_fingerprint is not None and preflight_plan_hash != job_fingerprint.plan_hash:
            raise ValueError("benchmark job fingerprint does not match preflight_plan_hash")

        job_journal: JobJournal | None = None
        resumed = resume_session is not None
        model_session_history: list[dict[str, Any]] = []
        case_attempts: dict[str, list[dict[str, Any]]] = {}
        if resume_session is not None:
            if job_fingerprint is None:
                raise ValueError("benchmark resume requires a job fingerprint")
            session_directory = resume_session.expanduser().resolve()
            session_path = session_directory / "session.json"
            journal_path = session_directory / "job.json"
            if not session_path.is_file() or not journal_path.is_file():
                raise ValueError(
                    f"resume session requires both session.json and job.json: {session_directory}"
                )
            try:
                session = BenchmarkSessionRecord.model_validate_json(
                    session_path.read_text(encoding="utf-8")
                )
            except (OSError, ValueError) as exc:
                raise ValueError(f"invalid resume session {session_path}: {exc}") from exc
            if session_directory.parent != output_root.expanduser().resolve():
                raise ValueError("resume session parent does not match the benchmark output root")
            try:
                job_journal = JobJournal.open(journal_path)
                job_journal.resume(job_fingerprint)
            except JobJournalError as exc:
                raise ValueError(f"benchmark resume refused: {exc}") from exc
            previous_model_session = dict(session.model_session)
            model_session_history = _extend_model_session_history(previous_model_session)
            raw_attempts = previous_model_session.get("case_attempts") or {}
            if isinstance(raw_attempts, dict):
                case_attempts = {
                    str(key): list(value) if isinstance(value, list) else []
                    for key, value in raw_attempts.items()
                }
            session.completed_at = None
            session.error = None
        else:
            session_id = _make_session_id(model_id)
            session_directory = output_root.resolve() / session_id
            session_directory.mkdir(parents=True, exist_ok=False)
            session = BenchmarkSessionRecord(
                session_id=session_id,
                created_at=datetime.now(UTC),
                model_id=model_id,
                corpus_manifest=str(manifest_path),
                corpus_sha256=sha256_file(manifest_path),
                device=device,
                dtype=dtype,
                requested_dtype=dtype,
                seed=seed,
                parameters=parameters,
                model_path=str(model_path.resolve()) if model_path else None,
                selected_families=families or [],
                selected_cases=case_ids or [],
            )
            _write_session(session_directory, session)

        if job_fingerprint is not None and job_journal is None:
            job_journal = JobJournal.create(session_directory / "job.json", job_fingerprint)
            job_journal.start()
        if job_journal is not None:
            session.model_session["job"] = {
                "job_id": job_journal.record.job_id,
                "journal": "job.json",
                "fingerprint": job_journal.record.fingerprint.value,
            }
        _write_session(session_directory, session)
        progress_tracker = ProgressTracker(
            progress,
            operation_id=job_journal.record.job_id if job_journal is not None else None,
        )
        try:
            results_by_id, pending_cases = _prepare_case_selection(
                session_directory=session_directory,
                session=session,
                selected=selected,
                resumed=resumed,
                rerun_failed=rerun_failed or retry > 0,
                case_attempts=case_attempts,
            )
        except Exception as exc:
            if job_journal is not None and job_journal.record.state is JobState.RUNNING:
                with suppress(Exception):
                    job_journal.fail(
                        exc,
                        code="benchmark.resume-validation",
                        details={"session_id": session.session_id},
                    )
            raise
        session.results = _ordered_results(selected, results_by_id)
        session.model_session["case_attempts"] = case_attempts
        if resumed:
            session.model_session["resumed"] = True
            session.model_session["resume_count"] = (
                int(session.model_session.get("resume_count") or 0) + 1
            )
        _write_session(session_directory, session)

        if not pending_cases:
            _finalize_benchmark(
                session_directory=session_directory,
                session=session,
                progress_tracker=progress_tracker,
                job_journal=job_journal,
                cancellation=cancellation,
            )
            return session, session_directory

        model_session: ModelSession | None = None
        try:
            _check_cancellation(cancellation)
            progress_tracker.begin(
                "model-load",
                total=1,
                unit="model",
                message=f"Loading {model_id}; this phase can take several minutes",
            )
            model_session_directory = session_directory / "model-session"
            if resumed and job_journal is not None:
                model_session_directory = session_directory / (
                    f"model-session-attempt-{len(job_journal.record.attempts)}"
                )
            model_session = self.orchestrator.open_session(
                model_id=model_id,
                session_directory=model_session_directory,
                device=device,
                dtype=dtype,
                seed=seed,
                parameters=parameters,
                model_path=model_path,
                cancellation=cancellation,
            )
            # Loading a new model session starts a new measurement attempt. A
            # qualification from a prior/partial session must never transfer.
            session.measurement_qualification = MeasurementQualificationRecord()
            session.parameters = model_session.parameters
            session.model_path = (
                str(model_session.model_path.resolve()) if model_session.model_path else None
            )
            session.model_path_sha256 = model_session.model_path_sha256
            session.model_security = model_session.model_security
            session.actual_dtype = model_session.actual_dtype
            session.precision_status = (
                "verified" if model_session.actual_dtype is not None else "unverified"
            )
            session.reproducibility_status = model_session.reproducibility_status
            session.provenance = model_session.provenance
            session.runtime = model_session.runtime
            session.runtime_cache = model_session.runtime_cache
            session.hardware_receipt = model_session.hardware_receipt
            session.model_session = {
                "session_id": model_session.session_id,
                "load_seconds": model_session.load_seconds,
                "reuse_count": 0,
                "unload_seconds": 0.0,
                "requested_dtype": dtype,
                "actual_dtype": model_session.actual_dtype,
                "precision_status": session.precision_status,
                "model_security": model_session.model_security,
                "reproducibility_status": model_session.reproducibility_status,
                "provenance": model_session.provenance.model_dump(mode="json"),
                "runtime": model_session.runtime.model_dump(mode="json"),
                "runtime_cache": model_session.runtime_cache.model_dump(mode="json"),
                "hardware_receipt": (
                    model_session.hardware_receipt.model_dump(mode="json")
                    if model_session.hardware_receipt is not None
                    else None
                ),
                "preflight_plan_hash": preflight_plan_hash,
                "job": session.model_session.get("job"),
                "case_attempts": case_attempts,
                "resumed": resumed,
                "resume_count": int(session.model_session.get("resume_count") or 0),
                "history": model_session_history,
            }
            if resumed and results_by_id:
                pending_cases = _revalidate_reused_results_for_model_session(
                    session_directory=session_directory,
                    selected=selected,
                    results=results_by_id,
                    pending=pending_cases,
                    case_attempts=case_attempts,
                    model_session=model_session,
                    expected_measurement_qualification=session.measurement_qualification,
                )
                session.results = _ordered_results(selected, results_by_id)
                session.model_session["case_attempts"] = case_attempts
            _write_session(session_directory, session)
            progress_tracker.update(
                1,
                message=(
                    f"{model_id} ready; runtime cache {model_session.runtime_cache.status.value}"
                ),
            )
            _check_cancellation(cancellation)
            if require_qualified and session.reproducibility_status != "qualified":
                reasons = "; ".join(session.provenance.reasons) or "unknown reason"
                raise ValueError("benchmark requires qualified reproducibility: " + reasons)

            progress_tracker.begin(
                "cases",
                total=len(selected),
                unit="cases",
                message=(
                    f"Running {len(pending_cases)} cases; "
                    f"reusing {len(results_by_id)} existing results"
                ),
            )
            if results_by_id:
                progress_tracker.update(
                    len(results_by_id),
                    message=f"Reused {len(results_by_id)} verified case results",
                )
            retry_immediately = False
            for case in pending_cases:
                _check_cancellation(cancellation)
                run_directory: Path | None = None
                record: RunRecord | None = None
                try:
                    record, run_directory = self.orchestrator.run(
                        model_id=model_id,
                        source_path=case.resolve_input(manifest_path),
                        output_root=session_directory / "runs",
                        scale=None,
                        target_width=case.reference_width,
                        target_height=case.reference_height,
                        device=device,
                        dtype=dtype,
                        seed=seed,
                        parameters=model_session.parameters,
                        model_path=model_session.model_path,
                        reference_path=case.resolve_reference(manifest_path),
                        context={
                            "corpus_id": corpus.id,
                            "case_id": case.id,
                            "family": case.family,
                            "recipe_id": case.recipe_id,
                            "rois": [roi.model_dump(mode="json") for roi in case.rois],
                            "preflight_plan_hash": preflight_plan_hash,
                        },
                        generate_report=False,
                        model_session=model_session,
                        progress=progress,
                        cancellation=cancellation,
                    )
                    _synchronize_benchmark_session_evidence(session, model_session)
                    record.measurement_qualification = session.measurement_qualification
                    try:
                        roi_start = time.perf_counter()
                        attach_roi_artifacts(
                            run_directory,
                            record,
                            [roi.model_dump(mode="json") for roi in case.rois],
                        )
                        roi_seconds = time.perf_counter() - roi_start
                        record.timings.report_seconds += roi_seconds
                        record.timings.total_seconds += roi_seconds
                        record.artifacts["report"] = "report.html"
                        report_start = time.perf_counter()
                        build_report(run_directory, record)
                        report_seconds = time.perf_counter() - report_start
                        record.timings.report_seconds += report_seconds
                        record.timings.total_seconds += report_seconds
                        _write_run(run_directory, record)
                    except JobInterrupted:
                        raise
                    except (OSError, ValueError, RuntimeError) as post_exc:
                        # Keep session case status and run.json aligned: post-inference
                        # ROI/report failures are part of the case contract.
                        _mark_run_failed(run_directory, record, post_exc)
                        raise
                    case_result = CaseBenchmarkRecord(
                        case_id=case.id,
                        family=case.family,
                        status=CaseBenchmarkStatus.SUCCEEDED,
                        run_id=record.run_id,
                        run_directory=run_directory.relative_to(session_directory).as_posix(),
                        quality_metrics=record.quality_metrics,
                        total_seconds=record.timings.total_seconds,
                    )
                    results_by_id[case.id] = case_result
                except JobInterrupted:
                    raise
                except RunExecutionError as exc:
                    case_result = CaseBenchmarkRecord(
                        case_id=case.id,
                        family=case.family,
                        status=CaseBenchmarkStatus.FAILED,
                        run_directory=exc.run_directory.relative_to(
                            session_directory
                        ).as_posix(),
                        error=str(exc),
                    )
                    results_by_id[case.id] = case_result
                    if not continue_on_error:
                        if retry > 0:
                            retry_immediately = True
                        else:
                            session.results = _ordered_results(selected, results_by_id)
                            _record_case_attempt(
                                case_attempts,
                                case_result,
                                attempt_status=case_result.status.value,
                                reason=case_result.error,
                            )
                            session.model_session["case_attempts"] = case_attempts
                            _write_session(session_directory, session)
                            raise
                except (OSError, ValueError, RuntimeError) as exc:
                    relative_directory = (
                        run_directory.relative_to(session_directory).as_posix()
                        if run_directory is not None
                        else None
                    )
                    case_result = CaseBenchmarkRecord(
                        case_id=case.id,
                        family=case.family,
                        status=CaseBenchmarkStatus.FAILED,
                        run_directory=relative_directory,
                        error=f"{type(exc).__name__}: {exc}",
                    )
                    results_by_id[case.id] = case_result
                    if not continue_on_error:
                        if retry > 0:
                            retry_immediately = True
                        else:
                            session.results = _ordered_results(selected, results_by_id)
                            _record_case_attempt(
                                case_attempts,
                                case_result,
                                attempt_status=case_result.status.value,
                                reason=case_result.error,
                            )
                            session.model_session["case_attempts"] = case_attempts
                            _write_session(session_directory, session)
                            raise
                session.results = _ordered_results(selected, results_by_id)
                _record_case_attempt(
                    case_attempts,
                    results_by_id[case.id],
                    attempt_status=results_by_id[case.id].status.value,
                    reason=results_by_id[case.id].error,
                )
                session.model_session["case_attempts"] = case_attempts
                session.model_session["reuse_count"] = model_session.reuse_count
                _write_session(session_directory, session)
                progress_tracker.update(
                    len(results_by_id),
                    message=f"{case.id}: {results_by_id[case.id].status.value}",
                )
                _check_cancellation(cancellation)
                if retry_immediately:
                    break
        except JobInterrupted as exc:
            exc.details.setdefault("session_directory", str(session_directory))
            exc.details.setdefault("session_id", session.session_id)
            session.error = f"{type(exc).__name__}: {exc}"
            _write_session(session_directory, session)
            if job_journal is not None and job_journal.record.state is JobState.RUNNING:
                with suppress(Exception):
                    job_journal.interrupt(
                        reason=str(exc),
                        details={
                            "session_id": session.session_id,
                            "source": exc.source,
                            "succeeded": sum(
                                result.status is CaseBenchmarkStatus.SUCCEEDED
                                for result in session.results
                            ),
                            "failed": sum(
                                result.status is CaseBenchmarkStatus.FAILED
                                for result in session.results
                            ),
                        },
                    )
            raise
        except Exception as exc:
            session.error = f"{type(exc).__name__}: {exc}"
            _write_session(session_directory, session)
            if job_journal is not None and job_journal.record.state is JobState.RUNNING:
                with suppress(Exception):
                    job_journal.fail(
                        exc,
                        code="benchmark.execution",
                        details={"session_id": session.session_id},
                    )
            raise
        finally:
            if model_session is not None:
                try:
                    model_session.close()
                except Exception as exc:
                    session.error = f"{type(exc).__name__}: {exc}"
                    if job_journal is not None and job_journal.record.state is JobState.RUNNING:
                        with suppress(Exception):
                            job_journal.fail(
                                exc,
                                code="benchmark.worker-close",
                                details={"session_id": session.session_id},
                            )
                    raise
                finally:
                    session.model_session["reuse_count"] = model_session.reuse_count
                    session.model_session["unload_seconds"] = model_session.unload_seconds
                    _write_session(session_directory, session)

        _finalize_benchmark(
            session_directory=session_directory,
            session=session,
            progress_tracker=progress_tracker,
            job_journal=job_journal,
            cancellation=cancellation,
        )
        failed = any(result.status is CaseBenchmarkStatus.FAILED for result in session.results)
        if failed and retry > 0:
            return self.run(
                corpus_manifest=corpus_manifest,
                model_id=model_id,
                output_root=output_root,
                device=device,
                dtype=dtype,
                seed=seed,
                parameters=parameters,
                model_path=model_path,
                families=families,
                case_ids=case_ids,
                limit=limit,
                continue_on_error=continue_on_error,
                preflight_plan_hash=preflight_plan_hash,
                require_qualified=require_qualified,
                job_fingerprint=job_fingerprint,
                progress=progress,
                cancellation=cancellation,
                resume_session=session_directory,
                rerun_failed=True,
                retry=retry - 1,
            )
        return session, session_directory


def validate_reusable_benchmark_session(
    session_directory: Path,
    fingerprint: JobFingerprint,
) -> BenchmarkSessionRecord:
    """Return a completed session only when its journal and outputs remain exact."""
    directory = session_directory.expanduser().resolve()
    try:
        session = BenchmarkSessionRecord.model_validate_json(
            (directory / "session.json").read_text(encoding="utf-8")
        )
        journal = load_job_journal(directory / "job.json")
    except (OSError, ValueError, JobJournalError) as exc:
        raise ValueError(f"benchmark session evidence is unreadable: {exc}") from exc
    if journal.fingerprint != fingerprint:
        raise ValueError("benchmark session fingerprint differs from the campaign plan")
    if journal.state is not JobState.SUCCEEDED:
        raise ValueError(f"benchmark job state is {journal.state.value}, not succeeded")
    if session.completed_at is None or session.error is not None:
        raise ValueError("benchmark session is not cleanly completed")
    expected_session_hash = journal.result.get("session_record_sha256")
    if (
        not isinstance(expected_session_hash, str)
        or sha256_file(directory / "session.json") != expected_session_hash
    ):
        raise ValueError("benchmark session SHA-256 differs from its job journal")
    if not session.results:
        raise ValueError("benchmark session contains no results")
    for result in session.results:
        if result.status is not CaseBenchmarkStatus.SUCCEEDED:
            raise ValueError(f"benchmark case {result.case_id} is not succeeded")
        invalid_reason = _invalid_reusable_success(directory, result)
        if invalid_reason is not None:
            raise ValueError(f"benchmark case {result.case_id} is invalid: {invalid_reason}")
    for relative in session.artifacts.values():
        artifact = (directory / relative).resolve()
        try:
            artifact.relative_to(directory)
        except ValueError as exc:
            raise ValueError("benchmark session artifact escapes its directory") from exc
        if not artifact.is_file():
            raise ValueError(f"benchmark session artifact is missing: {relative}")
    return session


def _check_cancellation(cancellation: CancellationToken | None) -> None:
    if cancellation is not None:
        cancellation.raise_if_requested()


def _finalize_benchmark(
    *,
    session_directory: Path,
    session: BenchmarkSessionRecord,
    progress_tracker: ProgressTracker,
    job_journal: JobJournal | None,
    cancellation: CancellationToken | None,
) -> None:
    try:
        _check_cancellation(cancellation)
        progress_tracker.begin(
            "report",
            total=1,
            unit="report",
            message="Building benchmark exports and report",
        )
        session.completed_at = datetime.now(UTC)
        session.artifacts.update(write_benchmark_exports(session_directory, session))
        session.artifacts["report"] = "report.html"
        build_benchmark_report(session_directory, session)
        _write_session(session_directory, session)
        progress_tracker.update(1, message="Benchmark report written")
        _check_cancellation(cancellation)
        if job_journal is not None:
            succeeded = sum(
                result.status is CaseBenchmarkStatus.SUCCEEDED for result in session.results
            )
            outcome = {
                "session_id": session.session_id,
                "session_record": "session.json",
                "session_record_sha256": sha256_file(session_directory / "session.json"),
                "succeeded": succeeded,
                "failed": len(session.results) - succeeded,
                "reproducibility_status": session.reproducibility_status,
            }
            if succeeded == len(session.results):
                job_journal.succeed(outcome)
            else:
                job_journal.partial(outcome)
    except JobInterrupted as exc:
        exc.details.setdefault("session_directory", str(session_directory))
        exc.details.setdefault("session_id", session.session_id)
        session.completed_at = None
        session.error = f"{type(exc).__name__}: {exc}"
        _write_session(session_directory, session)
        if job_journal is not None and job_journal.record.state is JobState.RUNNING:
            with suppress(Exception):
                job_journal.interrupt(
                    reason=str(exc),
                    details={
                        "session_id": session.session_id,
                        "source": exc.source,
                        "phase": "report",
                    },
                )
        raise
    except Exception as exc:
        session.error = f"{type(exc).__name__}: {exc}"
        _write_session(session_directory, session)
        if job_journal is not None and job_journal.record.state is JobState.RUNNING:
            with suppress(Exception):
                job_journal.fail(
                    exc,
                    code="benchmark.postprocess",
                    details={"session_id": session.session_id},
                )
        raise


def _extend_model_session_history(
    previous: dict[str, Any],
) -> list[dict[str, Any]]:
    raw_history = previous.get("history")
    history = (
        [dict(item) for item in raw_history if isinstance(item, dict)]
        if isinstance(raw_history, list)
        else []
    )
    snapshot = {
        key: value
        for key, value in previous.items()
        if key not in {"case_attempts", "history", "job"}
    }
    if snapshot:
        history.append(snapshot)
    return history


def _prepare_case_selection(
    *,
    session_directory: Path,
    session: BenchmarkSessionRecord,
    selected: list[CorpusCase],
    resumed: bool,
    rerun_failed: bool,
    case_attempts: dict[str, list[dict[str, Any]]],
) -> tuple[dict[str, CaseBenchmarkRecord], list[CorpusCase]]:
    if not resumed:
        return {}, list(selected)
    selected_by_id = {case.id: case for case in selected}
    results: dict[str, CaseBenchmarkRecord] = {}
    pending_ids: set[str] = set(selected_by_id)
    for result in session.results:
        if result.case_id not in selected_by_id:
            raise ValueError(f"resume session contains an unselected case: {result.case_id}")
        if result.case_id in results:
            raise ValueError(f"resume session contains duplicate case results: {result.case_id}")
        if result.status is CaseBenchmarkStatus.SUCCEEDED:
            invalid_reason = _invalid_reusable_success(
                session_directory,
                result,
            )
            if invalid_reason is None:
                results[result.case_id] = result
                pending_ids.discard(result.case_id)
                continue
            _record_case_attempt(
                case_attempts,
                result,
                attempt_status="invalidated",
                reason=invalid_reason,
            )
            continue
        if rerun_failed:
            _record_case_attempt(
                case_attempts,
                result,
                attempt_status="failed",
                reason=result.error,
            )
            continue
        results[result.case_id] = result
        pending_ids.discard(result.case_id)
    return results, [case for case in selected if case.id in pending_ids]


def _invalid_reusable_success(
    session_directory: Path,
    result: CaseBenchmarkRecord,
    *,
    expected_model_session: ModelSession | None = None,
    expected_measurement_qualification: MeasurementQualificationRecord | None = None,
) -> str | None:
    if result.run_directory is None:
        return "successful case has no run directory"
    run_directory = (session_directory / result.run_directory).resolve()
    try:
        run_directory.relative_to(session_directory.resolve())
    except ValueError:
        return "run directory escapes the benchmark session"
    record_path = run_directory / "run.json"
    try:
        record = RunRecord.model_validate_json(record_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return f"run record is unreadable: {exc}"
    if record.status is not RunStatus.SUCCEEDED:
        return f"run record status is {record.status.value}"
    if result.run_id != record.run_id:
        return "session and run ids disagree"
    if record.context.get("case_id") != result.case_id:
        return "run record case id differs from the session"
    if record.quality_metrics != result.quality_metrics:
        return "session and run quality metrics disagree"
    if expected_model_session is not None:
        incompatibility = _model_session_reuse_incompatibility(
            record,
            expected_model_session,
            expected_measurement_qualification=expected_measurement_qualification,
        )
        if incompatibility is not None:
            return incompatibility
    output_relative = record.artifacts.get("output")
    if not output_relative or record.output is None:
        return "run record has no verified output"
    output = (run_directory / output_relative).resolve()
    try:
        output.relative_to(run_directory)
    except ValueError:
        return "run output escapes its run directory"
    if not output.is_file():
        return "run output is missing"
    expected_hash = record.output.get("sha256")
    if not isinstance(expected_hash, str) or sha256_file(output) != expected_hash:
        return "run output SHA-256 differs from run.json"
    report_relative = record.artifacts.get("report")
    if report_relative and not (run_directory / report_relative).is_file():
        return "run report is missing"
    return None


def _revalidate_reused_results_for_model_session(
    *,
    session_directory: Path,
    selected: list[CorpusCase],
    results: dict[str, CaseBenchmarkRecord],
    pending: list[CorpusCase],
    case_attempts: dict[str, list[dict[str, Any]]],
    model_session: ModelSession,
    expected_measurement_qualification: MeasurementQualificationRecord,
) -> list[CorpusCase]:
    pending_ids = {case.id for case in pending}
    for case in selected:
        result = results.get(case.id)
        if result is None or result.status is not CaseBenchmarkStatus.SUCCEEDED:
            continue
        invalid_reason = _invalid_reusable_success(
            session_directory,
            result,
            expected_model_session=model_session,
            expected_measurement_qualification=expected_measurement_qualification,
        )
        if invalid_reason is None:
            continue
        _record_case_attempt(
            case_attempts,
            result,
            attempt_status="invalidated",
            reason=invalid_reason,
        )
        results.pop(case.id)
        pending_ids.add(case.id)
    return [case for case in selected if case.id in pending_ids]


def _model_session_reuse_incompatibility(
    record: RunRecord,
    model_session: ModelSession,
    *,
    expected_measurement_qualification: MeasurementQualificationRecord | None,
) -> str | None:
    run_receipt = record.hardware_receipt
    current_receipt = model_session.hardware_receipt
    if (run_receipt is None) != (current_receipt is None):
        return "run hardware receipt is incompatible with the loaded model session"
    if run_receipt is not None and current_receipt is not None:
        if (
            run_receipt.hardware_identity_sha256
            != current_receipt.hardware_identity_sha256
        ):
            return "run hardware identity differs from the loaded model session"
        if (
            run_receipt.source_identity.source_identity_sha256
            != current_receipt.source_identity.source_identity_sha256
        ):
            return "run source identity differs from the loaded model session"
    if (
        expected_measurement_qualification is not None
        and record.measurement_qualification != expected_measurement_qualification
    ):
        return "run measurement qualification belongs to a prior model session"
    if record.runtime != model_session.runtime:
        return "run runtime resolution differs from the loaded model session"
    if (
        record.runtime_cache.key_version,
        record.runtime_cache.status,
        record.runtime_cache.key_sha256,
    ) != (
        model_session.runtime_cache.key_version,
        model_session.runtime_cache.status,
        model_session.runtime_cache.key_sha256,
    ):
        return "run runtime cache identity differs from the loaded model session"
    if record.reproducibility_status != model_session.reproducibility_status:
        return "run reproducibility status differs from the loaded model session"
    if _provenance_identity(record) != _provenance_identity(model_session):
        return "run model provenance differs from the loaded model session"
    return None


def _provenance_identity(value: RunRecord | ModelSession) -> tuple[Any, ...]:
    provenance = value.provenance
    assets = tuple(
        sorted(
            (
                asset.id,
                asset.role.value,
                asset.revision,
                asset.sha256,
                asset.verified,
            )
            for asset in provenance.assets
        )
    )
    return (
        assets,
        provenance.environment.sha256 if provenance.environment is not None else None,
        (
            provenance.worker_environment.sha256
            if provenance.worker_environment is not None
            else None
        ),
    )


def _record_case_attempt(
    attempts: dict[str, list[dict[str, Any]]],
    result: CaseBenchmarkRecord,
    *,
    attempt_status: str,
    reason: str | None,
) -> None:
    history = attempts.setdefault(result.case_id, [])
    entry = {
        "attempt": len(history) + 1,
        "status": attempt_status,
        "run_id": result.run_id,
        "run_directory": result.run_directory,
        "error": reason,
        "total_seconds": result.total_seconds,
    }
    if not history or any(
        history[-1].get(key) != entry.get(key)
        for key in ("status", "run_id", "run_directory", "error")
    ):
        history.append(entry)


def _ordered_results(
    selected: list[CorpusCase],
    results: dict[str, CaseBenchmarkRecord],
) -> list[CaseBenchmarkRecord]:
    return [results[case.id] for case in selected if case.id in results]


def _write_run(directory: Path, record: RunRecord) -> None:
    write_json_atomic(directory / "run.json", record.model_dump(mode="json"))


def _synchronize_benchmark_session_evidence(
    session: BenchmarkSessionRecord,
    model_session: ModelSession,
) -> None:
    session.actual_dtype = model_session.actual_dtype
    session.precision_status = (
        "verified" if model_session.actual_dtype is not None else "unverified"
    )
    session.reproducibility_status = model_session.reproducibility_status
    session.provenance = model_session.provenance
    session.runtime = model_session.runtime
    session.runtime_cache = model_session.runtime_cache
    session.hardware_receipt = model_session.hardware_receipt
    session.model_session.update(
        {
            "actual_dtype": model_session.actual_dtype,
            "precision_status": session.precision_status,
            "reproducibility_status": model_session.reproducibility_status,
            "provenance": model_session.provenance.model_dump(mode="json"),
            "runtime": model_session.runtime.model_dump(mode="json"),
            "runtime_cache": model_session.runtime_cache.model_dump(mode="json"),
            "hardware_receipt": (
                model_session.hardware_receipt.model_dump(mode="json")
                if model_session.hardware_receipt is not None
                else None
            ),
        }
    )


def _mark_run_failed(directory: Path, record: RunRecord, exc: BaseException) -> None:
    """Align run.json with a post-inference failure after a successful adapter run."""
    record.status = RunStatus.FAILED
    record.completed_at = datetime.now(UTC)
    record.error = ErrorRecord(
        type=type(exc).__name__,
        message=str(exc),
        traceback_path=None,
    )
    record.warnings.append(
        "Run was marked failed after inference during ROI extraction or report generation."
    )
    _write_run(directory, record)


def _write_session(directory: Path, session: BenchmarkSessionRecord) -> None:
    write_json_atomic(directory / "session.json", session.model_dump(mode="json"))


def _make_session_id(model_id: str) -> str:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    safe_model = re.sub(r"[^a-zA-Z0-9-]+", "-", model_id).strip("-").lower()
    return f"{timestamp}_{safe_model}_{uuid.uuid4().hex[:8]}"
