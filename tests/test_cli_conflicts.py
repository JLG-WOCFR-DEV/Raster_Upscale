from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from typer.testing import CliRunner

from raster_upscale.cli import app
from raster_upscale.cli_commands import bundles as bundle_commands
from raster_upscale.cli_commands import evaluations as evaluation_commands


def test_bundle_conflict_skip_and_rename_are_applied_before_service(
    tmp_path: Path,
    monkeypatch,
) -> None:
    session = tmp_path / "session"
    session.mkdir()
    output = tmp_path / "evidence.zip"
    output.write_text("existing", encoding="utf-8")
    calls: list[dict] = []

    def fake_create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(
            session_id="session",
            files=[],
            privacy_profile=SimpleNamespace(value="structured"),
            privacy_profile_version=1,
        ), kwargs["output_path"]

    monkeypatch.setattr(bundle_commands, "create_session_bundle", fake_create)
    runner = CliRunner()
    skipped = runner.invoke(
        app,
        [
            "bundle",
            "create",
            "--session",
            str(session),
            "--output",
            str(output),
            "--on-conflict",
            "skip",
        ],
    )
    assert skipped.exit_code == 0
    assert "Skipped existing bundle" in skipped.stdout
    assert calls == []

    renamed = runner.invoke(
        app,
        [
            "bundle",
            "create",
            "--session",
            str(session),
            "--output",
            str(output),
            "--on-conflict",
            "rename",
        ],
    )
    assert renamed.exit_code == 0
    assert calls[-1]["output_path"] == tmp_path / "evidence-2.zip"
    assert calls[-1]["overwrite"] is False


def test_evaluation_summary_skip_has_machine_result_and_no_service_call(
    tmp_path: Path,
    monkeypatch,
) -> None:
    evaluation = tmp_path / "evaluation"
    evaluation.mkdir()
    vote = tmp_path / "vote.json"
    vote.write_text("{}", encoding="utf-8")
    output = tmp_path / "summary"
    output.mkdir()

    def unexpected(**_kwargs):
        raise AssertionError("summary service must not run for skip")

    monkeypatch.setattr(evaluation_commands, "summarize_submissions", unexpected)
    result = CliRunner().invoke(
        app,
        [
            "evaluation",
            "summarize",
            "--evaluation",
            str(evaluation),
            "--votes",
            str(vote),
            "--output",
            str(output),
            "--on-conflict",
            "skip",
            "--json",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["status"] == "succeeded"
    assert payload["result"] == {"skipped": True, "destination": str(output)}


def test_legacy_overwrite_rejects_a_conflicting_explicit_policy(tmp_path: Path) -> None:
    output = tmp_path / "corpus"
    output.mkdir()
    result = CliRunner().invoke(
        app,
        [
            "corpus",
            "generate-smoke",
            "--output",
            str(output),
            "--overwrite",
            "--on-conflict",
            "rename",
        ],
    )

    assert result.exit_code == 2
    assert "cannot be combined" in result.stderr
