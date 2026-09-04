from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Literal, cast

import typer
from pydantic import ValidationError

from raster_upscale.audition import (
    AuditionExecutionCandidate,
    AuditionRunner,
    PixelRect,
)
from raster_upscale.cli_support import emit_machine_result, exit_interrupted, exit_with_error
from raster_upscale.contracts.machine import MachineResultStatus
from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted, capture_sigint
from raster_upscale.manifests.repository import ManifestError
from raster_upscale.progress import ProgressMode, resolve_plain_progress
from raster_upscale.runs.orchestrator import RunExecutionError

audition_app = typer.Typer(no_args_is_help=True)


@audition_app.command("run")
def run_audition(
    input_path: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="Source image used for every candidate.",
    ),
    cache_root: Path = typer.Option(
        ...,
        "--cache-root",
        help="Private local cache for crops, candidate outputs, and evidence.",
    ),
    scale: int = typer.Option(..., "--scale", help="Output scale: 2 or 4."),
    roi: str = typer.Option(
        ...,
        "--roi",
        metavar="X,Y,WIDTH,HEIGHT",
        help="Source-pixel comparison region, with edges between 32 and 1024 px.",
    ),
    candidate: list[str] = typer.Option(
        ...,
        "--candidate",
        help="Repeat 2–4 times with one AuditionExecutionCandidate JSON object.",
    ),
    context_pixels: int | None = typer.Option(
        None,
        "--context-pixels",
        min=16,
        max=128,
        help="Source pixels rendered around the selected region.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
    progress_mode: ProgressMode = typer.Option(
        ProgressMode.AUTO,
        "--progress",
        case_sensitive=False,
        help="Progress display: auto, plain, jsonl, or off.",
    ),
) -> None:
    """Compare 2–4 distinct local treatments on one bounded image region."""
    command = "audition.run"
    try:
        if scale not in {2, 4}:
            raise ValueError("--scale must be 2 or 4")
        scale_value = cast(Literal[2, 4], scale)
        rectangle = _parse_roi(roi)
        candidates = _parse_candidates(candidate)
        progress = resolve_plain_progress(
            progress_mode,
            stream=sys.stderr,
            machine_result=as_json,
            command=command,
        )
        cancellation = CancellationToken()
        with capture_sigint(cancellation):
            result = AuditionRunner().run(
                source=input_path,
                cache_root=cache_root,
                scale=scale_value,
                roi=rectangle,
                candidates=candidates,
                context_pixels=context_pixels,
                progress=progress,
                cancellation=cancellation,
            )
    except JobInterrupted as error:
        exit_interrupted(as_json=as_json, command=command, interruption=error)
    except (json.JSONDecodeError, ManifestError, OSError, ValidationError, ValueError) as error:
        exit_with_error(
            as_json=as_json,
            command=command,
            code="audition.configuration",
            message=str(error),
            exit_code=2,
        )
    except (RunExecutionError, RuntimeError) as error:
        exit_with_error(
            as_json=as_json,
            command=command,
            code="audition.execution",
            message=str(error),
            exit_code=1,
        )

    payload = result.model_dump(mode="json")
    machine_status = (
        MachineResultStatus.SUCCEEDED
        if result.status == "succeeded"
        else MachineResultStatus.PARTIAL
    )
    if as_json:
        emit_machine_result(command, payload, status=machine_status)
    else:
        typer.echo(f"Audition:  {result.audition_id}")
        typer.echo(f"Evidence:  {result.audition_directory}")
        typer.echo(f"Status:    {result.status}")
        for outcome in result.candidates:
            detail = outcome.output_path if outcome.status == "succeeded" else outcome.error
            typer.echo(f"  {outcome.label}: {outcome.status} · {detail}")
    if result.status == "failed":
        raise typer.Exit(1)


def _parse_roi(value: str) -> PixelRect:
    parts = value.split(",")
    if len(parts) != 4:
        raise ValueError("--roi must contain exactly X,Y,WIDTH,HEIGHT")
    try:
        x, y, width, height = (int(part) for part in parts)
    except ValueError as error:
        raise ValueError("--roi values must be integers") from error
    return PixelRect(x=x, y=y, width=width, height=height)


def _parse_candidates(values: list[str]) -> list[AuditionExecutionCandidate]:
    if not 2 <= len(values) <= 4:
        raise ValueError("--candidate must be repeated between 2 and 4 times")
    return [AuditionExecutionCandidate.model_validate_json(value) for value in values]
