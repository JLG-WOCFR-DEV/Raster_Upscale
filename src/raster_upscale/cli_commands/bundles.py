from __future__ import annotations

import json
from pathlib import Path

import typer

from raster_upscale.bundles.archive import (
    BundleError,
    audit_benchmark_session,
    create_session_bundle,
    extract_session_bundle,
    verify_session_bundle,
)
from raster_upscale.bundles.schema import BundlePrivacyProfile
from raster_upscale.cli_support import resolve_cli_conflict
from raster_upscale.conflicts import ConflictPolicy
from raster_upscale.export.transfer import verify_rtx_transfer_pack
from raster_upscale.storage import write_json_atomic

bundle_app = typer.Typer(no_args_is_help=True)


@bundle_app.command("audit")
def audit_bundle_source(
    session: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True, readable=True),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Audit one benchmark session before transfer or archival."""
    audit = audit_benchmark_session(session)
    if as_json:
        typer.echo(json.dumps(audit.model_dump(mode="json"), indent=2, ensure_ascii=False))
    else:
        typer.echo(f"Session:           {audit.session_id or 'unknown'}")
        typer.echo(f"Successful runs:   {audit.successful_runs}")
        typer.echo(f"Failed runs:       {audit.failed_runs}")
        typer.echo(f"Checked artifacts: {audit.checked_artifacts}")
        for warning in audit.warnings:
            typer.echo(f"Warning: {warning}", err=True)
        for error in audit.errors:
            typer.echo(f"Error: {error}", err=True)
    if audit.errors:
        raise typer.Exit(1)


@bundle_app.command("create")
def create_bundle(
    session: Path = typer.Option(
        ...,
        "--session",
        exists=True,
        file_okay=False,
        dir_okay=True,
        readable=True,
    ),
    output: Path = typer.Option(..., "--output", "-o"),
    privacy: BundlePrivacyProfile = typer.Option(
        BundlePrivacyProfile.STRUCTURED,
        "--privacy",
        help="Privacy profile: strict, structured, or none.",
    ),
    legacy_redact_paths: bool | None = typer.Option(
        None,
        "--redact-paths/--keep-paths",
        hidden=True,
    ),
    allow_incomplete: bool = typer.Option(False, "--allow-incomplete"),
    overwrite: bool = typer.Option(False, "--overwrite"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
) -> None:
    """Create a portable benchmark evidence ZIP without model weights."""
    try:
        requested_output = output if output.suffix.lower() == ".zip" else output.with_suffix(".zip")
        resolution = resolve_cli_conflict(requested_output, on_conflict, overwrite=overwrite)
        if resolution.skipped:
            typer.echo(f"Skipped existing bundle: {resolution.destination}")
            return
        manifest, path = create_session_bundle(
            session_directory=session,
            output_path=resolution.destination,
            privacy=privacy,
            redact_structured_paths=legacy_redact_paths,
            allow_incomplete=allow_incomplete,
            overwrite=resolution.overwrites,
        )
    except (BundleError, OSError, ValueError) as exc:
        typer.echo(f"Bundle creation failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Bundle:  {path}")
    typer.echo(f"Session: {manifest.session_id}")
    typer.echo(f"Files:   {len(manifest.files)}")
    typer.echo(f"Privacy: {manifest.privacy_profile.value} v{manifest.privacy_profile_version}")


@bundle_app.command("verify")
def verify_bundle(
    bundle: Path = typer.Argument(..., exists=True, file_okay=True, dir_okay=False, readable=True),
) -> None:
    """Verify archive safety, schema, declared members, sizes, and SHA-256 hashes."""
    try:
        manifest = verify_session_bundle(bundle)
    except (BundleError, OSError, ValueError) as exc:
        typer.echo(f"Bundle verification failed: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"Valid bundle: {manifest.bundle_id}")
    typer.echo(f"Session:      {manifest.session_id}")
    typer.echo(f"Files:        {len(manifest.files)}")


@bundle_app.command("verify-transfer")
def verify_transfer_pack(
    pack: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True, readable=True),
    receipt: Path = typer.Option(
        Path("evaluations/rtx-4080/transfer-verification.json"),
        "--receipt",
        help="Write the retained macOS verification receipt outside the transferred pack.",
    ),
) -> None:
    """Verify a blind RTX transfer pack on macOS and retain a receipt."""
    try:
        pack_root = pack.expanduser().resolve()
        receipt_path = receipt.expanduser().resolve()
        if receipt_path.is_relative_to(pack_root):
            raise ValueError("verification receipt must stay outside the transferred pack")
        if receipt_path.exists():
            raise FileExistsError(f"verification receipt already exists: {receipt_path}")
        verification = verify_rtx_transfer_pack(pack_root)
        write_json_atomic(receipt_path, verification.model_dump(mode="json"))
    except (FileExistsError, OSError, ValueError) as exc:
        typer.echo(f"RTX transfer verification failed: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"Verified pack:    {pack_root}")
    typer.echo(f"Evidence bundles: {len(verification.evidence_bundles)}")
    typer.echo(f"Receipt:          {receipt_path}")
    typer.echo("Mac gate remains open until blind votes are exported.")


@bundle_app.command("extract")
def extract_bundle(
    bundle: Path = typer.Option(
        ..., "--bundle", exists=True, file_okay=True, dir_okay=False, readable=True
    ),
    output: Path = typer.Option(..., "--output", "-o"),
    overwrite: bool = typer.Option(False, "--overwrite"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
) -> None:
    """Verify and safely extract a benchmark evidence bundle."""
    try:
        resolution = resolve_cli_conflict(output, on_conflict, overwrite=overwrite)
        if resolution.skipped:
            typer.echo(f"Skipped existing extraction: {resolution.destination}")
            return
        manifest, destination = extract_session_bundle(
            bundle_path=bundle,
            output_directory=resolution.destination,
            overwrite=resolution.overwrites,
        )
    except (BundleError, OSError, ValueError) as exc:
        typer.echo(f"Bundle extraction failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Extracted: {destination}")
    typer.echo(f"Session:   {manifest.session_id}")
