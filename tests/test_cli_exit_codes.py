from __future__ import annotations

import ast
import inspect
import json
from pathlib import Path

import pytest
from PIL import Image
from typer.testing import CliRunner

import raster_upscale.cli as cli_module
from raster_upscale.cli import app
from raster_upscale.jobs.cancellation import JobInterrupted


def test_cli_exit_calls_only_use_documented_taxonomy() -> None:
    tree = ast.parse(inspect.getsource(cli_module))
    exits = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "Exit"
    ]
    assert exits
    for call in exits:
        assert call.args
        code = call.args[0]
        if isinstance(code, ast.Constant):
            assert code.value in {1, 2}
        else:
            assert isinstance(code, ast.Name) and code.id == "exit_code"


def test_click_usage_errors_exit_two() -> None:
    result = CliRunner().invoke(app, ["version", "--unknown-option"])
    assert result.exit_code == 2


def test_machine_run_interruption_exits_130_and_is_retryable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "source.png"
    Image.new("RGB", (5, 4), (1, 2, 3)).save(source)

    def interrupt(*_args, **_kwargs):
        raise JobInterrupted(
            "fixture SIGINT",
            source="sigint",
            details={"run_directory": str(tmp_path / "partial-run")},
        )

    monkeypatch.setattr(cli_module.RunOrchestrator, "run", interrupt)
    result = CliRunner().invoke(
        app,
        [
            "run",
            "--model",
            "lanczos",
            "--input",
            str(source),
            "--scale",
            "2",
            "--device",
            "cpu",
            "--dtype",
            "uint8",
            "--json",
        ],
    )

    assert result.exit_code == 130
    payload = json.loads(result.stdout)
    assert payload["error"]["code"] == "run.interrupted"
    assert payload["error"]["retryable"] is True
    assert payload["error"]["details"]["source"] == "sigint"
