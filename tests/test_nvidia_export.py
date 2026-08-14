"""NVIDIA export pack builder."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from raster_upscale.cli import app
from raster_upscale.export.nvidia import build_nvidia_export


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
    assert result["zip"] and Path(result["zip"]).is_file()
    html = (pack / "START.html").read_text(encoding="utf-8")
    assert "Export / Test NVIDIA" in html
    assert "RUN_ME.ps1" in html
    run_me = (pack / "RUN_ME.ps1").read_text(encoding="utf-8")
    assert "install-pytorch-cuda.ps1" in run_me
    assert "--require-cuda" in run_me
    assert "function Invoke-Native" in run_me
    smoke = (pack / "scripts" / "rtx" / "realplksr-smoke.ps1").read_text(encoding="utf-8")
    assert "function Invoke-RasterUpscale" in smoke
    assert "--dtype bf16" in smoke
    assert "--dtype fp16" not in smoke


def test_cli_export_nvidia_help() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["export", "nvidia", "--help"])
    assert result.exit_code == 0
    assert "nvidia" in result.stdout.lower() or "NVIDIA" in result.stdout
