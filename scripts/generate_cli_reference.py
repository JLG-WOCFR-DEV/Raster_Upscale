from __future__ import annotations

import argparse
import json
from collections.abc import Iterable
from enum import Enum
from pathlib import Path
from typing import Any

from typer.main import get_command

from raster_upscale.cli import app

DEFAULT_OUTPUT = Path("docs/CLI_REFERENCE.md")
REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def _command_children(command: Any) -> dict[str, Any]:
    children = getattr(command, "commands", None)
    return children if isinstance(children, dict) else {}


def _command_rows(command: Any, path: tuple[str, ...] = ()) -> Iterable[tuple[tuple[str, ...], Any]]:
    for name, child in _command_children(command).items():
        child_path = (*path, name)
        yield child_path, child
        yield from _command_rows(child, child_path)


def _clean_text(value: object | None) -> str:
    if value is None:
        return ""
    return " ".join(str(value).split())


def _escape_cell(value: object | None) -> str:
    text = _clean_text(value) or "—"
    return text.replace("|", "\\|")


def _format_default(value: object) -> str:
    if isinstance(value, Enum):
        return str(value.value)
    if isinstance(value, Path):
        if value.is_absolute():
            try:
                return value.resolve().relative_to(REPOSITORY_ROOT).as_posix()
            except ValueError:
                return value.as_posix()
        return value.as_posix()
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, (list, tuple, dict)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def _parameter_type(parameter: Any) -> str:
    parameter_type = parameter.type
    choices = getattr(parameter_type, "choices", None)
    if choices:
        return "choice: " + " | ".join(str(choice) for choice in choices)

    label = str(getattr(parameter_type, "name", "value"))
    minimum = getattr(parameter_type, "min", None)
    maximum = getattr(parameter_type, "max", None)
    bounds: list[str] = []
    if minimum is not None:
        operator = ">" if getattr(parameter_type, "min_open", False) else ">="
        bounds.append(f"{operator} {minimum}")
    if maximum is not None:
        operator = "<" if getattr(parameter_type, "max_open", False) else "<="
        bounds.append(f"{operator} {maximum}")
    if bounds:
        label += f" ({', '.join(bounds)})"
    if getattr(parameter, "multiple", False):
        label += ", repeatable"
    return label


def _parameter_name(parameter: Any) -> str:
    opts = [*getattr(parameter, "opts", ()), *getattr(parameter, "secondary_opts", ())]
    return ", ".join(str(option) for option in opts)


def _parameter_requirement(parameter: Any) -> str:
    if bool(parameter.required):
        return "required"
    if parameter.default is None:
        return "optional"
    return f"default: `{_format_default(parameter.default)}`"


def _usage(path: tuple[str, ...], command: Any) -> str:
    parts = ["raster-upscale", *path]
    arguments = [
        parameter
        for parameter in command.params
        if not _parameter_name(parameter).startswith("-")
    ]
    if any(_parameter_name(parameter).startswith("-") for parameter in command.params):
        parts.append("[OPTIONS]")
    for argument in arguments:
        name = str(argument.name).upper()
        parts.append(name if argument.required else f"[{name}]")
    if _command_children(command):
        parts.append("COMMAND")
    return " ".join(parts)


def render_cli_reference() -> str:
    root = get_command(app)
    rows = list(_command_rows(root))
    lines = [
        "# CLI reference",
        "",
        "This file is generated from the Typer command tree. Do not edit it manually; run",
        "`python scripts/generate_cli_reference.py` after changing the public CLI.",
        "",
        "## Command index",
        "",
        "| Command | Description |",
        "| --- | --- |",
    ]
    for path, command in rows:
        command_name = "raster-upscale " + " ".join(path)
        description = command.help or command.short_help
        lines.append(f"| `{_escape_cell(command_name)}` | {_escape_cell(description)} |")

    for path, command in rows:
        command_name = "raster-upscale " + " ".join(path)
        lines.extend(
            [
                "",
                f"## `{command_name}`",
                "",
                _clean_text(command.help or command.short_help) or "No description.",
                "",
                f"Usage: `{_usage(path, command)}`",
            ]
        )
        children = _command_children(command)
        if children:
            lines.extend(["", "Subcommands: " + ", ".join(f"`{name}`" for name in children)])
        if command.params:
            lines.extend(
                [
                    "",
                    "| Parameter | Type | Requirement | Description |",
                    "| --- | --- | --- | --- |",
                ]
            )
            for parameter in command.params:
                lines.append(
                    "| "
                    f"`{_escape_cell(_parameter_name(parameter))}` | "
                    f"{_escape_cell(_parameter_type(parameter))} | "
                    f"{_parameter_requirement(parameter)} | "
                    f"{_escape_cell(getattr(parameter, 'help', None))} |"
                )

    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the Raster_Upscale CLI reference.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    rendered = render_cli_reference()
    if args.check:
        if not args.output.is_file() or args.output.read_text(encoding="utf-8") != rendered:
            raise SystemExit(
                f"{args.output} is stale; run python scripts/generate_cli_reference.py"
            )
        return

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered, encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
