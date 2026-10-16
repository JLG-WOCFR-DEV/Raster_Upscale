"""Dispatch lightweight desktop probes before importing the application CLI."""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from importlib import import_module

from raster_upscale import __version__

_DESKTOP_GROUPS = {
    "runtime": ("raster_upscale.cli_commands.runtimes", "runtime_app"),
    "models": ("raster_upscale.cli_commands.models", "models_app"),
    "batch": ("raster_upscale.cli_commands.batches", "batch_app"),
    "recipe": ("raster_upscale.cli_commands.recipes", "recipe_app"),
    "export": ("raster_upscale.cli_commands.exports", "export_app"),
}


def run_cli(arguments: Sequence[str] | None = None, *, prog_name: str | None = None) -> None:
    values = list(sys.argv[1:] if arguments is None else arguments)
    if values == ["version"]:
        print(__version__)
        return
    if values == ["version", "--json"]:
        # Keep this probe stdlib-only: the Rust owner calls it before every
        # operation. Full parser validation remains in the fallback below.
        payload = {
            "schema_version": 1,
            "command": "version",
            "status": "succeeded",
            "result": {"version": __version__},
            "warnings": [],
            "error": None,
        }
        print(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
        return

    if values and values[0] in _DESKTOP_GROUPS:
        import typer

        module, attribute = _DESKTOP_GROUPS[values[0]]
        group = getattr(import_module(module), attribute)
        root = typer.Typer(no_args_is_help=True, pretty_exceptions_show_locals=False)
        root.add_typer(group, name=values[0])
        root(args=values, prog_name=prog_name)
        return

    from raster_upscale.cli import app

    app(args=values, prog_name=prog_name)
