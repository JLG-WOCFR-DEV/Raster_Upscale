from __future__ import annotations

import sys
from pathlib import Path

import typer

from raster_upscale.benchmark.runner import BenchmarkRunner
from raster_upscale.benchmark.schema import CaseBenchmarkStatus
from raster_upscale.cli_support import (
    emit_machine_result,
    exit_interrupted,
    exit_with_error,
    handle_preflight,
    parse_parameters,
    validate_resume_job,
)
from raster_upscale.contracts.machine import MachineResultStatus
from raster_upscale.corpus.repository import CorpusError
from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted, capture_sigint
from raster_upscale.jobs.fingerprint import build_job_fingerprint
from raster_upscale.jobs.journal import JobJournalError, load_job_journal
from raster_upscale.manifests.repository import ManifestError
from raster_upscale.planning.preflight import build_benchmark_plan
from raster_upscale.progress import ProgressMode, resolve_plain_progress
from raster_upscale.runs.orchestrator import RunExecutionError

benchmark_app = typer.Typer(no_args_is_help=True)


@benchmark_app.command("run")
def run_benchmark(
    corpus_manifest: Path = typer.Option(
        ...,
        "--corpus",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
    ),
    model: str = typer.Option(..., "--model", "-m"),
    output_root: Path = typer.Option(Path("benchmarks"), "--output-root", "-o"),
    device: str = typer.Option("auto", "--device"),
    dtype: str = typer.Option("auto", "--dtype"),
    seed: int | None = typer.Option(42, "--seed"),
    model_path: Path | None = typer.Option(None, "--model-path", exists=True, dir_okay=False),
    family: list[str] | None = typer.Option(
        None, "--family", help="Repeatable family filter. Defaults to every family."
    ),
    case: list[str] | None = typer.Option(
        None, "--case", help="Repeatable exact corpus case id filter."
    ),
    limit: int | None = typer.Option(None, "--limit", min=1),
    param: list[str] | None = typer.Option(None, "--param"),
    continue_on_error: bool = typer.Option(True, "--continue-on-error/--fail-fast"),
    resume: Path | None = typer.Option(
        None,
        "--resume",
        exists=True,
        file_okay=False,
        dir_okay=True,
        readable=True,
        help="Resume this benchmark session after exact fingerprint verification.",
    ),
    rerun_failed: bool = typer.Option(
        False,
        "--rerun-failed",
        help="On resume, run failed cases again instead of retaining their result.",
    ),
    retry: int = typer.Option(
        0,
        "--retry",
        min=0,
        help="Retry failed benchmark cases up to N additional job attempts.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Validate and hash without mutation."),
    progress_mode: ProgressMode = typer.Option(
        ProgressMode.AUTO,
        "--progress",
        case_sensitive=False,
        help="Progress display: auto, plain, or off.",
    ),
    require_qualified: bool = typer.Option(
        False,
        "--require-qualified",
        help="Fail after model load unless resolved provenance is reproducibility-qualified.",
    ),
) -> None:
    """Run one model over a validated corpus and create an aggregate report."""
    try:
        parameters = parse_parameters(param or [])
        plan = build_benchmark_plan(
            corpus_manifest=corpus_manifest,
            model_id=model,
            output_root=output_root,
            device=device,
            dtype=dtype,
            seed=seed,
            parameters=parameters,
            model_path=model_path,
            families=family or None,
            case_ids=case or None,
            limit=limit,
            continue_on_error=continue_on_error,
            require_qualified=require_qualified,
        )
        fingerprint = build_job_fingerprint(plan)
        if resume is not None:
            if resume.expanduser().resolve().parent != output_root.expanduser().resolve():
                raise ValueError("resume session parent does not match the benchmark output root")
            validate_resume_job(resume / "job.json", fingerprint)
        if handle_preflight(plan, as_json=as_json, dry_run=dry_run):
            return
        progress = resolve_plain_progress(
            progress_mode,
            stream=sys.stderr,
            machine_result=as_json,
        )
        cancellation = CancellationToken()
        with capture_sigint(cancellation):
            session, session_directory = BenchmarkRunner().run(
                corpus_manifest=corpus_manifest,
                model_id=model,
                output_root=output_root,
                device=device,
                dtype=dtype,
                seed=seed,
                parameters=parameters,
                model_path=model_path,
                families=family or None,
                case_ids=case or None,
                limit=limit,
                continue_on_error=continue_on_error,
                preflight_plan_hash=plan.plan_hash,
                require_qualified=require_qualified,
                job_fingerprint=fingerprint,
                progress=progress,
                cancellation=cancellation,
                resume_session=resume,
                rerun_failed=rerun_failed,
                retry=retry,
            )
    except JobInterrupted as exc:
        exit_interrupted(
            as_json=as_json,
            command="benchmark.run",
            interruption=exc,
        )
    except (CorpusError, JobJournalError, ManifestError, OSError, ValueError) as exc:
        exit_with_error(
            as_json=as_json,
            command="benchmark.run",
            code="benchmark.configuration",
            message=str(exc),
            exit_code=2,
        )
    except RunExecutionError as exc:
        exit_with_error(
            as_json=as_json,
            command="benchmark.run",
            code="benchmark.execution",
            message=str(exc),
            details={"run_directory": str(exc.run_directory)},
            exit_code=1,
        )

    succeeded = sum(result.status is CaseBenchmarkStatus.SUCCEEDED for result in session.results)
    failed = len(session.results) - succeeded
    if as_json:
        emit_machine_result(
            "benchmark.run",
            {
                "session_id": session.session_id,
                "session_directory": str(session_directory),
                "succeeded": succeeded,
                "failed": failed,
                "status": "partial" if failed else "succeeded",
                "artifacts": {
                    name: str(session_directory / relative)
                    for name, relative in session.artifacts.items()
                },
                "schema_version": session.schema_version,
                "plan_hash": plan.plan_hash,
                "job_journal": str(session_directory / "job.json"),
                "reproducibility_status": session.reproducibility_status,
                "runtime": session.runtime.model_dump(mode="json"),
                "resumed": resume is not None,
                "attempts": len(load_job_journal(session_directory / "job.json").attempts),
            },
            status=(MachineResultStatus.PARTIAL if failed else MachineResultStatus.SUCCEEDED),
        )
        return
    typer.echo(f"Session:   {session.session_id}")
    typer.echo(f"Plan:      {plan.plan_hash}")
    typer.echo(f"Resumed:   {'yes' if resume is not None else 'no'}")
    typer.echo(f"Succeeded: {succeeded}")
    typer.echo(f"Failed:    {failed}")
    typer.echo(f"Provenance: {session.reproducibility_status}")
    if session.runtime.resolved is not None:
        typer.echo(
            "Runtime: "
            f"{session.runtime.resolved.framework} / "
            f"{session.runtime.resolved.provider} / "
            f"{session.runtime.resolved.device} / {session.runtime.resolved.dtype}"
        )
    else:
        typer.echo("Runtime: unverified")
    typer.echo(f"Report:    {session_directory / session.artifacts['report']}")
    typer.echo(f"Summary:   {session_directory / session.artifacts['summary']}")
    typer.echo(f"CSV:       {session_directory / session.artifacts['results_csv']}")


