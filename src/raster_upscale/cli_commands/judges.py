from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import typer

from raster_upscale.cli_job_support import (
    fail_running_job,
    interrupt_running_job,
    resume_judge_results,
)
from raster_upscale.cli_support import (
    emit_machine_result,
    exit_interrupted,
    exit_with_error,
    handle_preflight,
    reraise_controlled_cli_exit,
    validate_resume_job,
)
from raster_upscale.contracts.machine import MachineResultStatus
from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted, capture_sigint
from raster_upscale.jobs.fingerprint import build_job_fingerprint
from raster_upscale.jobs.journal import JobJournal, JobJournalError
from raster_upscale.planning.preflight import build_judge_plan
from raster_upscale.progress import ProgressMode, resolve_plain_progress
from raster_upscale.services.evaluators import EvaluatorCatalogService

judge_app = typer.Typer(no_args_is_help=True)


@judge_app.command("evaluators")
def list_evaluators(
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """List versioned evaluator protocols, pins, and qualification status."""
    inventory = EvaluatorCatalogService().inspect()
    if as_json:
        emit_machine_result("judge.evaluators", inventory.model_dump(mode="json"))
        return

    runtime_by_id = {
        record.evaluator_id: record for record in inventory.snapshot.evaluators
    }
    rows = [
        (
            evaluator.id,
            evaluator.status.value,
            evaluator.reproducibility_status.value,
            str(len(evaluator.metric_ids)),
            str(len(runtime_by_id[evaluator.id].qualification_reasons)),
        )
        for evaluator in inventory.catalog.evaluators
    ]
    header = ("EVALUATOR", "STATUS", "PINS", "METRICS", "WARNINGS")
    widths = [max(len(row[index]) for row in rows + [header]) for index in range(len(header))]
    typer.echo("  ".join(value.ljust(widths[index]) for index, value in enumerate(header)))
    for row in rows:
        typer.echo("  ".join(value.ljust(widths[index]) for index, value in enumerate(row)))
    typer.echo("No evaluator is human-calibrated; exploratory metrics cannot support product claims.")


@judge_app.command("run")
def judge_run(
    session: list[Path] = typer.Option(
        ...,
        "--session",
        exists=True,
        file_okay=False,
        dir_okay=True,
        help="Benchmark session directory (repeatable)",
    ),
    output: Path = typer.Option(Path("evaluations/judge-run"), "--output", "-o"),
    lpips: bool = typer.Option(False, "--lpips"),
    redgradation: bool = typer.Option(False, "--redgradation"),
    ocr: bool = typer.Option(False, "--ocr"),
    roi: bool = typer.Option(False, "--roi"),
    face: bool = typer.Option(False, "--face"),
    face_artifact: bool = typer.Option(False, "--face-artifact"),
    scoreboard: bool = typer.Option(True, "--scoreboard/--no-scoreboard"),
    matrix_slice: bool = typer.Option(
        True,
        "--matrix-slice/--no-matrix-slice",
        help="Slice ranks by scale×JPEG or scale×severity cells (*-sN-jN / *-sN-sev*-mN)",
    ),
    summary: bool = typer.Option(True, "--summary/--no-summary", help="Write SUMMARY.md"),
    all_judges: bool = typer.Option(False, "--all", help="Enable all automatic judges"),
    resume: Path | None = typer.Option(
        None,
        "--resume",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="Resume from a judge job.json after exact fingerprint verification.",
    ),
    rerun_failed: bool = typer.Option(False, "--rerun-failed"),
    retry: int = typer.Option(0, "--retry", min=0),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Validate and hash without mutation."),
    progress_mode: ProgressMode = typer.Option(
        ProgressMode.AUTO,
        "--progress",
        case_sensitive=False,
        help="Progress display: auto, plain, jsonl, or off.",
    ),
) -> None:
    """Unified automatic judge runner over completed sessions."""
    from raster_upscale.campaign.judge_runner import run_judges

    selected: list[str] = []
    if all_judges:
        selected = [
            "lpips",
            "redgradation",
            "ocr",
            "roi",
            "face",
            "face_artifact",
            "scoreboard",
            "matrix_slice",
            "summary",
        ]
    else:
        if lpips:
            selected.append("lpips")
        if redgradation:
            selected.append("redgradation")
        if ocr:
            selected.append("ocr")
        if roi:
            selected.append("roi")
        if face:
            selected.append("face")
        if face_artifact:
            selected.append("face_artifact")
        if scoreboard:
            selected.append("scoreboard")
        if matrix_slice:
            selected.append("matrix_slice")
        if summary:
            selected.append("summary")
    metric_judges = {
        "lpips",
        "redgradation",
        "ocr",
        "roi",
        "face",
        "face_artifact",
    }
    if not (metric_judges & set(selected)):
        exit_with_error(
            as_json=as_json,
            command="judge.run",
            code="judge.selection",
            message="Select at least one metric judge flag (--lpips, --ocr, …) or --all",
            exit_code=2,
        )
    job_journal: JobJournal | None = None
    resume_results: dict[str, Any] | None = None
    cancellation = CancellationToken()
    try:
        plan = build_judge_plan(
            session_directories=session,
            output_root=output,
            judges=selected,
        )
        fingerprint = build_job_fingerprint(plan)
        if resume is not None:
            validate_resume_job(resume, fingerprint)
        if handle_preflight(plan, as_json=as_json, dry_run=dry_run):
            return
        if resume is not None:
            job_journal = JobJournal.open(resume)
            resume_results = resume_judge_results(job_journal.record)
            job_journal.resume(fingerprint)
        else:
            job_journal = JobJournal.create_in(output / "jobs", fingerprint)
            job_journal.start()
        progress = resolve_plain_progress(
            progress_mode,
            stream=sys.stderr,
            machine_result=as_json,
            command="judge.run",
        )
        with capture_sigint(cancellation):
            report = run_judges(
                sessions=session,
                output_directory=output,
                judges=selected,
                progress=progress,
                operation_id=job_journal.record.job_id,
                cancellation=cancellation,
                resume_results=resume_results,
                rerun_failed=rerun_failed,
                retry=retry,
            )
    except JobInterrupted as exc:
        interrupt_running_job(job_journal, exc)
        exit_interrupted(
            as_json=as_json,
            command="judge.run",
            interruption=exc,
        )
    except (JobJournalError, OSError, ValueError) as exc:
        fail_running_job(job_journal, exc, code="judge.configuration")
        exit_with_error(
            as_json=as_json,
            command="judge.run",
            code="judge.configuration",
            message=str(exc),
            exit_code=2,
        )
    except RuntimeError as exc:
        reraise_controlled_cli_exit(exc)
        fail_running_job(job_journal, exc, code="judge.execution")
        exit_with_error(
            as_json=as_json,
            command="judge.run",
            code="judge.execution",
            message=str(exc),
            exit_code=1,
        )
    report["preflight_plan_hash"] = plan.plan_hash
    report["job_journal"] = str(job_journal.path)
    report["resumed"] = resume is not None
    report["attempts"] = len(job_journal.record.attempts)
    if report.get("all_ok"):
        job_journal.succeed(report)
    else:
        job_journal.partial(report)
    for name, info in (report.get("judges") or {}).items():
        if as_json:
            continue
        status = "ok" if info.get("ok") else "FAIL"
        typer.echo(f"{name}: {status} → {info.get('output_dir')}")
        if not info.get("ok") and info.get("stderr_tail"):
            typer.echo(info["stderr_tail"][-500:], err=True)
    all_ok = bool(report.get("all_ok"))
    if as_json:
        emit_machine_result(
            "judge.run",
            report,
            status=(MachineResultStatus.SUCCEEDED if all_ok else MachineResultStatus.PARTIAL),
        )
    else:
        typer.echo(f"Plan: {plan.plan_hash}")
        typer.echo(f"Job:  {job_journal.path}")
    if not all_ok:
        raise typer.Exit(1)
