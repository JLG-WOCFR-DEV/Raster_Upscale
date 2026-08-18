"""NVIDIA export pack builder."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from raster_upscale.cli import app
from raster_upscale.conflicts import ConflictError, ConflictPolicy
from raster_upscale.export import nvidia
from raster_upscale.export.nvidia import build_nvidia_export
from raster_upscale.measurement import SourceIdentityRecord, hash_source_tree


def test_build_nvidia_export_minimal(tmp_path: Path) -> None:
    # Use real repo root (test lives in repo)
    repo = Path(__file__).resolve().parents[1]
    out = tmp_path / "exports"
    result = build_nvidia_export(
        repo,
        out,
        include_corpus=False,
        include_mac_context=False,
        make_zip=True,
    )
    pack = Path(result["pack_directory"])
    assert (pack / "RUN_ME.ps1").is_file()
    assert (pack / "START.html").is_file()
    assert (pack / "README_NVIDIA.md").is_file()
    assert (pack / "EXPORT_MANIFEST.json").is_file()
    assert (pack / "src" / "raster_upscale" / "cli.py").is_file()
    assert (pack / "scripts" / "rtx" / "realplksr-smoke.ps1").is_file()
    assert (pack / "scripts" / "rtx" / "rtx-4080-day.ps1").is_file()
    assert (pack / "scripts" / "rtx" / "install-pytorch-cuda.ps1").is_file()
    assert (pack / "docs" / "rtx-4080-day.md").is_file()
    assert (pack / "docs" / "hardware-receipt-v1.md").is_file()
    assert result["zip"] and Path(result["zip"]).is_file()
    export_manifest = json.loads(
        (pack / "EXPORT_MANIFEST.json").read_text(encoding="utf-8")
    )
    assert export_manifest["schema_version"] == 2
    source_identity = SourceIdentityRecord.model_validate(
        export_manifest["source_identity"]
    )
    assert source_identity.package_tree_sha256
    assert export_manifest["payload_tree_sha256"] == hash_source_tree(
        pack,
        exclude_relative_paths=("EXPORT_MANIFEST.json",),
    )
    html = (pack / "START.html").read_text(encoding="utf-8")
    assert "Export / Test NVIDIA" in html
    assert "RUN_ME.ps1" in html
    run_me = (pack / "RUN_ME.ps1").read_text(encoding="utf-8")
    assert "install-pytorch-cuda.ps1" in run_me
    assert "--require-cuda" in run_me
    assert "function Invoke-Native" in run_me
    assert "System.Text.UTF8Encoding($false)" in run_me
    assert "Out-File -Encoding utf8" not in run_me
    assert "rtx-4080-day.ps1" in run_me
    assert "Invoke-Native $Python -m venv .venv" in run_me
    assert "Invoke-Native python -m venv .venv" not in run_me
    start = (pack / "START.html").read_text(encoding="utf-8")
    readme = (pack / "README_NVIDIA.md").read_text(encoding="utf-8")
    assert "doctor-nvidia.json" not in start + readme
    assert "evidence\\realplksr-smoke" not in start + readme
    assert "doctor-rtx-4080.json" in start + readme
    assert "evidence\\rtx-4080" in start + readme
    assert "Python 3.11 à 3.13" in start
    assert "3.14 non supporté" in start + readme
    smoke = (pack / "scripts" / "rtx" / "realplksr-smoke.ps1").read_text(encoding="utf-8")
    assert "function Invoke-RasterUpscale" in smoke
    assert "function Invoke-RasterUpscaleJson" in smoke
    assert "Get-LatestSession" not in smoke
    assert "--dtype bf16" in smoke
    assert "--dtype fp16" not in smoke
    day = (pack / "scripts" / "rtx" / "rtx-4080-day.ps1").read_text(encoding="utf-8")
    assert "System.Text.UTF8Encoding($false)" in day
    assert "Out-File -Encoding utf8" not in day
    assert "S10 requires repeated warm profiles" in day
    pisa = (pack / "scripts" / "pisasr" / "run-smoke.ps1").read_text(encoding="utf-8")
    assert "function Invoke-RasterUpscaleJson" in pisa
    assert "--fail-fast `\n    --json" in pisa.replace("\r\n", "\n")
    assert "Get-LatestSession" not in pisa


def test_nvidia_export_zip_publication_preserves_previous_zip_on_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FrozenDateTime:
        @classmethod
        def now(cls, tz=None):
            del cls, tz
            return datetime(2026, 8, 15, tzinfo=UTC)

    monkeypatch.setattr(nvidia, "datetime", FrozenDateTime)
    repo = Path(__file__).resolve().parents[1]
    out = tmp_path / "exports"
    first = build_nvidia_export(
        repo,
        out,
        include_corpus=False,
        include_mac_context=False,
        make_zip=True,
    )
    zip_path = Path(first["zip"])
    original = zip_path.read_bytes()

    def fail_write(*_args, **_kwargs) -> None:
        raise OSError("synthetic ZIP write failure")

    monkeypatch.setattr(nvidia.zipfile.ZipFile, "write", fail_write)
    with pytest.raises(OSError, match="synthetic ZIP write failure"):
        build_nvidia_export(
            repo,
            out,
            include_corpus=False,
            include_mac_context=False,
            make_zip=True,
            on_conflict=ConflictPolicy.OVERWRITE,
        )

    assert zip_path.read_bytes() == original


def test_nvidia_export_conflict_policy_covers_directory_and_sibling_zip(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FrozenDateTime:
        @classmethod
        def now(cls, tz=None):
            del cls, tz
            return datetime(2026, 8, 15, tzinfo=UTC)

    monkeypatch.setattr(nvidia, "datetime", FrozenDateTime)
    repo = Path(__file__).resolve().parents[1]
    out = tmp_path / "exports"
    out.mkdir()
    requested_zip = out / "raster-upscale-nvidia-20260815T000000Z.zip"
    requested_zip.write_bytes(b"existing ZIP sentinel")

    with pytest.raises(ConflictError, match="directory or sibling ZIP"):
        build_nvidia_export(
            repo,
            out,
            include_corpus=False,
            include_mac_context=False,
            make_zip=True,
        )
    assert requested_zip.read_bytes() == b"existing ZIP sentinel"

    renamed = build_nvidia_export(
        repo,
        out,
        include_corpus=False,
        include_mac_context=False,
        make_zip=True,
        on_conflict=ConflictPolicy.RENAME,
    )
    assert Path(renamed["pack_directory"]).name.endswith("-2")
    assert Path(renamed["zip"]).name.endswith("-2.zip")
    assert requested_zip.read_bytes() == b"existing ZIP sentinel"

    overwritten = build_nvidia_export(
        repo,
        out,
        include_corpus=False,
        include_mac_context=False,
        make_zip=True,
        on_conflict=ConflictPolicy.OVERWRITE,
    )
    assert Path(overwritten["zip"]) == requested_zip
    assert requested_zip.read_bytes() != b"existing ZIP sentinel"


def test_cli_export_nvidia_help() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["export", "nvidia", "--help"])
    assert result.exit_code == 0
    assert "nvidia" in result.stdout.lower() or "NVIDIA" in result.stdout
