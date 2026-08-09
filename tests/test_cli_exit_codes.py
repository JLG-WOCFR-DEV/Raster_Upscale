from __future__ import annotations

import ast
import inspect

from typer.testing import CliRunner

import raster_upscale.cli as cli_module
from raster_upscale.cli import app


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
