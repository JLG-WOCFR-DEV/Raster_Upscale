from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_multi_delivery import master_run, request_for
from typer.testing import CliRunner

from raster_upscale.cli import app
from raster_upscale.contracts.machine import MachineResultEnvelope


def invoke(*args: str, exit_code: int = 0) -> dict:
    result = CliRunner().invoke(app, ["export", *args, "--json"])
    assert result.exit_code == exit_code, result.output
    assert result.stderr == ""
    assert len(result.stdout.splitlines()) == 1
    payload = json.loads(result.stdout)
    MachineResultEnvelope.model_validate(payload)
    return payload


@pytest.mark.parametrize("fail_jpeg", [False, True])
def test_cli_requires_exact_preview_and_retains_partial_results(
    tmp_path: Path, monkeypatch, fail_jpeg: bool
) -> None:
    from raster_upscale.deliveries import service

    run = master_run(tmp_path)
    request = request_for(run, tmp_path / "deliveries")
    document = tmp_path / "request.json"
    document.write_text(request.model_dump_json())
    missing = invoke("deliveries", "--request", str(document), exit_code=2)
    assert "preview" in missing["error"]["message"]
    preview = invoke("deliveries", "--request", str(document), "--dry-run")
    assert not Path(request.output_directory).exists()
    approved = preview["result"]["plan"]["plan_hash"]
    invoke("deliveries", "--request", str(document), "--expected-plan-hash", "0" * 64, exit_code=2)
    assert not Path(request.output_directory).exists()
    original_encode = service.encode_delivery_atomic

    def encode(*args, **kwargs):
        if fail_jpeg and args[1].suffix == ".jpg":
            raise OSError("synthetic JPEG failure")
        return original_encode(*args, **kwargs)

    monkeypatch.setattr(service, "encode_delivery_atomic", encode)
    payload = invoke(
        "deliveries",
        "--request",
        str(document),
        "--expected-plan-hash",
        approved,
        exit_code=1 if fail_jpeg else 0,
    )
    assert payload["status"] == ("partial" if fail_jpeg else "succeeded")
    record_path = Path(payload["result"]["record_path"])
    assert record_path.is_file()
    inspected = invoke(
        "inspect-deliveries", str(record_path.parent), exit_code=1 if fail_jpeg else 0
    )
    assert inspected["result"]["record"] == payload["result"]["record"]
    # The completed names now invalidate the old approval rather than silently rerun it.
    invoke("deliveries", "--request", str(document), "--expected-plan-hash", approved, exit_code=2)


def test_cli_failed_preparation_returns_journal_path(tmp_path: Path, monkeypatch) -> None:
    from raster_upscale.deliveries import service

    run = master_run(tmp_path)
    request = request_for(run, tmp_path / "deliveries")
    document = tmp_path / "request.json"
    document.write_text(request.model_dump_json())
    plan = service.build_delivery_plan(request)

    def fail_snapshot(*args, **kwargs):
        raise OSError("synthetic snapshot failure")

    monkeypatch.setattr(service, "_snapshot", fail_snapshot)
    payload = invoke(
        "deliveries",
        "--request",
        str(document),
        "--expected-plan-hash",
        plan.plan_hash,
        exit_code=1,
    )
    assert payload["status"] == "failed"
    assert payload["error"]["code"] == "delivery.incomplete"
    assert payload["result"]["record"]["snapshot_status"] == "failed"
    assert Path(payload["result"]["record_path"]).is_file()


def test_cli_missing_or_malformed_documents_emit_one_failure(tmp_path: Path) -> None:
    path = tmp_path / "request.json"
    invoke("deliveries", "--request", str(path), "--dry-run", exit_code=2)
    path.write_text('{"schema_version":99}')
    invoke("deliveries", "--request", str(path), "--dry-run", exit_code=2)
    invoke("inspect-deliveries", str(tmp_path), exit_code=2)


def test_cli_streams_delivery_progress_without_polluting_the_result(tmp_path: Path) -> None:
    from raster_upscale.deliveries.service import build_delivery_plan

    request = request_for(master_run(tmp_path), tmp_path / "deliveries")
    document = tmp_path / "request.json"
    document.write_text(request.model_dump_json())
    plan = build_delivery_plan(request)
    result = CliRunner().invoke(
        app,
        [
            "export",
            "deliveries",
            "--request",
            str(document),
            "--expected-plan-hash",
            plan.plan_hash,
            "--json",
            "--progress",
            "jsonl",
        ],
    )
    assert result.exit_code == 0, result.output
    assert len(result.stdout.splitlines()) == 1
    assert json.loads(result.stdout)["status"] == "succeeded"
    events = [json.loads(line) for line in result.stderr.splitlines()]
    assert events
    assert all(event["command"] == "export.deliveries" for event in events)
    # JSONL progress is independent from the terminal result envelope.
    assert "delivery-preflight" in result.stderr
    assert "delivery-snapshot" in result.stderr
    assert "delivery-encode" in result.stderr
