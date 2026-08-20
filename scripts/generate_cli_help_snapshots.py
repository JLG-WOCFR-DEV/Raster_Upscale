#!/usr/bin/env python3
"""Regenerate deterministic top-level CLI help snapshots."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from typer.testing import CliRunner

from raster_upscale.cli import app

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "golden"
COMMANDS = (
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
)
ANSI_STYLE = re.compile(r"\x1b\[[0-9;]*m")


def canonicalize_help(content: str) -> str:
    """Remove terminal-only styles/padding while preserving help layout."""
    plain = ANSI_STYLE.sub("", content)
    return "\n".join(line.rstrip() for line in plain.splitlines()) + "\n"


def render_snapshots() -> dict[Path, str]:
    runner = CliRunner()
    snapshots: dict[Path, str] = {}
    for command in COMMANDS:
        result = runner.invoke(
            app,
            [command, "--help"],
            prog_name="raster-upscale",
        )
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
