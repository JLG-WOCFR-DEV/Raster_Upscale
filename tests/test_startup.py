from __future__ import annotations

import json
import subprocess
import sys

import pytest

from raster_upscale import __version__


@pytest.mark.parametrize("group", ["models", "batch", "recipe", "export", "runtime"])
def test_desktop_cli_groups_do_not_import_unrelated_root_commands(group: str) -> None:
    script = """
import importlib.abc, runpy, sys
class RefuseRootCLI(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == 'raster_upscale.cli':
            raise ImportError('group imported all root commands')
sys.meta_path.insert(0, RefuseRootCLI())
runpy.run_module('raster_upscale', run_name='__main__')
"""
    result = subprocess.run(
        [sys.executable, "-c", script, group, "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "Usage:" in result.stdout


@pytest.mark.parametrize("sidecar", [False, True])
@pytest.mark.parametrize("as_json", [False, True])
def test_version_probe_does_not_import_the_application_cli(sidecar: bool, as_json: bool) -> None:
    # The desktop owner probes the version before every operation. A probe must
    # not import benchmark/report/image dependencies just to read this constant.
    script = """
import importlib.abc, runpy, sys
class RefuseApplicationCLI(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == 'raster_upscale.cli':
            raise ImportError('version probe imported the entire application CLI')
sys.meta_path.insert(0, RefuseApplicationCLI())
module = sys.argv.pop(1)
runpy.run_module(module, run_name='__main__')
"""
    arguments = ["-m", "raster_upscale"] if sidecar else []
    module = "raster_upscale.desktop.sidecar" if sidecar else "raster_upscale"
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            script,
            module,
            *arguments,
            "version",
            *(["--json"] if as_json else []),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    if as_json:
        assert json.loads(result.stdout) == {
            "schema_version": 1,
            "command": "version",
            "status": "succeeded",
            "result": {"version": __version__},
            "warnings": [],
            "error": None,
        }
    else:
        assert result.stdout == f"{__version__}\n"


def test_sidecar_controller_handshake_does_not_import_the_application_cli() -> None:
    script = """
import importlib.abc, runpy, sys
class RefuseApplicationCLI(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname in {'raster_upscale.cli', 'raster_upscale.audition.runner', 'raster_upscale.audition.crop'}:
            raise ImportError('controller handshake imported application execution code')
sys.meta_path.insert(0, RefuseApplicationCLI())
sys.argv = ['sidecar', '-m', 'raster_upscale.desktop.controller']
runpy.run_module('raster_upscale.desktop.sidecar', run_name='__main__')
"""
    result = subprocess.run(
        [sys.executable, "-c", script], input="", capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout.splitlines()[0])["event"] == "hello"
