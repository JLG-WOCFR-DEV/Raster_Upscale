from __future__ import annotations

import sys
from pathlib import Path
from typing import Literal

import typer

from raster_upscale.benchmark.import_session import (
    CommercialChallengeDocument,
    export_commercial_challenge,
)
from raster_upscale.cli_support import emit_machine_result, exit_with_error, resolve_cli_conflict
from raster_upscale.conflicts import ConflictPolicy
from raster_upscale.contracts.machine import (
    MachineError,
    MachineResultEnvelope,
    MachineResultStatus,
    write_machine_result,
)
from raster_upscale.corpus.repository import load_corpus
from raster_upscale.deliveries.schema import DeliverySetRecord
from raster_upscale.deliveries.service import (
    build_delivery_plan,
    execute_delivery_plan,
    inspect_delivery_set,
    load_delivery_request,
)
from raster_upscale.export.nvidia import build_nvidia_export
from raster_upscale.export.transfer import build_rtx_transfer_pack
from raster_upscale.image.conversion16 import convert_native16
from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted, capture_sigint
from raster_upscale.progress import ProgressMode, resolve_plain_progress

export_app = typer.Typer(no_args_is_help=True)


@export_app.command("native16")
def export_native16(
    input_path: Path = typer.Option(
        ..., "--input", help="Native 16-bit PNG or ordinary TIFF/BigTIFF source."
    ),
    output_dir: Path = typer.Option(
        ...,
        "--output-dir",
        help="New directory for verified PNG/TIFF and a conversion receipt; never overwritten.",
    ),
    width: int = typer.Option(..., "--width", min=1, help="Exact target width in pixels."),
    height: int = typer.Option(..., "--height", min=1, help="Exact target height in pixels."),
    working_space: Literal["profile-encoded", "profile-linear-rgb"] = typer.Option(
        "profile-encoded",
        "--working-space",
        help="Experimental encoded or admitted same-profile linear RGB resampling.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """Experimentally convert/resample native16 pixels without an AI engine."""
    try:
        report = convert_native16(
            input_path, output_dir, width=width, height=height, working_space=working_space
        )
    except (OSError, ValueError, RuntimeError) as exc:
        exit_with_error(
            as_json=as_json,
            command="export.native16",
            code="native16.convert",
            message=str(exc),
            exit_code=2,
        )
    if as_json:
        emit_machine_result("export.native16", report)
    else:
        typer.echo(
            f"Experimental native16 conversion verified: {output_dir / 'native16-conversion.json'}"
        )
        typer.echo("PNG/TIFF only; no AI run, Library entry or destination ICC conversion.")


def _emit_delivery_record(
    command: str, record: DeliverySetRecord, directory: Path, *, as_json: bool
) -> None:
    result = {
        "record_path": str(directory / "delivery-set.json"),
        "record": record.model_dump(mode="json"),
    }
    status = (
        MachineResultStatus.SUCCEEDED
        if record.status == "succeeded"
        else MachineResultStatus.PARTIAL
        if record.status == "partial"
        else MachineResultStatus.FAILED
    )
    if as_json:
        write_machine_result(
            sys.stdout,
            MachineResultEnvelope(
                command=command,
                status=status,
                result=result,
                error=MachineError(
                    code="delivery.incomplete", message=record.error or "No delivery was completed"
                )
                if status is MachineResultStatus.FAILED
                else None,
            ),
        )
    else:
        typer.echo(f"Delivery set: {record.status}")
        typer.echo(f"Evidence: {directory / 'delivery-set.json'}")
        for item in record.items:
            typer.echo(
                f"  {item.id}: {item.status} — {item.delivery.path if item.delivery else item.error}"
            )
    if record.status != "succeeded":
        raise typer.Exit(130 if any(item.status == "cancelled" for item in record.items) else 1)


@export_app.command("deliveries")
def export_deliveries(
    request: Path = typer.Option(
        ..., "--request", help="Local delivery-set-request-v1 (8-bit) or v2 (native16) JSON document."
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Preview exact outputs without writing files."
    ),
    expected_plan_hash: str | None = typer.Option(
        None, "--expected-plan-hash", help="Required to execute the previously previewed plan."
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
    progress_mode: ProgressMode = typer.Option(
        ProgressMode.AUTO, "--progress", help="Progress display: auto, plain, jsonl, or off."
    ),
) -> None:
    """Export 1–8 deliveries from a verified run master, without inference."""
    command = "export.deliveries"
    try:
        if not dry_run and not expected_plan_hash:
            raise ValueError("preview with --dry-run, then supply --expected-plan-hash to execute")
        if dry_run and expected_plan_hash is not None:
            raise ValueError("use either --dry-run or --expected-plan-hash, not both")
        document = load_delivery_request(request)
        if dry_run:
            plan = build_delivery_plan(document)
            if as_json:
                emit_machine_result(
                    command, {"dry_run": True, "plan": plan.model_dump(mode="json")}
                )
            else:
                typer.echo(f"Plan: {plan.plan_hash}")
                for target in plan.intent.targets:
                    typer.echo(
                        f"  {target.destination} ({target.geometry.target_width} × {target.geometry.target_height}; {target.transform})"
                    )
                    for warning in target.warnings:
                        typer.echo(f"    Warning: {warning}")
                typer.echo(
                    "Dry-run only; no files written, no model loaded. Geometry is relative to the master."
                )
            return
        token = CancellationToken()
        progress = resolve_plain_progress(
            progress_mode, stream=sys.stderr, machine_result=as_json, command=command
        )
        with capture_sigint(token):
            record, directory = execute_delivery_plan(
                document,
                expected_plan_hash=expected_plan_hash or "",
                cancellation=token,
                progress=progress,
            )
    except (OSError, ValueError, JobInterrupted) as exc:
        exit_with_error(
            as_json=as_json,
            command=command,
            code="delivery.export",
            message=str(exc),
            exit_code=130 if isinstance(exc, JobInterrupted) else 2,
        )
    _emit_delivery_record(command, record, directory, as_json=as_json)


@export_app.command("inspect-deliveries")
def inspect_deliveries(
    directory: Path = typer.Argument(..., help="Directory containing delivery-set.json."),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """Inspect a delivery journal and verify completed files and source snapshots."""
    command = "export.inspect-deliveries"
    try:
        record = inspect_delivery_set(directory)
    except (OSError, ValueError, RuntimeError) as exc:
        exit_with_error(
            as_json=as_json, command=command, code="delivery.inspect", message=str(exc), exit_code=2
        )
    _emit_delivery_record(command, record, directory.resolve(), as_json=as_json)


@export_app.command("commercial-challenge")
def export_commercial_challenge_cmd(
    corpus: Path = typer.Option(
        Path("corpus/smoke-v0.2/corpus.json"),
        "--corpus",
        exists=True,
        file_okay=True,
        dir_okay=False,
    ),
    output: Path = typer.Option(
        Path("exports/commercial-challenge"),
        "--output",
        "-o",
    ),
    case: list[str] | None = typer.Option(
        None,
        "--case",
        help="Case ids (default: a compact photo+text+portrait set if present)",
    ),
    overwrite: bool = typer.Option(False, "--overwrite"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """Export corpus inputs for Topaz/Adobe/Upscayl; re-import with import-session."""
    case_ids = case
    if not case_ids:
        corpus_obj = load_corpus(corpus)
        preferred = [
            "clean-photo-01",
            "phone-jpeg-01",
            "portrait-01",
            "text-ui-document-01",
            "text-ui-document-02",
            "illustration-01",
            "archive-grain-01",
            "oversharpened-01",
        ]
        available = {item.id for item in corpus_obj.cases}
        case_ids = [case_id for case_id in preferred if case_id in available]
        if not case_ids:
            case_ids = [item.id for item in corpus_obj.cases[:8]]
    try:
        resolution = resolve_cli_conflict(output, on_conflict, overwrite=overwrite)
        if resolution.skipped:
            result = {
                "path": str(resolution.destination),
                "manifest_path": str(resolution.destination / "challenge.json"),
                "case_count": 0,
                "corpus_id": None,
                "challenge_id": None,
                "conflict_action": resolution.action.value,
                "skipped": True,
            }
            if as_json:
                emit_machine_result("export.commercial-challenge", result)
            else:
                typer.echo(f"Skipped existing challenge: {resolution.destination}")
            return
        path = export_commercial_challenge(
            corpus_manifest=corpus,
            output_directory=resolution.destination,
            case_ids=case_ids,
            overwrite=resolution.overwrites,
        )
    except (OSError, ValueError) as exc:
        exit_with_error(
            as_json=as_json,
            command="export.commercial-challenge",
            code="challenge.export",
            message=str(exc),
            exit_code=2,
        )
    document = CommercialChallengeDocument.model_validate_json(
        (path / "challenge.json").read_text(encoding="utf-8")
    )
    result = {
        "path": str(path),
        "manifest_path": str(path / "challenge.json"),
        "case_count": len(document.cases),
        "corpus_id": document.corpus_id,
        "challenge_id": document.challenge_id,
        "conflict_action": resolution.action.value,
        "skipped": False,
    }
    if as_json:
        emit_machine_result("export.commercial-challenge", result)
        return
    typer.echo(f"Challenge: {path}")
    typer.echo(f"Inputs:    {path / 'inputs'}")
    typer.echo(f"Outputs →  {path / 'outputs'}  (save {{case_id}}.png here)")
    typer.echo(
        "Then:      raster-upscale import-session --corpus … --results …/outputs --label 'Topaz…'"
    )


@export_app.command("nvidia")
def export_nvidia(
    output: Path = typer.Option(
        Path("exports"),
        "--output",
        "-o",
        help="Parent directory for the pack folder/ZIP",
    ),
    include_corpus: bool = typer.Option(
        True,
        "--corpus/--no-corpus",
        help="Include corpus/smoke-v0.2 if present",
    ),
    include_mac_context: bool = typer.Option(
        True,
        "--mac-context/--no-mac-context",
        help="Include Mac ranking rollup docs for comparison context",
    ),
    make_zip: bool = typer.Option(True, "--zip/--no-zip", help="Also write a .zip archive"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
) -> None:
    """Build a portable NVIDIA RTX pack (RUN_ME.ps1 + START.html button)."""
    repo = Path.cwd()
    if not (repo / "src" / "raster_upscale").is_dir():
        repo = Path(__file__).resolve().parents[3]

    try:
        result = build_nvidia_export(
            repo,
            output,
            include_corpus=include_corpus,
            include_mac_context=include_mac_context,
            make_zip=make_zip,
            on_conflict=on_conflict,
        )
    except OSError as exc:
        typer.echo(f"NVIDIA export failed: {exc}", err=True)
        raise typer.Exit(2) from exc

    if result.get("skipped"):
        typer.echo(f"Skipped existing pack: {result['pack_directory']}")
        return
    typer.echo(f"Pack:   {result['pack_directory']}")
    if result.get("zip"):
        typer.echo(f"ZIP:    {result['zip']}")
    typer.echo("Open:   START.html  →  bouton « Export / Test NVIDIA »")
    typer.echo("Or:     powershell -ExecutionPolicy Bypass -File .\\RUN_ME.ps1")
    typer.echo("Docs:   README_NVIDIA.md · docs/nvidia-export.md")


@export_app.command("rtx-transfer")
def export_rtx_transfer(
    full_frame_bundle: Path = typer.Option(
        ...,
        "--full-frame-bundle",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
    ),
    tiled_bundle: Path = typer.Option(
        ...,
        "--tiled-bundle",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
    ),
    evaluator_package: Path = typer.Option(
        ...,
        "--evaluator-package",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="Blind evaluator ZIP. Must not contain answer-key.json.",
    ),
    output: Path = typer.Option(
        Path("exports/rtx-4080-transfer-v1"),
        "--output",
        "-o",
    ),
    hardware_receipt: Path | None = typer.Option(
        None,
        "--hardware-receipt",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
    ),
    machine_summary: Path | None = typer.Option(
        None,
        "--machine-summary",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
    ),
    case: list[str] | None = typer.Option(
        None,
        "--case",
        help=(
            "Common case ids for a later cross-device output-quality comparison. "
            "Timings remain per host. Default: technical-seams."
        ),
    ),
    verify_bundles: bool = typer.Option(
        True,
        "--verify-bundles/--skip-verify",
        help="Verify evidence ZIPs before copy. Default: verify.",
    ),
) -> None:
    """Build the Mac-bound RTX evidence pack. No answer key, no winner."""
    try:
        manifest = build_rtx_transfer_pack(
            destination=output,
            full_frame_bundle=full_frame_bundle,
            tiled_bundle=tiled_bundle,
            evaluator_package=evaluator_package,
            hardware_receipt=hardware_receipt,
            machine_summary=machine_summary,
            common_cases=case or None,
            verify_bundles=verify_bundles,
        )
    except (FileExistsError, OSError, ValueError) as exc:
        typer.echo(f"RTX transfer export failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Pack:     {output}")
    typer.echo(f"Manifest: {output / 'transfer-manifest.json'}")
    typer.echo(f"Cases:    {', '.join(manifest.common_cases)}")
    typer.echo("Mac gate remains open. Do not copy answer-key.json.")
