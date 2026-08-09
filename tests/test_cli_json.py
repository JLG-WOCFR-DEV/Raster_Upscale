from __future__ import annotations

import json
from pathlib import Path

from PIL import Image
from typer.testing import CliRunner

from raster_upscale import __version__
from raster_upscale.cli import app
from raster_upscale.corpus.generate import generate_smoke_corpus


def _payload(result) -> dict:
    assert result.exception is None, result.output
    assert result.stderr == ""
    lines = result.stdout.splitlines()
    assert len(lines) == 1
    return json.loads(lines[0])


def test_version_and_models_have_stable_machine_envelopes() -> None:
    runner = CliRunner()
    human_version = runner.invoke(app, ["version"])
    assert human_version.exit_code == 0
    assert human_version.stdout == f"{__version__}\n"
    version = _payload(runner.invoke(app, ["version", "--json"]))
    assert version == {
        "schema_version": 1,
        "command": "version",
        "status": "succeeded",
        "result": {"version": __version__},
        "warnings": [],
        "error": None,
    }

    models = _payload(runner.invoke(app, ["models", "list", "--json"]))
    assert models["command"] == "models.list"
    assert models["status"] == "succeeded"
    assert models["result"]["count"] == len(models["result"]["models"])
    assert {item["id"] for item in models["result"]["models"]} >= {
        "lanczos",
        "pisasr",
        "realplksr-nomos-webphoto-4x",
    }

    shown = _payload(runner.invoke(app, ["models", "show", "lanczos", "--json"]))
    assert shown["command"] == "models.show"
    assert shown["result"]["model"]["id"] == "lanczos"


def test_run_and_benchmark_json_do_not_mix_human_output(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    Image.new("RGB", (8, 6), (10, 20, 30)).save(source)
    runner = CliRunner()
    run = _payload(
        runner.invoke(
            app,
            [
                "run",
                "--model",
                "lanczos",
                "--input",
                str(source),
                "--scale",
                "2",
                "--output-root",
                str(tmp_path / "runs"),
                "--no-report",
                "--json",
            ],
        )
    )
    assert run["command"] == "run"
    assert run["result"]["status"] == "succeeded"
    assert Path(run["result"]["output"]).is_file()
    assert run["result"]["report"] is None

    _, corpus_path = generate_smoke_corpus(
        tmp_path / "corpus", seed=3, cases_per_family=1
    )
    benchmark = _payload(
        runner.invoke(
            app,
            [
                "benchmark",
                "run",
                "--corpus",
                str(corpus_path),
                "--model",
                "lanczos",
                "--device",
                "cpu",
                "--dtype",
                "uint8",
                "--limit",
                "1",
                "--output-root",
                str(tmp_path / "benchmarks"),
                "--json",
            ],
        )
    )
    assert benchmark["command"] == "benchmark.run"
    assert benchmark["result"]["succeeded"] == 1
    assert benchmark["result"]["failed"] == 0
    assert Path(benchmark["result"]["artifacts"]["report"]).is_file()


def test_evaluation_campaign_and_judge_json_envelopes(
    tmp_path: Path,
    monkeypatch,
) -> None:
    import raster_upscale.campaign.judge_runner as judge_module
    import raster_upscale.campaign.runner as campaign_module
    import raster_upscale.cli as cli_module

    evaluation = tmp_path / "evaluation"
    evaluation.mkdir()
    vote = tmp_path / "vote.json"
    vote.write_text("{}", encoding="utf-8")
    destination = tmp_path / "summary"
    destination.mkdir()
    monkeypatch.setattr(
        cli_module,
        "summarize_submissions",
        lambda **_kwargs: (
            {"evaluation_id": "eval-fixture", "submission_count": 2},
            destination,
        ),
    )
    runner = CliRunner()
    summarized = _payload(
        runner.invoke(
            app,
            [
                "evaluation",
                "summarize",
                "--evaluation",
                str(evaluation),
                "--votes",
                str(vote),
                "--json",
            ],
        )
    )
    assert summarized["command"] == "evaluation.summarize"
    assert summarized["result"]["submission_count"] == 2

    campaign_path = tmp_path / "campaign.yaml"
    campaign_path.write_text("schema_version: 1\n", encoding="utf-8")
    bench_report = {
        "benchmarks": {
            "baseline": {
                "ok": True,
                "failed": 0,
                "succeeded": 1,
                "session_path": str(tmp_path / "session"),
            }
        }
    }
    monkeypatch.setattr(
        campaign_module,
        "run_campaign_benchmarks",
        lambda *_args, **_kwargs: bench_report,
    )
    campaign = _payload(
        runner.invoke(
            app,
            ["campaign", "run", str(campaign_path), "--skip-judges", "--json"],
        )
    )
    assert campaign["command"] == "campaign.run"
    assert campaign["result"] == {"benchmarks": bench_report, "judges": None}

    session = tmp_path / "session"
    session.mkdir()
    judge_report = {
        "all_ok": True,
        "judges": {"lpips": {"ok": True, "output_dir": str(tmp_path / "lpips")}},
    }
    monkeypatch.setattr(
        judge_module,
        "run_judges",
        lambda **_kwargs: judge_report,
    )
    judged = _payload(
        runner.invoke(
            app,
            [
                "judge",
                "run",
                "--session",
                str(session),
                "--lpips",
                "--json",
            ],
        )
    )
    assert judged["command"] == "judge.run"
    assert judged["result"] == judge_report
