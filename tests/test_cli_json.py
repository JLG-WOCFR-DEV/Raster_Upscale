from __future__ import annotations

import json
from pathlib import Path

from PIL import Image
from typer.testing import CliRunner

from raster_upscale import __version__
from raster_upscale.cli import app
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.jobs.journal import load_job_journal
from raster_upscale.jobs.schema import JobState
from raster_upscale.planning.preflight import PreflightPlan


def _campaign_plan() -> PreflightPlan:
    return PreflightPlan(
        command="campaign.run",
        plan_hash="a" * 64,
        intent={"benchmark_plans": {}},
        checks=[],
        can_execute=True,
        estimated_output_bytes=0,
    )


def _judge_plan() -> PreflightPlan:
    return PreflightPlan(
        command="judge.run",
        plan_hash="c" * 64,
        intent={"protocol_versions": {"job_journal": 1}},
        checks=[],
        can_execute=True,
        estimated_output_bytes=0,
    )


def _payload(result) -> dict:
    assert result.exception is None, result.output
    assert result.stderr == ""
    lines = result.stdout.splitlines()
    assert len(lines) == 1
    return json.loads(lines[0])


def _failure_payload(result, *, exit_code: int) -> dict:
    assert result.exit_code == exit_code
    assert result.stderr == ""
    lines = result.stdout.splitlines()
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert payload["status"] in {"failed", "partial"}
    return payload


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
    lanczos = next(
        item for item in models["result"]["models"] if item["id"] == "lanczos"
    )
    assert lanczos["runtime_contract"]["framework"] == "pillow"
    assert lanczos["runtime_contract"]["providers"][0]["id"] == "pillow-cpu"
    assert "general" in lanczos["model_contract"]["domains"]
    assert lanczos["readiness"]["schema_version"] == 1
    assert lanczos["readiness"]["runtime_ready"] is True
    assert lanczos["readiness"]["licenses"]["data"] == []

    shown = _payload(runner.invoke(app, ["models", "show", "lanczos", "--json"]))
    assert shown["command"] == "models.show"
    assert shown["result"]["model"]["id"] == "lanczos"
    assert shown["result"]["readiness"]["runtime_ready"] is True


def test_run_and_benchmark_json_do_not_mix_human_output(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    Image.new("RGB", (8, 6), (10, 20, 30)).save(source)
    runner = CliRunner()
    run_args = [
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
    ]
    dry_run = _payload(runner.invoke(app, [*run_args, "--dry-run"]))
    assert dry_run["result"]["dry_run"] is True
    assert dry_run["result"]["plan"]["can_execute"] is True
    assert not (tmp_path / "runs").exists()
    run = _payload(
        runner.invoke(app, run_args)
    )
    assert run["command"] == "run"
    assert run["result"]["status"] == "succeeded"
    assert Path(run["result"]["output"]).is_file()
    assert run["result"]["report"] is None
    assert run["result"]["plan_hash"] == dry_run["result"]["plan"]["plan_hash"]
    run_record = json.loads(
        Path(run["result"]["run_directory"], "run.json").read_text(encoding="utf-8")
    )
    assert run_record["context"]["preflight_plan_hash"] == run["result"]["plan_hash"]
    run_job = load_job_journal(Path(run["result"]["job_journal"]))
    assert run_job.state is JobState.SUCCEEDED
    assert run_record["context"]["job"]["fingerprint"] == run_job.fingerprint.value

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
    session_record = json.loads(
        Path(benchmark["result"]["session_directory"], "session.json").read_text(
            encoding="utf-8"
        )
    )
    assert (
        session_record["model_session"]["preflight_plan_hash"]
        == benchmark["result"]["plan_hash"]
    )
    benchmark_job = load_job_journal(Path(benchmark["result"]["job_journal"]))
    assert benchmark_job.state is JobState.SUCCEEDED
    assert session_record["model_session"]["job"]["fingerprint"] == (
        benchmark_job.fingerprint.value
    )


def test_explicit_plain_progress_keeps_json_stdout_clean(tmp_path: Path) -> None:
    source = tmp_path / "progress-source.png"
    Image.new("RGB", (6, 4), (10, 20, 30)).save(source)

    result = CliRunner().invoke(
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
            str(tmp_path / "progress-runs"),
            "--no-report",
            "--json",
            "--progress",
            "plain",
        ],
    )

    assert result.exit_code == 0, result.output
    lines = result.stdout.splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["command"] == "run"
    assert "[prepare]" in result.stderr
    assert "[finalize]" in result.stderr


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
    monkeypatch.setattr(cli_module, "build_campaign_plan", lambda *_args, **_kwargs: _campaign_plan())
    campaign = _payload(
        runner.invoke(
            app,
            ["campaign", "run", str(campaign_path), "--skip-judges", "--json"],
        )
    )
    assert campaign["command"] == "campaign.run"
    assert campaign["result"] == {"benchmarks": bench_report, "judges": None}
    campaign_job = load_job_journal(
        Path(campaign["result"]["benchmarks"]["job_journal"])
    )
    assert campaign_job.state is JobState.SUCCEEDED

    campaign_judge_report = {
        "all_ok": True,
        "judges": {"lpips": {"ok": True, "output_dir": str(tmp_path / "rank")}},
        "summary_path": str(tmp_path / "SUMMARY.md"),
    }
    monkeypatch.setattr(
        campaign_module,
        "run_campaign_judges",
        lambda *_args, **_kwargs: campaign_judge_report,
    )
    monkeypatch.setattr(
        cli_module,
        "build_campaign_judge_plan",
        lambda *_args, **_kwargs: PreflightPlan(
            command="campaign.judge",
            plan_hash="d" * 64,
            intent={
                "job_root": str(tmp_path / "campaign-judge-jobs"),
                "session_map": {"baseline": str(tmp_path / "session")},
                "judges": ["lpips"],
                "protocol_versions": {"job_journal": 1},
            },
            checks=[],
            can_execute=True,
            estimated_output_bytes=0,
        ),
    )
    campaign_judged = _payload(
        runner.invoke(app, ["campaign", "judge", str(campaign_path), "--json"])
    )
    assert campaign_judged["command"] == "campaign.judge"
    assert load_job_journal(
        Path(campaign_judged["result"]["job_journal"])
    ).state is JobState.SUCCEEDED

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
    monkeypatch.setattr(
        cli_module, "build_judge_plan", lambda **_kwargs: _judge_plan()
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


def test_json_failures_use_structured_errors_and_exit_taxonomy(
    tmp_path: Path,
    monkeypatch,
) -> None:
    import raster_upscale.campaign.runner as campaign_module
    import raster_upscale.cli as cli_module
    from raster_upscale.campaign.io import CampaignError

    runner = CliRunner()
    missing = _failure_payload(
        runner.invoke(app, ["models", "show", "does-not-exist", "--json"]),
        exit_code=2,
    )
    assert missing["error"]["code"] == "models.not-found"

    source = tmp_path / "source.png"
    Image.new("RGB", (4, 4)).save(source)
    bad_run = _failure_payload(
        runner.invoke(
            app,
            [
                "run",
                "--model",
                "does-not-exist",
                "--input",
                str(source),
                "--json",
            ],
        ),
        exit_code=2,
    )
    assert bad_run["error"]["code"] == "run.configuration"

    evaluation = tmp_path / "evaluation"
    evaluation.mkdir()
    vote = tmp_path / "vote.json"
    vote.write_text("{}", encoding="utf-8")

    def fail_summary(**_kwargs):
        raise ValueError("bad votes")

    monkeypatch.setattr(cli_module, "summarize_submissions", fail_summary)
    bad_evaluation = _failure_payload(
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
        ),
        exit_code=2,
    )
    assert bad_evaluation["error"]["code"] == "evaluation.configuration"

    campaign_path = tmp_path / "campaign.yaml"
    campaign_path.write_text("schema_version: 1\n", encoding="utf-8")

    def fail_campaign(*_args, **_kwargs):
        raise CampaignError("invalid campaign")

    monkeypatch.setattr(campaign_module, "run_campaign_benchmarks", fail_campaign)
    monkeypatch.setattr(cli_module, "build_campaign_plan", lambda *_args, **_kwargs: _campaign_plan())
    bad_campaign = _failure_payload(
        runner.invoke(app, ["campaign", "run", str(campaign_path), "--json"]),
        exit_code=2,
    )
    assert bad_campaign["error"]["code"] == "campaign.configuration"

    session = tmp_path / "session"
    session.mkdir()
    bad_judge = _failure_payload(
        runner.invoke(
            app,
            [
                "judge",
                "run",
                "--session",
                str(session),
                "--no-scoreboard",
                "--no-matrix-slice",
                "--no-summary",
                "--json",
            ],
        ),
        exit_code=2,
    )
    assert bad_judge["error"]["code"] == "judge.selection"


def test_partial_machine_results_exit_one_without_failed_envelope(
    tmp_path: Path,
    monkeypatch,
) -> None:
    import raster_upscale.campaign.judge_runner as judge_module
    import raster_upscale.campaign.runner as campaign_module
    import raster_upscale.cli as cli_module

    campaign_path = tmp_path / "campaign.yaml"
    campaign_path.write_text("schema_version: 1\n", encoding="utf-8")
    monkeypatch.setattr(
        campaign_module,
        "run_campaign_benchmarks",
        lambda *_args, **_kwargs: {
            "benchmarks": {
                "broken": {
                    "ok": False,
                    "failed": 1,
                    "succeeded": 0,
                    "error": "fixture",
                }
            }
        },
    )
    monkeypatch.setattr(cli_module, "build_campaign_plan", lambda *_args, **_kwargs: _campaign_plan())
    runner = CliRunner()
    campaign = _failure_payload(
        runner.invoke(
            app,
            ["campaign", "run", str(campaign_path), "--skip-judges", "--json"],
        ),
        exit_code=1,
    )
    assert campaign["status"] == "partial"
    assert campaign["error"] is None
    assert load_job_journal(
        Path(campaign["result"]["benchmarks"]["job_journal"])
    ).state is JobState.PARTIAL

    session = tmp_path / "session"
    session.mkdir()
    monkeypatch.setattr(
        judge_module,
        "run_judges",
        lambda **_kwargs: {
            "all_ok": False,
            "judges": {"lpips": {"ok": False, "output_dir": None}},
        },
    )
    monkeypatch.setattr(
        cli_module, "build_judge_plan", lambda **_kwargs: _judge_plan()
    )
    judged = _failure_payload(
        runner.invoke(
            app,
            ["judge", "run", "--session", str(session), "--lpips", "--json"],
        ),
        exit_code=1,
    )
    assert judged["status"] == "partial"
    assert judged["error"] is None
