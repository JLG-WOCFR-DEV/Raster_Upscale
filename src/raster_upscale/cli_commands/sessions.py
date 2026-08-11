from __future__ import annotations

import json
from pathlib import Path

import typer

from raster_upscale.cli_support import emit_machine_result, exit_with_error
from raster_upscale.conflicts import (
    ConflictError,
    ConflictPolicy,
    normalize_conflict_policy,
)
from raster_upscale.debug.session_inspect import (
    compare_sessions,
    format_compare_text,
    format_inspect_text,
    inspect_session,
)
from raster_upscale.services.workspaces import ComparisonWorkspaceService, WorkspaceError
from raster_upscale.storage import write_json_atomic

session_app = typer.Typer(no_args_is_help=True)


@session_app.command("workspace")
def session_workspace(
    session: list[Path] = typer.Option(
        ...,
        "--session",
        exists=True,
        file_okay=False,
        dir_okay=True,
        readable=True,
        help="Repeat for two to four completed benchmark sessions.",
    ),
    output: Path = typer.Option(
        Path("comparison-workspace"),
        "--output",
        "-o",
        help="Portable workspace directory.",
    ),
    family: list[str] | None = typer.Option(
        None,
        "--family",
        help="Keep a family (repeatable).",
    ),
    case: list[str] | None = typer.Option(
        None,
        "--case",
        help="Keep an exact case id (repeatable).",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Validate and print the plan without writing files.",
    ),
    overwrite: bool = typer.Option(False, "--overwrite", help="Legacy overwrite alias."),
    on_conflict: ConflictPolicy = typer.Option(
        ConflictPolicy.FAIL,
        "--on-conflict",
        help="Destination policy: fail, skip, rename, or overwrite.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """Create a portable, static workspace for two to four benchmark sessions."""
    try:
        policy = normalize_conflict_policy(on_conflict, legacy_overwrite=overwrite)
        result = ComparisonWorkspaceService().create(
            session_directories=session,
            output=output,
            on_conflict=policy,
            families=family or None,
            case_ids=case or None,
            dry_run=dry_run,
        )
    except (ConflictError, WorkspaceError, OSError, ValueError) as exc:
        exit_with_error(
            as_json=as_json,
            command="session.workspace",
            code="session.workspace.configuration",
            message=str(exc),
            exit_code=2,
        )
    payload = {
        "dry_run": result.dry_run,
        "skipped": result.skipped,
        "destination": str(result.destination),
        "conflict_action": result.plan.conflict_action.value,
        "source_sessions": [str(path) for path in result.plan.source_sessions],
        "selected_cases": result.plan.selected_cases,
        "shared_case_count": result.plan.shared_case_count,
        "workspace_id": result.workspace.workspace_id if result.workspace else None,
        "artifacts": (
            {
                "viewer": str(result.destination / "index.html"),
                "manifest": str(result.destination / "workspace.json"),
            }
            if result.workspace
            else {}
        ),
    }
    if as_json:
        emit_machine_result("session.workspace", payload)
        return
    if result.skipped:
        typer.echo(f"Skipped existing workspace: {result.destination}")
        return
    if result.dry_run:
        typer.echo(f"Workspace plan: {result.plan.shared_case_count} shared case(s)")
        typer.echo(f"Destination:    {result.destination}")
        typer.echo("Dry-run only; no files were written.")
        return
    typer.echo(f"Workspace: {result.workspace.workspace_id if result.workspace else 'unknown'}")
    typer.echo(f"Cases:     {result.plan.shared_case_count}")
    typer.echo(f"Viewer:    {result.destination / 'index.html'}")
    typer.echo(f"Manifest:  {result.destination / 'workspace.json'}")


@session_app.command("inspect")
def session_inspect(
    session_directory: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=False,
        dir_okay=True,
        readable=True,
        help="Benchmark session directory containing session.json",
    ),
    case: str | None = typer.Option(None, "--case", help="Restrict to one case_id"),
    as_json: bool = typer.Option(False, "--json", help="Emit full JSON report"),
    output: Path | None = typer.Option(
        None,
        "--output",
        "-o",
        help="Write JSON report to this path (in addition to stdout summary)",
    ),
    no_logs: bool = typer.Option(False, "--no-logs", help="Skip worker stdout/stderr tails"),
) -> None:
    """Debug a benchmark session: health, artifacts, metric coverage, suggestions."""
    report = inspect_session(
        session_directory,
        case_id=case,
        include_log_tails=not no_logs,
    )
    if output is not None:
        output = output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(output, report)
        typer.echo(f"Wrote {output}", err=True)
    if as_json:
        typer.echo(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        typer.echo(format_inspect_text(report), nl=False)
    if report.get("errors") or (report.get("counts") or {}).get("failed"):
        raise typer.Exit(1)


@session_app.command("compare")
def session_compare(
    left: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True),
    right: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True),
    metric: list[str] | None = typer.Option(
        None,
        "--metric",
        help="Quality metric key to diff (repeatable). Defaults to PSNR/SSIM/LPIPS/OCR/redgrad.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit full JSON report"),
    output: Path | None = typer.Option(None, "--output", "-o", help="Write JSON to path"),
) -> None:
    """Diff quality metrics on shared cases between two sessions (debug A/B)."""
    report = compare_sessions(
        left,
        right,
        metrics=tuple(metric) if metric else None,
    )
    if output is not None:
        output = output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(output, report)
        typer.echo(f"Wrote {output}", err=True)
    if as_json:
        typer.echo(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        typer.echo(format_compare_text(report), nl=False)
    if report.get("left_errors") or report.get("right_errors"):
        raise typer.Exit(1)
