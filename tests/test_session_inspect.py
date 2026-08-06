"""Session inspect / compare debug helpers."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from PIL import Image, ImageDraw
from typer.testing import CliRunner

from raster_upscale.cli import app
from raster_upscale.debug.session_inspect import compare_sessions, inspect_session
from raster_upscale.runs.orchestrator import RunOrchestrator


def _pair(tmp: Path) -> tuple[Path, Path]:
    reference = Image.new("RGB", (64, 48), (240, 240, 235))
    draw = ImageDraw.Draw(reference)
    draw.rectangle((8, 8, 28, 36), fill=(20, 20, 120))
    ref = tmp / "ref.png"
    src = tmp / "src.png"
    reference.save(ref)
    reference.resize((32, 24), Image.Resampling.LANCZOS).save(src)
    return src, ref


def test_inspect_session_reports_coverage(tmp_path: Path) -> None:
    src, ref = _pair(tmp_path)
    # Minimal session: one lanczos run wrapped as fake session layout
    record, run_dir = RunOrchestrator().run(
        model_id="lanczos",
        source_path=src,
        output_root=tmp_path / "runs",
        scale=2,
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=1,
        parameters={},
        reference_path=ref,
    )
    session_dir = tmp_path / "session"
    session_dir.mkdir()
    # Place run under session
    rel = Path("runs") / run_dir.name
    dest = session_dir / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(run_dir, dest)
    session = {
        "session_id": "test-session",
        "model_id": "lanczos",
        "parameters": {},
        "completed_at": "2026-01-01T00:00:00Z",
        "results": [
            {
                "case_id": "case-01",
                "family": "clean-photo",
                "status": "succeeded",
                "run_directory": str(rel).replace("\\", "/"),
                "quality_metrics": dict(record.quality_metrics),
                "total_seconds": 0.1,
            }
        ],
    }
    (session_dir / "session.json").write_text(json.dumps(session), encoding="utf-8")

    report = inspect_session(session_dir)
    assert report["ok"] is True
    assert report["counts"]["succeeded"] == 1
    assert report["metric_coverage"]["reference_psnr_db"]["present"] == 1
    assert any("Redgradation" in s or "LPIPS" in s for s in report["suggestions"])


def test_compare_sessions_deltas(tmp_path: Path) -> None:
    left = tmp_path / "L"
    right = tmp_path / "R"
    for path, psnr in ((left, 30.0), (right, 28.0)):
        path.mkdir()
        (path / "session.json").write_text(
            json.dumps(
                {
                    "session_id": path.name,
                    "model_id": path.name.lower(),
                    "completed_at": "2026-01-01T00:00:00Z",
                    "results": [
                        {
                            "case_id": "a",
                            "family": "photo",
                            "status": "succeeded",
                            "quality_metrics": {"reference_psnr_db": psnr},
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
    report = compare_sessions(left, right, metrics=("reference_psnr_db",))
    assert report["shared_cases"] == 1
    delta = report["rows"][0]["metrics"]["reference_psnr_db"]["delta_right_minus_left"]
    assert delta == -2.0


def test_cli_session_inspect(tmp_path: Path) -> None:
    session = tmp_path / "s"
    session.mkdir()
    (session / "session.json").write_text(
        json.dumps(
            {
                "session_id": "cli",
                "model_id": "lanczos",
                "completed_at": "2026-01-01T00:00:00Z",
                "results": [],
            }
        ),
        encoding="utf-8",
    )
    runner = CliRunner()
    result = runner.invoke(app, ["session", "inspect", str(session)])
    assert result.exit_code == 0
    assert "Session inspect" in result.stdout
