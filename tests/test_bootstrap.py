from __future__ import annotations

import re
from pathlib import Path

_ALLOW_SKIP = re.compile(r"--allow-skip [\"']([^\"']+)[\"']")
_SUPPORTED = ("3.11", "3.12", "3.13")


def _repository() -> Path:
    return Path(__file__).resolve().parents[1]


def test_pytest_can_import_repository_scripts() -> None:
    from scripts.generate_cli_help_snapshots import canonicalize_help

    assert canonicalize_help("ok  \n") == "ok\n"


def test_bootstrap_script_selects_supported_python_and_local_validation() -> None:
    bootstrap = (_repository() / "scripts" / "bootstrap.sh").read_text(encoding="utf-8")
    local_check = (_repository() / "scripts" / "check-local.sh").read_text(
        encoding="utf-8"
    )

    for version in _SUPPORTED:
        assert version in bootstrap

    assert "python3.14" not in bootstrap
    assert "prepend_local_pythons" in bootstrap
    assert "scripts/check-local.sh" in bootstrap
    assert set(_ALLOW_SKIP.findall(local_check))
