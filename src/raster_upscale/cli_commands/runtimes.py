from __future__ import annotations

import importlib.resources
import json
import sys
from pathlib import Path
from typing import Any

import typer

from raster_upscale.cli_support import emit_machine_result, exit_with_error
from raster_upscale.progress import ProgressMode, ProgressTracker, resolve_plain_progress
from raster_upscale.runtimes import seedvr2

runtime_app = typer.Typer(no_args_is_help=True)
seedvr2_app = typer.Typer(no_args_is_help=True)
runtime_app.add_typer(seedvr2_app, name="seedvr2")


def _resources(payload: Path | None) -> tuple[dict[str, Any], Path]:
    resources = importlib.resources.files("raster_upscale.runtime_assets")
    recipe = seedvr2.load_recipe(Path(str(resources.joinpath("seedvr2-macos-arm64.json"))))
    return recipe, payload if payload is not None else Path(str(resources.joinpath("payload")))


def _execute(
    action: str,
    root: Path,
    payload: Path | None,
    as_json: bool,
    progress: ProgressMode = ProgressMode.OFF,
    accepted_license_set: str | None = None,
    remove_downloads: bool = False,
) -> None:
    command = f"runtime.seedvr2.{action}"
    reporter = ProgressTracker(
        resolve_plain_progress(progress, stream=sys.stderr, machine_result=as_json, command=command)
    )
    current_phase: tuple[str, str] | None = None

    def report(phase: str, current: int, total: int, message: str) -> None:
        nonlocal current_phase
        identity = (phase, message)
        if identity != current_phase:
            current_phase = identity
            reporter.begin(
                "runtime." + phase,
                total=total,
                unit="bytes" if phase == "download" else "steps",
                message=message,
            )
        reporter.update(current, message=message)

    try:
        if action == "status":
            result = seedvr2.status(root)
        else:
            recipe, selected_payload = _resources(payload)
            if action == "remove":
                result = seedvr2.remove(root, recipe, remove_downloads=remove_downloads)
            elif action == "plan":
                result = seedvr2.prepared_plan(root, recipe, selected_payload)
            elif action == "prepare":
                result = seedvr2.prepare(root, recipe, selected_payload, report)
            else:
                result = seedvr2.install(
                    root,
                    recipe,
                    selected_payload,
                    accepted_license_set=accepted_license_set,
                    progress=report,
                )
    except KeyboardInterrupt:
        exit_with_error(
            as_json=as_json,
            command=command,
            code="runtime.cancelled",
            message="Opération interrompue ; les archives partielles vérifiables et le runtime précédent sont conservés.",
            exit_code=130,
        )
    except (seedvr2.RuntimeInstallError, OSError, ValueError) as error:
        exit_with_error(
            as_json=as_json,
            command=command,
            code="runtime.seedvr2-unavailable",
            message=str(error),
            exit_code=2,
        )
    if as_json:
        emit_machine_result(command, result)
    else:
        typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@seedvr2_app.command("plan")
def plan(
    root: Path = typer.Option(..., "--root"),
    payload: Path | None = typer.Option(
        None, "--payload", help="Dossier de roue embarquée pour le développement local."
    ),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Présenter tailles et notices sans installer ni accepter les licences."""
    _execute("plan", root, payload, as_json)


@seedvr2_app.command("prepare")
def prepare(
    root: Path = typer.Option(..., "--root"),
    payload: Path | None = typer.Option(None, "--payload"),
    as_json: bool = typer.Option(False, "--json"),
    progress: ProgressMode = typer.Option(ProgressMode.AUTO, "--progress"),
) -> None:
    """Télécharger et vérifier les archives, sans exécuter le nouveau Python."""
    _execute("prepare", root, payload, as_json, progress)


@seedvr2_app.command("install")
def install(
    root: Path = typer.Option(..., "--root"),
    accepted_license_set: str = typer.Option(..., "--accept-license-set"),
    payload: Path | None = typer.Option(None, "--payload"),
    as_json: bool = typer.Option(False, "--json"),
    progress: ProgressMode = typer.Option(ProgressMode.AUTO, "--progress"),
) -> None:
    """Installer hors ligne après l’acceptation explicite des notices présentées."""
    _execute("install", root, payload, as_json, progress, accepted_license_set)


@seedvr2_app.command("status")
def status(
    root: Path = typer.Option(..., "--root"), as_json: bool = typer.Option(False, "--json")
) -> None:
    """Vérifier le reçu du runtime géré indépendamment des poids."""
    _execute("status", root, None, as_json)


@seedvr2_app.command("remove")
def remove(
    root: Path = typer.Option(..., "--root"),
    remove_downloads: bool = typer.Option(False, "--remove-downloads"),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Retirer uniquement les instances gérées ; conserver les poids séparés."""
    _execute("remove", root, None, as_json, remove_downloads=remove_downloads)
