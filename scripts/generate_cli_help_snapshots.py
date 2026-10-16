#!/usr/bin/env python3
"""Regenerate deterministic top-level CLI help snapshots."""

from __future__ import annotations

import argparse
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

# Portly and some CI shells export FORCE_COLOR=1; Rich then wraps help one token
# earlier than a plain terminal. Snapshots must not depend on that.
os.environ["NO_COLOR"] = "1"
os.environ.pop("FORCE_COLOR", None)
os.environ["COLUMNS"] = "79"

import typer.rich_utils
from typer.testing import CliRunner

from raster_upscale.cli import app

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "golden"
COMMANDS = (
    "audition",
    "models",
    "recipe",
    "bundle",
    "evaluation",
    "session",
    "export",
    "corpus",
    "batch",
    "benchmark",
    "campaign",
    "judge",
    "runtime",
)
ANSI_STYLE = re.compile(r"\x1b\[[0-9;]*m")
# Windows Rich substitutes ROUNDED panels with SQUARE and may shrink width by 1.
BOX_CORNERS = str.maketrans({"╭": "┌", "╮": "┐", "╰": "└", "╯": "┘"})
HORIZONTAL_FILL = re.compile(r"─{2,}")
TRAILING_BEFORE_RIGHT_BORDER = re.compile(r"[ \t]+(?=[│┐┘]$)")
SNAPSHOT_WIDTH = 79


@contextmanager
def deterministic_help_layout() -> Iterator[None]:
    """Use one explicit width on every host, including legacy Windows consoles."""
    previous = typer.rich_utils.MAX_WIDTH
    typer.rich_utils.MAX_WIDTH = SNAPSHOT_WIDTH
    try:
        yield
    finally:
        typer.rich_utils.MAX_WIDTH = previous


def canonicalize_help(content: str) -> str:
    """Remove terminal-only styles, box variants, and width padding."""
    plain = ANSI_STYLE.sub("", content).translate(BOX_CORNERS)
    lines: list[str] = []
    for raw in plain.splitlines():
        line = HORIZONTAL_FILL.sub("─", raw)
        line = TRAILING_BEFORE_RIGHT_BORDER.sub(" ", line)
        lines.append(line.rstrip())
    return "\n".join(lines) + "\n"


def render_help(command: str):
    """Render one stable public-help snapshot across macOS, Linux and Windows."""
    with deterministic_help_layout():
        return CliRunner().invoke(
            app,
            [command, "--help"],
            prog_name="raster-upscale",
        )


def render_snapshots() -> dict[Path, str]:
    snapshots: dict[Path, str] = {}
    for command in COMMANDS:
        result = render_help(command)
        if result.exit_code != 0:
            raise SystemExit(f"{command} --help failed: {result.output}")
        snapshots[GOLDEN / f"{command}-help.txt"] = canonicalize_help(result.stdout)
    return snapshots


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    stale: list[Path] = []
    for path, content in render_snapshots().items():
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != content:
                stale.append(path)
        else:
            path.write_text(content, encoding="utf-8")
            print(path.relative_to(ROOT))
    if stale:
        names = ", ".join(str(path.relative_to(ROOT)) for path in stale)
        raise SystemExit(f"CLI help snapshots are stale: {names}")


if __name__ == "__main__":
    main()
