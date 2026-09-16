from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import typer

from raster_upscale.cli_job_support import (
    campaign_resume_benchmarks,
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
from raster_upscale.jobs.schema import JobState
from raster_upscale.manifests.repository import ManifestError
from raster_upscale.planning.preflight import build_campaign_judge_plan, build_campaign_plan
from raster_upscale.progress import ProgressMode, resolve_plain_progress

campaign_app = typer.Typer(no_args_is_help=True)


@campaign_app.command("validate")
def campaign_validate(
    campaign: Path = typer.Argument(..., exists=True, file_okay=True, dir_okay=False),
) -> None:
    """Validate a campaign YAML/JSON manifest and corpus path."""
    from raster_upscale.campaign.io import CampaignError
    from raster_upscale.campaign.runner import validate_campaign_file

    try:
        manifest = validate_campaign_file(campaign)
    except (CampaignError, ManifestError, OSError, ValueError) as exc:
        typer.echo(f"Campaign invalid: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Campaign:   {manifest.id}")
    typer.echo(f"Title:      {manifest.title}")
    typer.echo(f"Corpus:     {manifest.corpus}")
    typer.echo(f"Benchmarks: {len(manifest.benchmarks)}")
    typer.echo(f"Judges:     {', '.join(manifest.judges)}")


@campaign_app.command("run")
def campaign_run(
    campaign: Path = typer.Argument(..., exists=True, file_okay=True, dir_okay=False),
    only: list[str] | None = typer.Option(
        None, "--only", help="Run only these benchmark ids (repeatable)"
    ),
    skip_judges: bool = typer.Option(
        False, "--skip-judges", help="Only run benchmarks, do not auto-judge"
    ),
    fail_fast: bool = typer.Option(False, "--fail-fast", help="Stop on first failed run"),
    resume: Path | None = typer.Option(
        None,
        "--resume",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="Resume from a campaign job.json after exact fingerprint verification.",
    ),
    rerun_failed: bool = typer.Option(
        False,
        "--rerun-failed",
        help="Run failed campaign benchmarks and failed cases again.",
    ),
    retry: int = typer.Option(
        0,
        "--retry",
        min=0,
        help="Retry failed benchmark cases up to N additional attempts.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Validate and hash without mutation."),
    progress_mode: ProgressMode = typer.Option(
        ProgressMode.AUTO,
        "--progress",
        case_sensitive=False,
        help="Progress display: auto, plain, jsonl, or off.",
    ),
) -> None:
    """Run campaign benchmarks (and judges unless --skip-judges)."""
    from raster_upscale.campaign.io import CampaignError
    from raster_upscale.campaign.runner import run_campaign_benchmarks, run_campaign_judges

    job_journal: JobJournal | None = None
    resume_benchmarks: dict[str, Any] | None = None
    resume_judges: dict[str, Any] | None = None
    cancellation = CancellationToken()
    try:
        plan = build_campaign_plan(
            campaign,
            only=only or None,
            skip_judges=skip_judges,
            fail_fast=fail_fast,
        )
        fingerprint = build_job_fingerprint(plan)
        if resume is not None:
            validate_resume_job(resume, fingerprint)
        if handle_preflight(plan, as_json=as_json, dry_run=dry_run):
            return
        job_root = Path(plan.intent.get("job_root") or campaign.parent / ".raster-upscale" / "jobs")
        if resume is not None:
            job_journal = JobJournal.open(resume)
            resume_benchmarks = campaign_resume_benchmarks(job_journal.record)
            resume_judges = resume_judge_results(job_journal.record)
            job_journal.resume(fingerprint)
        else:
            job_journal = JobJournal.create_in(job_root, fingerprint)
            job_journal.start()
        progress = resolve_plain_progress(
            progress_mode,
            stream=sys.stderr,
            machine_result=as_json,
            command="campaign.run",
        )
        with capture_sigint(cancellation):
            bench_report = run_campaign_benchmarks(
                campaign,
                only=only or None,
                continue_on_error=not fail_fast,
                benchmark_plan_hashes=dict(plan.intent["benchmark_plans"]),
                progress=progress,
                operation_id=job_journal.record.job_id,
                cancellation=cancellation,
                resume_benchmarks=resume_benchmarks,
                rerun_failed=rerun_failed,
                retry=retry,
            )
    except JobInterrupted as exc:
        interrupt_running_job(job_journal, exc)
        exit_interrupted(
            as_json=as_json,
            command="campaign.run",
            interruption=exc,
        )
    except (CampaignError, JobJournalError, ManifestError, OSError, ValueError) as exc:
        fail_running_job(
            job_journal,
            exc,
            code="campaign.configuration",
        )
        exit_with_error(
            as_json=as_json,
            command="campaign.run",
            code="campaign.configuration",
            message=str(exc),
            exit_code=2,
        )
    for bench_id, info in (bench_report.get("benchmarks") or {}).items():
        if as_json:
            continue
        if info.get("ok"):
            typer.echo(
                f"[{bench_id}] session={info.get('session_path')} "
                f"ok={info.get('succeeded')} fail={info.get('failed')}"
            )
        else:
            typer.echo(f"[{bench_id}] FAILED: {info.get('error')}", err=True)
    benchmarks_failed = any(
        not info.get("ok") or bool(info.get("failed"))
        for info in (bench_report.get("benchmarks") or {}).values()
    )
    if skip_judges:
        bench_report["preflight_plan_hash"] = plan.plan_hash
        bench_report["job_journal"] = str(job_journal.path)
        bench_report["resumed"] = resume is not None
        bench_report["attempts"] = len(job_journal.record.attempts)
        campaign_result = {"benchmarks": bench_report, "judges": None}
        if benchmarks_failed:
            job_journal.partial(campaign_result)
        else:
            job_journal.succeed(campaign_result)
        if as_json:
            emit_machine_result(
                "campaign.run",
                campaign_result,
                status=(
                    MachineResultStatus.PARTIAL
                    if benchmarks_failed
                    else MachineResultStatus.SUCCEEDED
                ),
            )
        if benchmarks_failed:
            raise typer.Exit(1)
        return
    overrides = {
        bench_id: Path(info["session_path"])
        for bench_id, info in (bench_report.get("benchmarks") or {}).items()
        if info.get("ok") and info.get("session_path")
    }
    if not overrides:
        job_journal.partial(
            {"benchmarks": bench_report, "judges": None},
            reason="no successful sessions were available for judges",
        )
        exit_with_error(
            as_json=as_json,
            command="campaign.run",
            code="campaign.no-successful-sessions",
            message="No successful sessions to judge.",
            details={"benchmarks": bench_report},
            exit_code=1,
        )
    try:
        with capture_sigint(cancellation):
            judge_report = run_campaign_judges(
                campaign,
                session_overrides=overrides,
                cancellation=cancellation,
                resume_results=resume_judges,
                rerun_failed=rerun_failed,
                retry=retry,
            )
    except JobInterrupted as exc:
        interrupt_running_job(
            job_journal,
            exc,
            details={"benchmarks": bench_report},
        )
        exit_interrupted(
            as_json=as_json,
            command="campaign.run",
            interruption=exc,
        )
    except CampaignError as exc:
        if job_journal.record.state is JobState.RUNNING:
            job_journal.partial(
                {"benchmarks": bench_report, "judges": None},
                reason=f"judge configuration failed: {exc}",
            )
        exit_with_error(
            as_json=as_json,
            command="campaign.run",
            code="campaign.judge-configuration",
            message=str(exc),
            exit_code=2,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        if job_journal.record.state is JobState.RUNNING:
            job_journal.partial(
                {"benchmarks": bench_report, "judges": None},
                reason=f"judge execution failed: {type(exc).__name__}: {exc}",
            )
        exit_with_error(
            as_json=as_json,
            command="campaign.run",
            code="campaign.judge-execution",
            message=str(exc),
            exit_code=1,
        )
    for name, info in (judge_report.get("judges") or {}).items():
        if as_json:
            continue
        status = "ok" if info.get("ok") else "FAIL"
        typer.echo(f"judge {name}: {status} → {info.get('output_dir')}")
    overall_failed = benchmarks_failed or not judge_report.get("all_ok")
    bench_report["job_journal"] = str(job_journal.path)
    bench_report["resumed"] = resume is not None
    bench_report["attempts"] = len(job_journal.record.attempts)
    campaign_result = {"benchmarks": bench_report, "judges": judge_report}
    if overall_failed:
        job_journal.partial(campaign_result)
    else:
        job_journal.succeed(campaign_result)
    if as_json:
        bench_report["preflight_plan_hash"] = plan.plan_hash
        emit_machine_result(
            "campaign.run",
            campaign_result,
            status=(
                MachineResultStatus.PARTIAL if overall_failed else MachineResultStatus.SUCCEEDED
            ),
        )
    else:
        typer.echo(f"Plan:    {plan.plan_hash}")
        typer.echo(f"Summary: {judge_report.get('summary_path')}")
    if overall_failed:
        raise typer.Exit(1)


@campaign_app.command("judge")
def campaign_judge(
    campaign: Path = typer.Argument(..., exists=True, file_okay=True, dir_okay=False),
    judge: list[str] | None = typer.Option(
        None, "--judge", help="Subset of judges (default: campaign list)"
    ),
    resume: Path | None = typer.Option(
        None,
        "--resume",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="Resume from a campaign judge job.json after fingerprint verification.",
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
    """Run automatic judges on latest sessions for a campaign."""
    from raster_upscale.campaign.io import CampaignError
    from raster_upscale.campaign.runner import run_campaign_judges

    job_journal: JobJournal | None = None
    resume_results: dict[str, Any] | None = None
    cancellation = CancellationToken()
    try:
        plan = build_campaign_judge_plan(campaign, judges=judge or None)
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
            job_journal = JobJournal.create_in(Path(plan.intent["job_root"]), fingerprint)
            job_journal.start()
        progress = resolve_plain_progress(
            progress_mode,
            stream=sys.stderr,
            machine_result=as_json,
            command="campaign.judge",
        )
        with capture_sigint(cancellation):
            report = run_campaign_judges(
                campaign,
                session_overrides={
                    key: Path(value) for key, value in dict(plan.intent["session_map"]).items()
                },
                judges=list(plan.intent["judges"]),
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
            command="campaign.judge",
            interruption=exc,
        )
    except (CampaignError, JobJournalError, ManifestError, OSError, ValueError) as exc:
        fail_running_job(job_journal, exc, code="campaign.judge-configuration")
        exit_with_error(
            as_json=as_json,
            command="campaign.judge",
            code="campaign.judge-configuration",
            message=str(exc),
            exit_code=2,
        )
    except RuntimeError as exc:
        reraise_controlled_cli_exit(exc)
        fail_running_job(job_journal, exc, code="campaign.judge-execution")
        exit_with_error(
            as_json=as_json,
            command="campaign.judge",
            code="campaign.judge-execution",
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
        typer.echo(f"judge {name}: {status} → {info.get('output_dir')}")
    if as_json:
        emit_machine_result(
            "campaign.judge",
            report,
            status=(
                MachineResultStatus.SUCCEEDED
                if report.get("all_ok")
                else MachineResultStatus.PARTIAL
            ),
        )
    else:
        typer.echo(f"Plan:    {plan.plan_hash}")
        typer.echo(f"Job:     {job_journal.path}")
        typer.echo(f"Summary: {report.get('summary_path')}")
    if not report.get("all_ok"):
        raise typer.Exit(1)

