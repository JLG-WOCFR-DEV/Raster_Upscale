"""Campaign load + judge runner smoke (no heavy models)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from PIL import Image, ImageDraw
from typer.testing import CliRunner

from raster_upscale.campaign import judge_runner
from raster_upscale.campaign.io import load_campaign
from raster_upscale.campaign.judge_runner import run_judges
from raster_upscale.cli import app
from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted
from raster_upscale.runs.orchestrator import RunOrchestrator


def test_judge_subprocesses_force_utf8_streams(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYTHONIOENCODING", "cp1252")
    monkeypatch.setenv("PYTHONUTF8", "0")

    environment = judge_runner._judge_subprocess_environment()

    assert environment["PYTHONIOENCODING"] == "utf-8"
    assert environment["PYTHONUTF8"] == "1"


def _tiny_session(root: Path, *, model: str, psnr: float) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    src = root / "src.png"
    ref = root / "ref.png"
    reference = Image.new("RGB", (64, 48), (200, 200, 200))
    ImageDraw.Draw(reference).rectangle((8, 8, 40, 40), fill=(10, 10, 120))
    reference.save(ref)
    reference.resize((32, 24)).save(src)
    record, run_dir = RunOrchestrator().run(
        model_id="lanczos",
        source_path=src,
        output_root=root / "runs",
        scale=2,
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=1,
        parameters={},
        reference_path=ref,
    )
    session_dir = root / "session"
    session_dir.mkdir()
    rel = Path("runs") / run_dir.name
    shutil.copytree(run_dir, session_dir / rel)
    run_path = session_dir / rel / "run.json"
    run_payload = json.loads(run_path.read_text(encoding="utf-8"))
    run_payload["context"].update({"case_id": "case-a", "family": "clean-photo"})
    run_path.write_text(json.dumps(run_payload), encoding="utf-8")
    qm = dict(record.quality_metrics)
    qm["reference_psnr_db"] = psnr
    (session_dir / "session.json").write_text(
        json.dumps(
            {
                "session_id": f"sess-{model}",
                # The run itself uses the lightweight Lanczos fixture. Keep the
                # session index consistent with that canonical run record; the
                # caller-provided name still gives each fixture a distinct id.
                "model_id": "lanczos",
                "parameters": {},
                "completed_at": "2026-01-01T00:00:00Z",
                "results": [
                    {
                        "case_id": "case-a",
                        "family": "clean-photo",
                        "status": "succeeded",
                        "run_id": record.run_id,
                        "run_directory": str(rel).replace("\\", "/"),
                        "quality_metrics": qm,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return session_dir


def test_load_campaign_yaml(tmp_path: Path) -> None:
    path = tmp_path / "c.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "id": "demo-campaign",
                "title": "Demo",
                "corpus": "corpus.json",
                "benchmarks": [
                    {
                        "id": "lanczos",
                        "model": "lanczos",
                        "output_root": "benchmarks/x",
                    }
                ],
                "judges": ["lpips", "scoreboard"],
            }
        ),
        encoding="utf-8",
    )
    campaign = load_campaign(path)
    assert campaign.id == "demo-campaign"
    assert campaign.benchmarks[0].model == "lanczos"


def test_judge_lpips_and_scoreboard(tmp_path: Path) -> None:
    a = _tiny_session(tmp_path / "A", model="mflux-seedvr2-3b", psnr=30.0)
    # patch model label via session already
    b = _tiny_session(tmp_path / "B", model="lanczos", psnr=25.0)
    # Ensure quality metrics include lpips keys for ranking from session
    for session in (a, b):
        data = json.loads((session / "session.json").read_text(encoding="utf-8"))
        for result in data["results"]:
            result["quality_metrics"]["reference_lpips_alex"] = (
                0.1 if "seed" in data["model_id"] else 0.4
            )
            result["quality_metrics"]["reference_dists"] = 0.2
            result["quality_metrics"]["reference_ssim"] = 0.9
        (session / "session.json").write_text(json.dumps(data), encoding="utf-8")
        # also run.json
        run_rel = data["results"][0]["run_directory"]
        run_path = session / run_rel / "run.json"
        run = json.loads(run_path.read_text(encoding="utf-8"))
        run["quality_metrics"].update(data["results"][0]["quality_metrics"])
        run_path.write_text(json.dumps(run), encoding="utf-8")

    out = tmp_path / "judges"
    updates = []
    report = run_judges(
        sessions=[a, b],
        output_directory=out,
        judges=["lpips", "scoreboard"],
        progress=updates.append,
        operation_id="judge-fixture",
    )
    assert report["judges"]["lpips"]["ok"] is True
    assert report["judges"]["scoreboard"]["ok"] is True
    assert (out / "scoreboard" / "scoreboard.md").is_file()
    assert [update.current for update in updates] == [0, 1, 2]
    assert updates[-1].event == "phase-completed"
    assert all(update.operation_id == "judge-fixture" for update in updates)


def test_judges_resume_reuses_only_unchanged_hashed_outputs(tmp_path: Path) -> None:
    first = _tiny_session(tmp_path / "resume-A", model="model-a", psnr=30.0)
    second = _tiny_session(tmp_path / "resume-B", model="model-b", psnr=25.0)
    output = tmp_path / "resume-judges"
    cancellation = CancellationToken()

    def cancel_after_lpips(update) -> None:
        if update.phase == "judges" and update.current == 1:
            cancellation.cancel("stop after lpips", source="test")

    with pytest.raises(JobInterrupted) as raised:
        run_judges(
            sessions=[first, second],
            output_directory=output,
            judges=["lpips", "redgradation"],
            progress=cancel_after_lpips,
            cancellation=cancellation,
        )
    completed = raised.value.details["completed_judges"]
    assert completed["lpips"]["artifacts_sha256"]

    resumed = run_judges(
        sessions=[first, second],
        output_directory=output,
        judges=["lpips", "redgradation"],
        resume_results=completed,
    )
    assert resumed["judges"]["lpips"]["reused"] is True
    assert resumed["judges"]["redgradation"]["reused"] is False

    lpips_artifact = next((output / "lpips").glob("*.json"))
    lpips_artifact.write_text("{}", encoding="utf-8")
    rerun = run_judges(
        sessions=[first, second],
        output_directory=output,
        judges=["lpips"],
        resume_results=resumed["judges"],
    )
    assert rerun["judges"]["lpips"]["reused"] is False


def test_judge_retry_preserves_each_subprocess_attempt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = tmp_path / "retry-session"
    session.mkdir()
    attempts = 0

    def flaky_command(
        command,
        *,
        cwd,
        output_directory,
        cancellation,
    ):
        nonlocal attempts
        attempts += 1
        return {
            "command": command,
            "exit_code": 0 if attempts == 3 else 1,
            "output_dir": str(output_directory),
            "stdout_tail": "",
            "stderr_tail": "transient" if attempts < 3 else "",
            "ok": attempts == 3,
        }

    monkeypatch.setattr(judge_runner, "_run_command", flaky_command)
    result = run_judges(
        sessions=[session],
        output_directory=tmp_path / "retry-output",
        judges=["lpips"],
        retry=2,
    )

    assert attempts == 3
    assert result["judges"]["lpips"]["ok"] is True
    assert [attempt["exit_code"] for attempt in result["judges"]["lpips"]["attempts"]] == [
        1,
        1,
        0,
    ]


def test_judge_subprocess_is_terminated_on_cancellation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    processes: list[subprocess.Popen[str]] = []
    original_popen = subprocess.Popen

    def record_process(*args, **kwargs):
        process = original_popen(*args, **kwargs)
        processes.append(process)
        return process

    monkeypatch.setattr(judge_runner.subprocess, "Popen", record_process)
    cancellation = CancellationToken()
    cancellation.cancel("stop judge", source="test")

    with pytest.raises(JobInterrupted, match="stop judge"):
        judge_runner._run_command(
            [sys.executable, "-c", "import time; time.sleep(60)"],
            cwd=tmp_path,
            output_directory=tmp_path / "judge",
            cancellation=cancellation,
        )

    assert len(processes) == 1
    assert processes[0].poll() is not None


def test_cli_judge_help() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["judge", "run", "--help"])
    assert result.exit_code == 0
    assert "lpips" in result.stdout.lower() or "session" in result.stdout.lower()


def test_campaign_run_skip_judges_exits_nonzero_when_a_benchmark_fails(
    tmp_path: Path,
    monkeypatch,
) -> None:
    campaign_path = tmp_path / "campaign.yaml"
    campaign_path.write_text("schema_version: 1\n", encoding="utf-8")

    from raster_upscale.planning.preflight import PreflightPlan

    monkeypatch.setattr(
        "raster_upscale.cli_commands.campaigns.build_campaign_plan",
        lambda *args, **kwargs: PreflightPlan(
            command="campaign.run",
            plan_hash="a" * 64,
            intent={"benchmark_plans": {}},
            checks=[],
            can_execute=True,
            estimated_output_bytes=0,
        ),
    )

    monkeypatch.setattr(
        "raster_upscale.campaign.runner.run_campaign_benchmarks",
        lambda *args, **kwargs: {
            "benchmarks": {
                "broken": {"ok": False, "error": "benchmark boom"},
            }
        },
    )

    result = CliRunner().invoke(
        app,
        ["campaign", "run", str(campaign_path), "--skip-judges"],
    )

    assert result.exit_code == 1
    assert "benchmark boom" in result.stderr
