from __future__ import annotations

import json
import sys
from pathlib import Path

import typer

from raster_upscale.cli_support import emit_machine_result, exit_with_error
from raster_upscale.contracts.machine import MachineResultStatus
from raster_upscale.manifests.repository import ManifestError
from raster_upscale.models.cache import ModelAssetError
from raster_upscale.progress import ProgressMode, ProgressTracker, resolve_plain_progress
from raster_upscale.services.backends import BackendCatalogService
from raster_upscale.services.models import (
    ModelAdmissionService,
    ModelAssetService,
    ModelCatalogService,
)

models_app = typer.Typer(no_args_is_help=True)


@models_app.command("list")
def list_models(
    cache_dir: Path | None = typer.Option(None, "--cache-dir"),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """List built-in model slots, runtime availability, and managed assets."""
    snapshot = ModelCatalogService(cache_dir).list()
    rows = [
        (
            entry.id,
            entry.status,
            str(entry.runtime_contract["framework"]),
            entry.asset_label,
            entry.runtime_label,
        )
        for entry in snapshot.models
    ]

    if as_json:
        emit_machine_result("models.list", snapshot.model_dump(mode="json"))
        return

    header = ("MODEL", "STATUS", "FRAMEWORK", "ASSET", "RUNTIME")
    widths = [max(len(row[index]) for row in rows + [header]) for index in range(len(header))]
    typer.echo("  ".join(value.ljust(widths[index]) for index, value in enumerate(header)))
    typer.echo("  ".join("-" * width for width in widths))
    for row in rows:
        typer.echo("  ".join(value.ljust(widths[index]) for index, value in enumerate(row)))


@models_app.command("backends")
def list_backends(
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """Probe declared inference backends without treating availability as qualification."""
    inventory = BackendCatalogService().inspect()
    if as_json:
        emit_machine_result("models.backends", inventory.model_dump(mode="json"))
        return

    rows = []
    for backend, probe in zip(
        inventory.catalog.backends,
        inventory.probe.backends,
        strict=True,
    ):
        available = sum(provider.status.value == "available" for provider in probe.providers)
        rows.append(
            (
                backend.id,
                backend.integration_status.value,
                backend.qualification_status.value,
                f"{available}/{len(probe.providers)}",
            )
        )
    header = ("BACKEND", "INTEGRATION", "QUALIFICATION", "PROVIDERS")
    widths = [max(len(row[index]) for row in rows + [header]) for index in range(len(header))]
    typer.echo("  ".join(value.ljust(widths[index]) for index, value in enumerate(header)))
    for row in rows:
        typer.echo("  ".join(value.ljust(widths[index]) for index, value in enumerate(row)))
    typer.echo(f"Bakeoff: {inventory.probe.bakeoff_status}")
    typer.echo(inventory.probe.selection_reason)


@models_app.command("admission")
def assess_model_admission(
    model_id: str = typer.Argument(..., help="Built-in manifest model id."),
    assessment: Path = typer.Option(
        ...,
        "--assessment",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="Strict YAML/JSON admission assessment.",
    ),
    output: Path | None = typer.Option(None, "--output", help="Optional JSON report path."),
    overwrite: bool = typer.Option(False, "--overwrite"),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """Evaluate evidence required before a model may enter product review."""
    try:
        service = ModelAdmissionService()
        report = service.evaluate(model_id, assessment)
        written = service.publish(report, output, overwrite=overwrite) if output else None
    except (ManifestError, OSError, ValueError) as exc:
        exit_with_error(
            as_json=as_json,
            command="models.admission",
            code="models.admission-invalid",
            message=str(exc),
            exit_code=2,
        )
    payload = {
        "report": report.model_dump(mode="json"),
        "output": str(written) if written else None,
    }
    if as_json:
        emit_machine_result("models.admission", payload)
    else:
        for check in report.checks:
            typer.echo(f"{check.status.value.upper():7}  {check.id}: {check.detail}")
        typer.echo(f"Outcome: {report.outcome}")
        typer.echo("Automatic admission: false")
        if written:
            typer.echo(f"Wrote: {written}")
    if report.outcome == "research-external-only":
        raise typer.Exit(1)


@models_app.command("validate")
def validate_models() -> None:
    """Validate every built-in model manifest."""
    try:
        count = ModelCatalogService().validate()
    except ManifestError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Validated {count} model manifests.")


@models_app.command("show")
def show_model(
    model_id: str = typer.Argument(..., help="Manifest model id."),
    cache_dir: Path | None = typer.Option(None, "--cache-dir"),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """Print a model manifest as JSON."""
    try:
        details = ModelCatalogService(cache_dir).show(model_id)
    except ManifestError as exc:
        exit_with_error(
            as_json=as_json,
            command="models.show",
            code="models.not-found",
            message=str(exc),
            exit_code=2,
        )
    manifest_payload = details.model.model_dump(mode="json")
    if as_json:
        emit_machine_result(
            "models.show",
            {
                "model": manifest_payload,
                "readiness": details.readiness.model_dump(mode="json"),
            },
        )
        return
    typer.echo(json.dumps(manifest_payload, indent=2, ensure_ascii=False))


@models_app.command("fetch")
def fetch_model(
    model_id: str = typer.Argument(..., help="Manifest model id."),
    accept_license: str | None = typer.Option(
        None,
        "--accept-license",
        help="Exact checkpoint licence identifier from the manifest.",
    ),
    cache_dir: Path | None = typer.Option(None, "--cache-dir"),
    force: bool = typer.Option(False, "--force"),
    resume: bool = typer.Option(
        True,
        "--resume/--restart",
        help="Resume a matching partial download or restart it from byte zero.",
    ),
) -> None:
    """Download one pinned checkpoint and verify its SHA-256 before installation."""
    try:
        service = ModelAssetService(cache_dir)
        context = service.fetch_context(model_id)
        typer.echo(f"Source:  {context.source}")
        typer.echo(f"Cache:   {context.cache}")
        result = service.fetch(
            model_id,
            accepted_license=accept_license,
            force=force,
            resume=resume,
        )
    except (ManifestError, ModelAssetError) as exc:
        typer.echo(f"Model fetch failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Installed: {result.path}")
    typer.echo(f"SHA-256:  {result.status.actual_sha256}")


@models_app.command("fetch-asset")
def fetch_model_asset(
    model_id: str = typer.Argument(..., help="Manifest model id."),
    asset_id: str = typer.Argument(..., help="Declared model asset id."),
    accept_license: str | None = typer.Option(
        None,
        "--accept-license",
        help="Exact asset licence identifier from the manifest.",
    ),
    cache_dir: Path | None = typer.Option(None, "--cache-dir"),
    force: bool = typer.Option(False, "--force"),
    resume: bool = typer.Option(
        True,
        "--resume/--restart",
        help="Resume a matching partial download or restart it from byte zero.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
    progress_mode: ProgressMode = typer.Option(
        ProgressMode.AUTO,
        "--progress",
        case_sensitive=False,
        help="Progress output: auto, plain, jsonl, or off.",
    ),
) -> None:
    """Download one pinned multi-asset file and verify it before publication."""
    command = "models.fetch-asset"
    try:
        service = ModelAssetService(cache_dir)
        context = service.fetch_asset_context(model_id, asset_id)
        reporter = resolve_plain_progress(
            progress_mode,
            stream=sys.stderr,
            machine_result=as_json,
            command=command,
        )
        tracker = ProgressTracker(reporter)
        tracker.begin(
            "download",
            total=context.size_bytes,
            unit="bytes",
            message=f"Downloading {context.asset_id}",
        )
        current = 0

        def update_progress(downloaded: int, _total: int | None) -> None:
            nonlocal current
            current = downloaded
            tracker.update(downloaded)

        result = service.fetch_asset(
            model_id,
            asset_id,
            accepted_license=accept_license,
            force=force,
            resume=resume,
            progress=update_progress,
        )
        if context.size_bytes is not None and current < context.size_bytes:
            tracker.update(context.size_bytes)
    except KeyboardInterrupt:
        exit_with_error(
            as_json=as_json,
            command=command,
            code="models.fetch-asset.interrupted",
            message="Model download interrupted; the valid partial file was kept.",
            retryable=True,
            exit_code=130,
        )
    except (ManifestError, ModelAssetError, ValueError) as exc:
        exit_with_error(
            as_json=as_json,
            command=command,
            code="models.fetch-asset-failed",
            message=str(exc),
            retryable=True,
            exit_code=2,
        )
    payload = {
        "model_id": model_id,
        "asset_id": asset_id,
        "path": str(result.path),
        "status": result.status.model_dump(mode="json"),
    }
    if as_json:
        emit_machine_result(command, payload)
    else:
        typer.echo(f"Installed: {result.path}")
        typer.echo(f"SHA-256:  {result.status.actual_sha256}")


@models_app.command("install")
def install_model(
    model_id: str = typer.Argument(..., help="Manifest model id."),
    file: Path = typer.Option(
        ...,
        "--file",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="Checkpoint already downloaded by the user.",
    ),
    accept_license: str | None = typer.Option(None, "--accept-license"),
    cache_dir: Path | None = typer.Option(None, "--cache-dir"),
    force: bool = typer.Option(False, "--force"),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """Install a local checkpoint only after size and SHA-256 verification."""
    try:
        result = ModelAssetService(cache_dir).install(
            model_id,
            file,
            accepted_license=accept_license,
            force=force,
        )
    except (ManifestError, ModelAssetError) as exc:
        exit_with_error(
            as_json=as_json,
            command="models.install",
            code="models.install-failed",
            message=str(exc),
            exit_code=2,
        )
    payload = {
        "model_id": model_id,
        "asset_id": "checkpoint",
        "path": str(result.path),
        "status": result.status.model_dump(mode="json"),
    }
    if as_json:
        emit_machine_result("models.install", payload)
    else:
        typer.echo(f"Installed: {result.path}")
        typer.echo(f"SHA-256:  {result.status.actual_sha256}")


@models_app.command("install-asset")
def install_model_asset(
    model_id: str = typer.Argument(..., help="Manifest model id."),
    asset_id: str = typer.Argument(..., help="Declared model asset id."),
    file: Path = typer.Option(
        ...,
        "--file",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
    ),
    accept_license: str | None = typer.Option(None, "--accept-license"),
    cache_dir: Path | None = typer.Option(None, "--cache-dir"),
    force: bool = typer.Option(False, "--force"),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """Install one declared multi-asset file after integrity verification."""
    try:
        result = ModelAssetService(cache_dir).install_asset(
            model_id,
            asset_id,
            file,
            accepted_license=accept_license,
            force=force,
        )
    except (ManifestError, ModelAssetError) as exc:
        exit_with_error(
            as_json=as_json,
            command="models.install-asset",
            code="models.install-asset-failed",
            message=str(exc),
            exit_code=2,
        )
    payload = {
        "model_id": model_id,
        "asset_id": asset_id,
        "path": str(result.path),
        "status": result.status.model_dump(mode="json"),
    }
    if as_json:
        emit_machine_result("models.install-asset", payload)
    else:
        typer.echo(f"Installed: {result.path}")
        typer.echo(f"SHA-256:  {result.status.actual_sha256}")


@models_app.command("verify")
def verify_model(
    model_id: str = typer.Argument(..., help="Manifest model id."),
    cache_dir: Path | None = typer.Option(None, "--cache-dir"),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """Verify the installed checkpoint size and SHA-256."""
    try:
        result = ModelAssetService(cache_dir).verify(model_id)
    except (ManifestError, ModelAssetError) as exc:
        exit_with_error(
            as_json=as_json,
            command="models.verify",
            code="models.verify-failed",
            message=str(exc),
            exit_code=2,
        )
    payload = {
        "model_id": model_id,
        "valid": result.valid,
        "statuses": [status.model_dump(mode="json") for status in result.statuses],
    }
    if as_json:
        emit_machine_result(
            "models.verify",
            payload,
            status=(
                MachineResultStatus.SUCCEEDED
                if result.valid
                else MachineResultStatus.PARTIAL
            ),
        )
    else:
        for status in result.statuses:
            typer.echo(f"State:    {status.state.value}")
            typer.echo(f"Path:     {status.path or 'unmanaged'}")
            typer.echo(f"Expected: {status.expected_sha256 or 'not pinned'}")
            typer.echo(f"Actual:   {status.actual_sha256 or 'not available'}")
            if status.reason:
                typer.echo(f"Reason:   {status.reason}", err=True)
    if not result.valid:
        raise typer.Exit(1)


@models_app.command("path")
def model_path(
    model_id: str = typer.Argument(..., help="Manifest model id."),
    cache_dir: Path | None = typer.Option(None, "--cache-dir"),
) -> None:
    """Print the verified path of an installed managed checkpoint."""
    try:
        path = ModelAssetService(cache_dir).verified_path(model_id)
    except (ManifestError, ModelAssetError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from exc
    typer.echo(str(path))


@models_app.command("remove")
def remove_model(
    model_id: str = typer.Argument(..., help="Manifest model id."),
    cache_dir: Path | None = typer.Option(None, "--cache-dir"),
    yes: bool = typer.Option(False, "--yes", help="Confirm checkpoint deletion."),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """Delete a managed checkpoint and its local receipt."""
    if not yes:
        exit_with_error(
            as_json=as_json,
            command="models.remove",
            code="models.remove-confirmation-required",
            message="Refusing to delete without --yes.",
            exit_code=2,
        )
    try:
        result = ModelAssetService(cache_dir).remove(model_id)
    except (ManifestError, ModelAssetError) as exc:
        exit_with_error(
            as_json=as_json,
            command="models.remove",
            code="models.remove-failed",
            message=str(exc),
            exit_code=2,
        )
    payload = {
        "model_id": model_id,
        "path": str(result.path),
        "removed": result.removed,
    }
    if as_json:
        emit_machine_result("models.remove", payload)
    else:
        typer.echo(f"Removed: {result.path}" if result.removed else f"Already absent: {result.path}")
