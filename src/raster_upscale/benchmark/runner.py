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
from raster_upscale.image.io import sha256_file
from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted
from raster_upscale.jobs.journal import JobJournal
from raster_upscale.jobs.schema import JobFingerprint, JobState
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
    ) -> tuple[BenchmarkSessionRecord, Path]:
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
                raise ValueError(
                    "Unknown corpus case id(s): " + ", ".join(missing_case_ids)
                )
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
        if (
            job_fingerprint is not None
            and preflight_plan_hash != job_fingerprint.plan_hash
        ):
            raise ValueError(
                "benchmark job fingerprint does not match preflight_plan_hash"
            )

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

        job_journal: JobJournal | None = None
        if job_fingerprint is not None:
            job_journal = JobJournal.create(session_directory / "job.json", job_fingerprint)
            job_journal.start()
            session.model_session["job"] = {
                "job_id": job_journal.record.job_id,
                "journal": "job.json",
                "fingerprint": job_fingerprint.value,
            }
            _write_session(session_directory, session)
        progress_tracker = ProgressTracker(
            progress,
            operation_id=job_journal.record.job_id if job_journal is not None else None,
        )

        model_session: ModelSession | None = None
        try:
            _check_cancellation(cancellation)
            progress_tracker.begin(
                "model-load",
                total=1,
                unit="model",
                message=f"Loading {model_id}; this phase can take several minutes",
            )
            model_session = self.orchestrator.open_session(
                model_id=model_id,
                session_directory=session_directory / "model-session",
                device=device,
                dtype=dtype,
                seed=seed,
                parameters=parameters,
                model_path=model_path,
                cancellation=cancellation,
            )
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
                "preflight_plan_hash": preflight_plan_hash,
                "job": session.model_session.get("job"),
            }
            _write_session(session_directory, session)
            progress_tracker.update(
                1,
                message=(
                    f"{model_id} ready; runtime cache "
                    f"{model_session.runtime_cache.status.value}"
                ),
            )
            _check_cancellation(cancellation)
            if require_qualified and session.reproducibility_status != "qualified":
                reasons = "; ".join(session.provenance.reasons) or "unknown reason"
                raise ValueError(
                    "benchmark requires qualified reproducibility: " + reasons
                )

            progress_tracker.begin(
                "cases",
                total=len(selected),
                unit="cases",
                message=f"Running {len(selected)} benchmark cases",
            )
            for case in selected:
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
                    session.results.append(
                        CaseBenchmarkRecord(
                            case_id=case.id,
                            family=case.family,
                            status=CaseBenchmarkStatus.SUCCEEDED,
                            run_id=record.run_id,
                            run_directory=str(run_directory.relative_to(session_directory)),
                            quality_metrics=record.quality_metrics,
                            total_seconds=record.timings.total_seconds,
                        )
                    )
                except JobInterrupted:
                    raise
                except RunExecutionError as exc:
                    session.results.append(
                        CaseBenchmarkRecord(
                            case_id=case.id,
                            family=case.family,
                            status=CaseBenchmarkStatus.FAILED,
                            run_directory=str(exc.run_directory.relative_to(session_directory)),
                            error=str(exc),
                        )
                    )
                    if not continue_on_error:
                        _write_session(session_directory, session)
                        raise
                except (OSError, ValueError, RuntimeError) as exc:
                    relative_directory = (
                        str(run_directory.relative_to(session_directory))
                        if run_directory is not None
                        else None
                    )
                    session.results.append(
                        CaseBenchmarkRecord(
                            case_id=case.id,
                            family=case.family,
                            status=CaseBenchmarkStatus.FAILED,
                            run_directory=relative_directory,
                            error=f"{type(exc).__name__}: {exc}",
                        )
                    )
                    if not continue_on_error:
                        _write_session(session_directory, session)
                        raise
                session.model_session["reuse_count"] = model_session.reuse_count
                _write_session(session_directory, session)
                progress_tracker.update(
                    len(session.results),
                    message=f"{case.id}: {session.results[-1].status.value}",
                )
                _check_cancellation(cancellation)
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
                    if (
                        job_journal is not None
                        and job_journal.record.state is JobState.RUNNING
                    ):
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
                    result.status is CaseBenchmarkStatus.SUCCEEDED
                    for result in session.results
                )
                outcome = {
                    "session_id": session.session_id,
                    "session_record": "session.json",
                    "session_record_sha256": sha256_file(
                        session_directory / "session.json"
                    ),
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
        return session, session_directory


def _check_cancellation(cancellation: CancellationToken | None) -> None:
    if cancellation is not None:
        cancellation.raise_if_requested()


def _write_run(directory: Path, record: RunRecord) -> None:
    write_json_atomic(directory / "run.json", record.model_dump(mode="json"))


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
