from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from raster_upscale.campaign.io import CampaignError
from raster_upscale.campaign.runner import (
    _latest_session,
    run_campaign_benchmarks,
    run_campaign_judges,
    validate_campaign_file,
)
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted
from raster_upscale.planning import build_benchmark_plan


def _write_campaign(path: Path, *, corpus: Path, benchmarks: list[dict]) -> Path:
    path.write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "id": "direct-campaign",
                "title": "Direct campaign test",
                "corpus": str(corpus),
                "benchmarks": benchmarks,
                "judges": ["lpips"],
                "evaluation_output": str(path.parent / "evaluations"),
            }
        ),
        encoding="utf-8",
    )
    return path


def test_run_campaign_benchmarks_executes_lanczos_session(tmp_path: Path) -> None:
    _, corpus_path = generate_smoke_corpus(
        tmp_path / "corpus",
        cases_per_family=1,
        include_technical=False,
    )
    campaign_path = _write_campaign(
        tmp_path / "campaign.yaml",
        corpus=corpus_path,
        benchmarks=[
            {
                "id": "lanczos-cpu",
                "model": "lanczos",
                "device": "cpu",
                "dtype": "uint8",
                "output_root": str(tmp_path / "benchmarks"),
                "limit": 1,
            }
        ],
    )

    updates = []
    child_plan = build_benchmark_plan(
        corpus_manifest=corpus_path,
        model_id="lanczos",
        output_root=tmp_path / "benchmarks",
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        model_path=None,
        families=None,
        case_ids=None,
        limit=1,
        continue_on_error=True,
    )
    report = run_campaign_benchmarks(
        campaign_path,
        benchmark_plan_hashes={"lanczos-cpu": child_plan.plan_hash},
        progress=updates.append,
        operation_id="campaign-fixture",
    )

    benchmark = report["benchmarks"]["lanczos-cpu"]
    assert benchmark["ok"] is True
    assert benchmark["succeeded"] == 1
    assert benchmark["failed"] == 0
    assert Path(benchmark["session_path"], "session.json").is_file()
    session_payload = json.loads(
        Path(benchmark["session_path"], "session.json").read_text(encoding="utf-8")
    )
    assert session_payload["model_session"]["preflight_plan_hash"] == child_plan.plan_hash
    assert (Path(benchmark["session_path"]) / "job.json").is_file()
    assert validate_campaign_file(campaign_path).id == "direct-campaign"
    campaign_updates = [update for update in updates if update.phase == "campaign-benchmarks"]
    assert [update.current for update in campaign_updates] == [0, 1]
    assert all(update.operation_id == "campaign-fixture" for update in campaign_updates)


def test_run_campaign_benchmarks_reports_failure_and_validates_only_filter(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, corpus = generate_smoke_corpus(
        tmp_path / "failure-corpus",
        cases_per_family=1,
        include_technical=False,
    )
    campaign_path = _write_campaign(
        tmp_path / "campaign.yaml",
        corpus=corpus,
        benchmarks=[
            {
                "id": "broken",
                "model": "lanczos",
                "output_root": str(tmp_path / "benchmarks"),
            }
        ],
    )

    def fail_run(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("synthetic benchmark failure")

    monkeypatch.setattr("raster_upscale.campaign.runner.BenchmarkRunner.run", fail_run)
    report = run_campaign_benchmarks(campaign_path, continue_on_error=True)
    assert report["benchmarks"]["broken"] == {
        "ok": False,
        "error": "RuntimeError: synthetic benchmark failure",
    }

    with pytest.raises(RuntimeError, match="synthetic benchmark failure"):
        run_campaign_benchmarks(campaign_path, continue_on_error=False)
    with pytest.raises(CampaignError, match="Unknown benchmark ids"):
        run_campaign_benchmarks(campaign_path, only=["missing"])


def test_campaign_benchmark_resume_reuses_completed_child_after_interruption(
    tmp_path: Path,
) -> None:
    _, corpus_path = generate_smoke_corpus(
        tmp_path / "resume-corpus",
        cases_per_family=1,
        include_technical=False,
    )
    campaign_path = _write_campaign(
        tmp_path / "resume-campaign.yaml",
        corpus=corpus_path,
        benchmarks=[
            {
                "id": "first",
                "model": "lanczos",
                "device": "cpu",
                "dtype": "uint8",
                "output_root": str(tmp_path / "first-benchmarks"),
                "limit": 1,
            },
            {
                "id": "second",
                "model": "lanczos",
                "device": "cpu",
                "dtype": "uint8",
                "output_root": str(tmp_path / "second-benchmarks"),
                "limit": 1,
            },
        ],
    )
    cancellation = CancellationToken()

    def cancel_after_first(update) -> None:
        if update.phase == "campaign-benchmarks" and update.current == 1:
            cancellation.cancel("campaign stopped", source="test")

    with pytest.raises(JobInterrupted) as raised:
        run_campaign_benchmarks(
            campaign_path,
            progress=cancel_after_first,
            cancellation=cancellation,
        )
    completed = raised.value.details["completed_benchmarks"]
    first_path = completed["first"]["session_path"]

    report = run_campaign_benchmarks(
        campaign_path,
        resume_benchmarks=completed,
    )

    assert report["benchmarks"]["first"]["reused"] is True
    assert report["benchmarks"]["first"]["session_path"] == first_path
    assert report["benchmarks"]["second"]["ok"] is True
    assert report["benchmarks"]["second"]["reused"] is False


def test_campaign_does_not_reuse_a_child_with_changed_output_hash(
    tmp_path: Path,
) -> None:
    _, corpus_path = generate_smoke_corpus(
        tmp_path / "changed-child-corpus",
        cases_per_family=1,
        include_technical=False,
    )
    campaign_path = _write_campaign(
        tmp_path / "changed-child-campaign.yaml",
        corpus=corpus_path,
        benchmarks=[
            {
                "id": "child",
                "model": "lanczos",
                "device": "cpu",
                "dtype": "uint8",
                "output_root": str(tmp_path / "changed-child-benchmarks"),
                "limit": 1,
            }
        ],
    )
    first = run_campaign_benchmarks(campaign_path)
    first_info = first["benchmarks"]["child"]
    first_session = Path(first_info["session_path"])
    escaped = {"child": {**first_info, "session_path": str(tmp_path / "outside-session")}}
    with pytest.raises(CampaignError, match="outside its output root"):
        run_campaign_benchmarks(
            campaign_path,
            resume_benchmarks=escaped,
        )
    payload = json.loads((first_session / "session.json").read_text(encoding="utf-8"))
    run_directory = first_session / payload["results"][0]["run_directory"]
    run_payload = json.loads((run_directory / "run.json").read_text(encoding="utf-8"))
    output = run_directory / run_payload["artifacts"]["output"]
    output.write_bytes(output.read_bytes() + b"changed")

    resumed = run_campaign_benchmarks(
        campaign_path,
        resume_benchmarks=first["benchmarks"],
    )

    assert resumed["benchmarks"]["child"]["reused"] is False
    assert resumed["benchmarks"]["child"]["session_path"] != str(first_session)


def test_run_campaign_judges_resolves_session_and_preserves_input_list(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    corpus = tmp_path / "corpus.json"
    corpus.write_text("{}", encoding="utf-8")
    session = tmp_path / "session"
    session.mkdir()
    (session / "session.json").write_text("{}", encoding="utf-8")
    campaign_path = _write_campaign(
        tmp_path / "campaign.yaml",
        corpus=corpus,
        benchmarks=[
            {
                "id": "existing",
                "model": "lanczos",
                "output_root": str(tmp_path / "unused"),
                "session_path": str(session),
            }
        ],
    )
    captured: dict[str, object] = {}

    def fake_judges(**kwargs: object) -> dict[str, object]:
        captured.update(kwargs)
        return {"judges": {"lpips": {"ok": True}}}

    monkeypatch.setattr("raster_upscale.campaign.runner.run_judges", fake_judges)
    requested = ["lpips"]
    result = run_campaign_judges(campaign_path, judges=requested)

    assert requested == ["lpips"]
    assert captured["sessions"] == [session]
    assert captured["judges"] == ["lpips", "matrix_slice", "summary"]
    assert Path(result["summary_path"]).is_file()
    stored = json.loads(Path(result["summary_path"]).read_text(encoding="utf-8"))
    assert stored["sessions"] == {"existing": str(session)}


def test_latest_session_ignores_incomplete_directories(tmp_path: Path) -> None:
    (tmp_path / "20260101-incomplete").mkdir()
    for name in ("20260101-complete", "20260102-complete"):
        directory = tmp_path / name
        directory.mkdir()
        (directory / "session.json").write_text("{}", encoding="utf-8")

    assert _latest_session(tmp_path) == tmp_path / "20260102-complete"
    assert _latest_session(tmp_path / "missing") is None
