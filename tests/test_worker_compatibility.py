from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest


def _python_310_command() -> list[str] | None:
    configured = os.environ.get("RASTER_UPSCALE_PISASR_PYTHON")
    if configured:
        executable = Path(configured)
        if not executable.is_file():
            pytest.fail(
                "RASTER_UPSCALE_PISASR_PYTHON is configured but its Python 3.10 "
                f"executable is absent: {executable}"
            )
        return [str(executable)]

    if os.name == "nt" and shutil.which("py"):
        return ["py", "-3.10"]
    executable = shutil.which("python3.10")
    return [executable] if executable else None


def _assert_python_310(command: list[str]) -> None:
    version = subprocess.run(
        [*command, "-c", "import sys; print(f'{sys.version_info[0]}.{sys.version_info[1]}')"],
        check=False,
        capture_output=True,
        text=True,
        timeout=20,
    )
    if version.returncode != 0:
        launcher_error = version.stderr.lower()
        if command[:2] == ["py", "-3.10"] and any(
            message in launcher_error
            for message in (
                "not installed",
                "could not find",
                "unable to find",
                "no suitable python runtime",
            )
        ):
            pytest.skip("Python 3.10 is not installed for the py launcher")
        pytest.fail(
            "configured Python 3.10 probe failed:\n"
            f"stdout: {version.stdout}\n"
            f"stderr: {version.stderr}"
        )
    assert version.stdout.strip() == "3.10", (
        "RASTER_UPSCALE_PISASR_PYTHON must point to Python 3.10; "
        f"the probe reported {version.stdout.strip()!r}"
    )


def test_pisasr_worker_imports_under_python_310_when_available() -> None:
    command = _python_310_command()
    if command is None:
        pytest.skip(
            "Python 3.10 is not configured via RASTER_UPSCALE_PISASR_PYTHON "
            "and no python3.10 executable is available"
        )
    _assert_python_310(command)

    project_root = Path(__file__).resolve().parents[1]
    environment = os.environ.copy()
    source_root = str(project_root / "src")
    existing_pythonpath = environment.get("PYTHONPATH")
    environment["PYTHONPATH"] = (
        source_root
        if not existing_pythonpath
        else os.pathsep.join((source_root, existing_pythonpath))
    )
    probe = subprocess.run(
        [
            *command,
            str(project_root / "scripts" / "pisasr" / "probe_import.py"),
        ],
        check=False,
        capture_output=True,
        text=True,
        cwd=project_root,
        env=environment,
        timeout=30,
    )
    assert probe.returncode == 0, (
        "Python 3.10 could not import the manifest schema and PiSA worker:\n"
        f"stdout: {probe.stdout}\n"
        f"stderr: {probe.stderr}"
    )
