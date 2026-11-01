from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_MACOS = _ROOT / "scripts" / "macos"
_WORKAROUNDS = _MACOS / "rust-toolchain-workarounds.sh"
_DRIVER = _MACOS / "build-candidate.sh"


def _bash(script: str, *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "-c", script],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, **(env or {})},
    )


def _driver(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(_DRIVER), *args],
        capture_output=True,
        text=True,
        check=False,
        cwd=cwd,
        env={**os.environ, "RASTER_UPSCALE_PYTHON": sys.executable},
    )


def _fake_rustc(tmp_path: Path, version_line: str) -> dict[str, str]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    rustc = bin_dir / "rustc"
    rustc.write_text(f"#!/bin/sh\necho '{version_line}'\n", encoding="utf-8")
    rustc.chmod(0o755)
    return {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}


def test_strip_workaround_targets_only_the_affected_rustc() -> None:
    result = _bash(
        f"source '{_WORKAROUNDS}'; "
        "raster_rust_workaround_flags 'rustc 1.97.1 (8bab26f4f 2026-07-14)'; echo '|'; "
        "raster_rust_workaround_flags 'rustc 1.98.0 (0123abcd 2026-09-01)'; echo '|'"
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout == "-C strip=none\n|\n|\n"


def test_applying_the_workaround_keeps_existing_flags_without_duplicates(tmp_path: Path) -> None:
    env = _fake_rustc(tmp_path, "rustc 1.97.1 (8bab26f4f 2026-07-14)")
    result = _bash(
        f"source '{_WORKAROUNDS}'; RUSTFLAGS='-C debuginfo=1'; "
        f"raster_apply_rust_workarounds '{tmp_path}'; "
        f"raster_apply_rust_workarounds '{tmp_path}'; "
        'printf "%s\\n%s\\n%s\\n" "$RUSTFLAGS" "$RASTER_UPSCALE_RUSTC_VERSION" '
        '"$RASTER_UPSCALE_RUST_WORKAROUND_FLAGS"',
        env=env,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "-C debuginfo=1 -C strip=none",
        "rustc 1.97.1 (8bab26f4f 2026-07-14)",
        "-C strip=none",
    ]


def test_unaffected_rustc_leaves_rustflags_untouched(tmp_path: Path) -> None:
    env = _fake_rustc(tmp_path, "rustc 1.98.0 (0123abcd 2026-09-01)")
    result = _bash(
        f"source '{_WORKAROUNDS}'; unset RUSTFLAGS; "
        f"raster_apply_rust_workarounds '{tmp_path}'; "
        'printf "[%s][%s]\\n" "${RUSTFLAGS-unset}" "$RASTER_UPSCALE_RUST_WORKAROUND_FLAGS"',
        env=env,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout == "[unset][]\n"


def test_package_script_applies_and_records_the_rust_workaround() -> None:
    script = (_MACOS / "build-app.sh").read_text(encoding="utf-8")

    assert 'source "$ROOT/scripts/macos/rust-toolchain-workarounds.sh"' in script
    assert script.index("raster_apply_rust_workarounds") < script.index('tauri" build')
    assert '"toolchain"' in script
    assert "RASTER_UPSCALE_RUST_WORKAROUND_FLAGS" in script


def test_driver_refuses_an_unknown_revision(tmp_path: Path) -> None:
    work = tmp_path / "work"
    result = _driver("0" * 40, str(work))

    assert result.returncode == 2
    assert "révision inconnue" in result.stderr
    assert not work.exists()


def test_driver_refuses_an_existing_work_directory(tmp_path: Path) -> None:
    result = _driver("HEAD", str(tmp_path))

    assert result.returncode == 2
    assert "existe déjà" in result.stderr
    assert list(tmp_path.iterdir()) == []


def test_driver_refuses_a_revision_whose_lockfiles_differ(tmp_path: Path) -> None:
    root_commit = subprocess.run(
        ["git", "-C", str(_ROOT), "rev-list", "--max-parents=0", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()[-1]
    work = tmp_path / "work"
    result = _driver(root_commit, str(work))

    assert result.returncode == 2
    assert "non reproductibles" in result.stderr
    assert not work.exists()


def test_driver_resolves_a_relative_work_directory_before_building(tmp_path: Path) -> None:
    # Le build s'exécute depuis le worktree : un dossier relatif doit être résolu avant.
    (tmp_path / "relative").mkdir()
    result = _driver("HEAD", "relative", cwd=tmp_path)

    assert result.returncode == 2
    assert f"existe déjà : {tmp_path / 'relative'}" in result.stderr
