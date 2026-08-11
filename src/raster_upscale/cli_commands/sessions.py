from __future__ import annotations

import json
from pathlib import Path

import typer

from raster_upscale.debug.session_inspect import (
    compare_sessions,
    format_compare_text,
    format_inspect_text,
    inspect_session,
)
from raster_upscale.storage import write_json_atomic

session_app = typer.Typer(no_args_is_help=True)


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
