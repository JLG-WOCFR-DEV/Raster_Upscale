from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Literal, cast

import typer

from raster_upscale import __version__
from raster_upscale.benchmark.schema import CaseBenchmarkStatus
from raster_upscale.cli_commands.auditions import audition_app
from raster_upscale.cli_commands.batches import batch_app
from raster_upscale.cli_commands.benchmarks import benchmark_app
from raster_upscale.cli_commands.bundles import bundle_app
from raster_upscale.cli_commands.campaigns import campaign_app
from raster_upscale.cli_commands.corpora import corpus_app
from raster_upscale.cli_commands.evaluations import evaluation_app
from raster_upscale.cli_commands.exports import export_app
from raster_upscale.cli_commands.judges import judge_app
from raster_upscale.cli_commands.models import models_app
from raster_upscale.cli_commands.recipes import recipe_app
from raster_upscale.cli_commands.runtimes import runtime_app
from raster_upscale.cli_commands.sessions import session_app
from raster_upscale.cli_support import (
    emit_machine_result as _emit_machine_result,
)
from raster_upscale.cli_support import (
    exit_interrupted as _exit_interrupted,
)
from raster_upscale.cli_support import (
    exit_with_error as _exit_with_error,
)
from raster_upscale.cli_support import (
    handle_preflight as _handle_preflight,
)
from raster_upscale.cli_support import (
    parse_parameters as _parse_parameters,
)
from raster_upscale.jobs.cancellation import (
    CancellationToken,
    JobInterrupted,
    capture_sigint,
)
from raster_upscale.jobs.fingerprint import build_job_fingerprint
from raster_upscale.manifests.repository import ManifestError
from raster_upscale.planning.preflight import (
    build_run_plan,
)
from raster_upscale.progress import ProgressMode, resolve_plain_progress
from raster_upscale.reporting.html import build_report
from raster_upscale.runs.importer import ExternalResultImporter
from raster_upscale.runs.orchestrator import RunExecutionError, RunOrchestrator
from raster_upscale.runs.schema import RunRecord
from raster_upscale.services.diagnostics import inspect_environment
from raster_upscale.storage import write_json_atomic

app = typer.Typer(no_args_is_help=True, pretty_exceptions_show_locals=False)
app.add_typer(models_app, name="models")
app.add_typer(audition_app, name="audition")
app.add_typer(corpus_app, name="corpus")
app.add_typer(benchmark_app, name="benchmark")
app.add_typer(batch_app, name="batch")
app.add_typer(recipe_app, name="recipe")
app.add_typer(evaluation_app, name="evaluation")
app.add_typer(bundle_app, name="bundle")
app.add_typer(session_app, name="session")
app.add_typer(campaign_app, name="campaign")
app.add_typer(judge_app, name="judge")
app.add_typer(export_app, name="export")
app.add_typer(runtime_app, name="runtime")


@app.command()
def version(
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """Print the Raster_Upscale version."""
    if as_json:
        _emit_machine_result("version", {"version": __version__})
        return
    typer.echo(__version__)


@app.command()
def doctor(
    as_json: bool = typer.Option(False, "--json", help="Emit machine-readable JSON."),
    require_cuda: bool = typer.Option(
        False,
        "--require-cuda",
        help="Exit with code 2 when PyTorch cannot use CUDA.",
    ),
) -> None:
    """Inspect the local Python, accelerators, and automatic-judge readiness."""
    report = inspect_environment()
    result = report.model_dump(mode="json")

    if as_json:
        typer.echo(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        typer.echo(f"Raster_Upscale {result['raster_upscale']}")
        typer.echo(f"Python      {result['python']} · {result['executable']}")
        typer.echo(f"Platform    {result['os']} {result['os_release']} · {result['machine']}")
        typer.echo(f"Model cache {result['model_cache']}")
        typer.echo("Packages")
        for name, value in result["packages"].items():
            typer.echo(f"  {name:<16} {value or 'not installed'}")
        typer.echo("Accelerators")
        for name, value in result["accelerators"].items():
            typer.echo(f"  {name:<20} {value}")
        source = result["source_identity"]
        revision = source.get("git_revision") or source.get("package_tree_sha256") or "unknown"
        dirty = source.get("git_dirty")
        dirty_label = " · dirty" if dirty is True else ""
        typer.echo(
            f"Source       {source['status']} · {source['source_mode']} · "
            f"{revision[:12]}{dirty_label}"
        )
        typer.echo("Hardware receipts")
        for receipt in result["hardware_receipts"]:
            scope = receipt.get("scope") or "unknown"
            resolved_device = receipt["runtime"].get("resolved_device") or "unresolved"
            typer.echo(
                f"  {receipt['backend_family']:<8} {receipt['status']:<10} "
                f"{scope} · {resolved_device} · {receipt['receipt_sha256'][:12]}"
            )
        for error in result["hardware_receipt_errors"]:
            typer.echo(f"  error    {error}")
        judges = result["judges"]
        typer.echo(f"Automatic judges  {judges.get('ready_count')}/{judges.get('total')} ready")
        for name, info in (judges.get("judges") or {}).items():
            flag = "ready" if info.get("ready") else "missing"
            typer.echo(f"  {name:<22} {flag:<8} {info.get('detail', '')}")

    if require_cuda and not result["accelerators"]["cuda_available"]:
        typer.echo(
            "CUDA is required but unavailable. On Windows, run "
            r"scripts\rtx\install-pytorch-cuda.ps1, then retry.",
            err=True,
        )
        raise typer.Exit(2)


@app.command("run")
def run_model(
    model: str = typer.Option(..., "--model", "-m", help="Model manifest id."),
    input_path: Path = typer.Option(
        ..., "--input", "-i", exists=True, file_okay=True, dir_okay=False, readable=True
    ),
    output_root: Path = typer.Option(Path("runs"), "--output-root", "-o"),
    scale: float | None = typer.Option(None, "--scale", min=0.01),
    target_width: int | None = typer.Option(None, "--target-width", min=1),
    target_height: int | None = typer.Option(None, "--target-height", min=1),
    reference: Path | None = typer.Option(
        None,
        "--reference",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="Optional target-resolution ground truth image.",
    ),
    device: str = typer.Option("auto", "--device"),
    dtype: str = typer.Option("auto", "--dtype"),
    seed: int | None = typer.Option(42, "--seed"),
    model_path: Path | None = typer.Option(None, "--model-path", exists=True, dir_okay=False),
    param: list[str] | None = typer.Option(
        None,
        "--param",
        help="Repeatable model parameter in key=value form. JSON values are accepted.",
    ),
    report: bool = typer.Option(True, "--report/--no-report"),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Validate and hash without mutation."),
    progress_mode: ProgressMode = typer.Option(
        ProgressMode.AUTO,
        "--progress",
        case_sensitive=False,
        help="Progress display: auto, plain, jsonl, or off.",
    ),
) -> None:
    """Execute one reproducible model run."""
    if scale is None and target_width is None and target_height is None:
        scale = 4.0
    try:
        parameters = _parse_parameters(param or [])
        plan = build_run_plan(
            model_id=model,
            source_path=input_path,
            output_root=output_root,
            scale=scale,
            target_width=target_width,
            target_height=target_height,
            device=device,
            dtype=dtype,
            seed=seed,
            parameters=parameters,
            model_path=model_path,
            reference_path=reference,
        )
        if _handle_preflight(plan, as_json=as_json, dry_run=dry_run):
            return
        progress = resolve_plain_progress(
            progress_mode,
            stream=sys.stderr,
            machine_result=as_json,
            command="run",
        )
        cancellation = CancellationToken()
        with capture_sigint(cancellation):
            record, run_directory = RunOrchestrator().run(
                model_id=model,
                source_path=input_path,
                output_root=output_root,
                scale=scale,
                target_width=target_width,
                target_height=target_height,
                device=device,
                dtype=dtype,
                seed=seed,
                parameters=parameters,
                model_path=model_path,
                reference_path=reference,
                context={"preflight_plan_hash": plan.plan_hash},
                generate_report=report,
                job_fingerprint=build_job_fingerprint(plan),
                progress=progress,
                cancellation=cancellation,
            )
    except JobInterrupted as exc:
        _exit_interrupted(as_json=as_json, command="run", interruption=exc)
    except (ManifestError, ValueError) as exc:
        _exit_with_error(
            as_json=as_json,
            command="run",
            code="run.configuration",
            message=str(exc),
            exit_code=2,
        )
    except RunExecutionError as exc:
        _exit_with_error(
            as_json=as_json,
            command="run",
            code="run.execution",
            message=str(exc),
            details={"run_directory": str(exc.run_directory)},
            exit_code=1,
        )

    output_path = run_directory / record.artifacts["output"]
    if as_json:
        result: dict[str, Any] = {
            "run_id": record.run_id,
            "run_directory": str(run_directory),
            "status": record.status.value,
            "output": str(output_path),
            "report": (
                str(run_directory / record.artifacts["report"])
                if "report" in record.artifacts
                else None
            ),
            "quality_metrics": record.quality_metrics,
            "schema_version": record.schema_version,
            "plan_hash": plan.plan_hash,
            "job_journal": str(run_directory / "job.json"),
            "reproducibility_status": record.reproducibility_status,
            "runtime": record.runtime.model_dump(mode="json"),
        }
        _emit_machine_result("run", result)
        return
    typer.echo(f"Run:    {record.run_id}")
    typer.echo(f"Plan:   {plan.plan_hash}")
    typer.echo(f"Output: {output_path}")
    typer.echo(f"Provenance: {record.reproducibility_status}")
    if record.runtime.resolved is not None:
        resolved_runtime = record.runtime.resolved
        typer.echo(
            "Runtime: "
            f"{resolved_runtime.framework} / {resolved_runtime.provider} / "
            f"{resolved_runtime.device} / {resolved_runtime.dtype}"
        )
    else:
        typer.echo("Runtime: unverified")
    if record.quality_metrics:
        typer.echo(
            "Metrics: "
            + ", ".join(f"{key}={value}" for key, value in record.quality_metrics.items())
        )
    if "report" in record.artifacts:
        typer.echo(f"Report: {run_directory / record.artifacts['report']}")


@app.command("import-session")
def import_session_cmd(
    corpus_manifest: Path = typer.Option(
        ...,
        "--corpus",
        exists=True,
        file_okay=True,
        dir_okay=False,
        help="Corpus manifest used to produce the external outputs",
    ),
    results_dir: Path = typer.Option(
        ...,
        "--results",
        exists=True,
        file_okay=False,
        dir_okay=True,
        help="Directory of upscaled images named {case_id}.png",
    ),
    label: str = typer.Option(..., "--label", help="e.g. 'Topaz Photo AI · Standard'"),
    output_root: Path = typer.Option(
        Path("benchmarks/external-imports"),
        "--output-root",
        "-o",
    ),
    application: str | None = typer.Option(None, "--application"),
    application_version: str | None = typer.Option(None, "--application-version"),
    model_name: str | None = typer.Option(None, "--model-name"),
    case: list[str] | None = typer.Option(None, "--case", help="Restrict to case ids"),
    require_all: bool = typer.Option(
        False, "--require-all", help="Fail if any case is missing an output"
    ),
    param: list[str] | None = typer.Option(None, "--param"),
) -> None:
    """Import a folder of commercial upscaler outputs as one benchmark session."""
    from raster_upscale.benchmark.import_session import import_external_session

    try:
        session, session_dir = import_external_session(
            corpus_manifest=corpus_manifest,
            results_dir=results_dir,
            output_root=output_root,
            label=label,
            application=application,
            application_version=application_version,
            model_name=model_name,
            case_ids=case or None,
            parameters=_parse_parameters(param or []),
            require_all=require_all,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        typer.echo(f"Import session failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    ok = sum(1 for r in session.results if r.status is CaseBenchmarkStatus.SUCCEEDED)
    fail = len(session.results) - ok
    typer.echo(f"Session:   {session.session_id}")
    typer.echo(f"Directory: {session_dir}")
    typer.echo(f"Succeeded: {ok}")
    typer.echo(f"Failed:    {fail}")
    typer.echo(f"Model id:  {session.model_id}")
    typer.echo("Next: raster-upscale judge run --session THIS --session LAB_SESSION --lpips --ocr")


@app.command("import-challenge")
def import_challenge_cmd(
    challenge: Path = typer.Option(
        ...,
        "--challenge",
        exists=True,
        file_okay=False,
        dir_okay=True,
        help="Commercial challenge directory containing challenge.json and outputs/",
    ),
    application: str = typer.Option(..., "--application"),
    application_version: str = typer.Option(..., "--application-version"),
    model_name: str = typer.Option(..., "--model-name"),
    preset: str = typer.Option(..., "--preset"),
    execution_mode: str = typer.Option(
        ...,
        "--execution-mode",
        help="Where inference ran: local or cloud",
    ),
    output_color_space: str = typer.Option(
        ...,
        "--output-color-space",
        help="Declared output color space, e.g. sRGB IEC61966-2.1",
    ),
    output_root: Path = typer.Option(
        Path("benchmarks/external-imports"),
        "--output-root",
        "-o",
    ),
    param: list[str] | None = typer.Option(None, "--param"),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """Validate and import a complete commercial challenge with a replay receipt."""
    from raster_upscale.benchmark.import_session import (
        CommercialImportMetadata,
        import_commercial_challenge,
    )

    try:
        metadata = CommercialImportMetadata(
            application=application,
            application_version=application_version,
            model_name=model_name,
            preset=preset,
            execution_mode=cast(Literal["local", "cloud"], execution_mode),
            output_color_space=output_color_space,
            parameters=_parse_parameters(param or []),
        )
        session, session_dir, receipt = import_commercial_challenge(
            challenge_directory=challenge,
            output_root=output_root,
            metadata=metadata,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        _exit_with_error(
            as_json=as_json,
            command="import-challenge",
            code="challenge.import",
            message=str(exc),
            exit_code=2,
        )
    succeeded = sum(
        1 for result in session.results if result.status is CaseBenchmarkStatus.SUCCEEDED
    )
    result = {
        "session_id": session.session_id,
        "session_path": str(session_dir),
        "model_id": session.model_id,
        "challenge_id": receipt.challenge_id,
        "application": metadata.application,
        "application_version": metadata.application_version,
        "model_name": metadata.model_name,
        "preset": metadata.preset,
        "execution_mode": metadata.execution_mode,
        "output_color_space": metadata.output_color_space,
        "succeeded": succeeded,
        "failed": len(session.results) - succeeded,
        "receipt_path": str(session_dir / session.artifacts["commercial_import_receipt"]),
    }
    if as_json:
        _emit_machine_result("import-challenge", result)
        return
    typer.echo(f"Session:   {session.session_id}")
    typer.echo(f"Directory: {session_dir}")
    typer.echo(f"Imported:  {succeeded}/{len(session.results)}")
    typer.echo(f"Receipt:   {result['receipt_path']}")
    typer.echo("Next: create a blind evaluation before revealing engine identities")


@app.command("import-result")
def import_result(
    input_path: Path = typer.Option(
        ..., "--input", "-i", exists=True, file_okay=True, dir_okay=False, readable=True
    ),
    result_path: Path = typer.Option(
        ..., "--result", exists=True, file_okay=True, dir_okay=False, readable=True
    ),
    label: str = typer.Option(..., "--label", help="Display label for the external result."),
    output_root: Path = typer.Option(Path("runs"), "--output-root", "-o"),
    reference: Path | None = typer.Option(
        None,
        "--reference",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
    ),
    application: str | None = typer.Option(None, "--application"),
    application_version: str | None = typer.Option(None, "--application-version"),
    model_name: str | None = typer.Option(None, "--model-name"),
    param: list[str] | None = typer.Option(None, "--param"),
) -> None:
    """Import an output created by Topaz or another external application."""
    try:
        parameters = _parse_parameters(param or [])
        record, run_directory = ExternalResultImporter().import_result(
            source_path=input_path,
            result_path=result_path,
            output_root=output_root,
            label=label,
            reference_path=reference,
            application=application,
            application_version=application_version,
            model_name=model_name,
            parameters=parameters,
        )
    except (OSError, ValueError) as exc:
        typer.echo(f"Import failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Imported run: {record.run_id}")
    typer.echo(f"Report:       {run_directory / record.artifacts['report']}")


@app.command("report")
def regenerate_report(
    run_directory: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True),
) -> None:
    """Regenerate the standalone report for an existing successful run."""
    record_path = run_directory / "run.json"
    if not record_path.is_file():
        typer.echo(f"Missing {record_path}", err=True)
        raise typer.Exit(2)
    record = RunRecord.model_validate_json(record_path.read_text(encoding="utf-8"))
    if record.status.value != "succeeded":
        typer.echo("Only successful runs can be reported.", err=True)
        raise typer.Exit(2)
    report_path = build_report(run_directory, record)
    record.artifacts["report"] = report_path.relative_to(run_directory).as_posix()
    write_json_atomic(record_path, record.model_dump(mode="json"))
    typer.echo(str(report_path))


if __name__ == "__main__":
    app()
