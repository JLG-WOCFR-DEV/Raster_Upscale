from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from raster_upscale.benchmark.runner import BenchmarkRunner
from raster_upscale.cli import app
from raster_upscale.comparison.schema import ComparisonWorkspaceRecord
from raster_upscale.conflicts import ConflictPolicy
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.image.io import sha256_file
from raster_upscale.services import workspaces as workspace_module
from raster_upscale.services.workspaces import ComparisonWorkspaceService, WorkspaceError


def _sessions(tmp_path: Path, *, count: int = 2) -> list[Path]:
    _, corpus = generate_smoke_corpus(
        tmp_path / "corpus",
        cases_per_family=1,
        include_technical=False,
    )
    sessions: list[Path] = []
    for index in range(count):
        _, directory = BenchmarkRunner().run(
            corpus_manifest=corpus,
            model_id="lanczos",
            output_root=tmp_path / f"benchmarks-{index}",
            device="cpu",
            dtype="uint8",
            seed=index,
            parameters={},
            limit=1,
        )
        sessions.append(directory)
    return sessions


def test_builds_portable_workspace_from_run_evidence(tmp_path: Path) -> None:
    sessions = _sessions(tmp_path)
    result = ComparisonWorkspaceService().create(
        session_directories=sessions,
        output=tmp_path / "workspace",
    )

    assert result.workspace is not None
    assert result.workspace.workspace_id.startswith("workspace-")
    assert len(result.workspace.candidates) == 2
    assert len({candidate.label for candidate in result.workspace.candidates}) == 2
    assert result.workspace.cases[0].rois
    assert "total_seconds" in result.workspace.metric_ids

    manifest = ComparisonWorkspaceRecord.model_validate_json(
        (result.destination / "workspace.json").read_text(encoding="utf-8")
    )
    assert manifest.schema_version == 2
    assert all(
        view.postprocess is not None
        for case in manifest.cases
        for view in case.candidates
    )
    for case in manifest.cases:
        assets = [case.original, *(view.output for view in case.candidates)]
        if case.reference:
            assets.append(case.reference)
        for asset in assets:
            path = result.destination / asset.path
            assert path.is_file()
            assert sha256_file(path) == asset.sha256

    viewer = (result.destination / "index.html").read_text(encoding="utf-8")
    assert "100 %" in viewer
    assert "Différence" in viewer
    assert "Exporter la vue PNG" in viewer
    assert "Régions d’intérêt" in viewer
    assert "Observations post-traitement" in viewer
    assert "sans badge pass/fail" in viewer
    assert "sans score global" in viewer
    assert "prefers-reduced-motion" in viewer
    assert '<script id="workspace-data" type="application/json">' in viewer


def test_workspace_dry_run_and_json_cli_do_not_write(tmp_path: Path) -> None:
    sessions = _sessions(tmp_path)
    output = tmp_path / "planned"
    arguments = ["session", "workspace"]
    for session in sessions:
        arguments.extend(["--session", str(session)])
    arguments.extend(["--output", str(output), "--dry-run", "--json"])

    result = CliRunner().invoke(app, arguments)

    assert result.exit_code == 0
    envelope = json.loads(result.stdout)
    assert envelope["command"] == "session.workspace"
    assert envelope["result"]["dry_run"] is True
    assert envelope["result"]["shared_case_count"] == 1
    assert not output.exists()


def test_cross_device_workspace_omits_performance_metrics(tmp_path: Path) -> None:
    sessions = _sessions(tmp_path)
    second_manifest = sessions[1] / "session.json"
    payload = json.loads(second_manifest.read_text(encoding="utf-8"))
    payload["device"] = "mlx"
    second_manifest.write_text(json.dumps(payload), encoding="utf-8")

    result = ComparisonWorkspaceService().create(
        session_directories=sessions,
        output=tmp_path / "cross-device-workspace",
    )

    assert result.workspace is not None
    assert "total_seconds" not in result.workspace.metric_ids
    assert any("Cross-device workspace" in warning for warning in result.workspace.warnings)
    assert all(
        "total_seconds" not in view.metrics
        for case in result.workspace.cases
        for view in case.candidates
    )


def test_workspace_rejects_path_escape(tmp_path: Path) -> None:
    sessions = _sessions(tmp_path)
    session_path = sessions[1] / "session.json"
    payload = json.loads(session_path.read_text(encoding="utf-8"))
    payload["results"][0]["run_directory"] = "../../outside"
    session_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(WorkspaceError, match="escapes or is missing"):
        ComparisonWorkspaceService().create(
            session_directories=sessions,
            output=tmp_path / "workspace",
        )


def test_workspace_requires_same_corpus(tmp_path: Path) -> None:
    sessions = _sessions(tmp_path)
    session_path = sessions[1] / "session.json"
    payload = json.loads(session_path.read_text(encoding="utf-8"))
    payload["corpus_sha256"] = "0" * 64
    session_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(WorkspaceError, match="same corpus"):
        ComparisonWorkspaceService().create(
            session_directories=sessions,
            output=tmp_path / "workspace",
        )


def test_workspace_rejects_artifact_tampering(tmp_path: Path) -> None:
    sessions = _sessions(tmp_path)
    session_payload = json.loads((sessions[1] / "session.json").read_text(encoding="utf-8"))
    run_directory = sessions[1] / session_payload["results"][0]["run_directory"]
    run_payload = json.loads((run_directory / "run.json").read_text(encoding="utf-8"))
    output = run_directory / run_payload["artifacts"]["output"]
    output.write_bytes(output.read_bytes() + b"tampered")

    with pytest.raises(WorkspaceError, match="SHA-256 differs"):
        ComparisonWorkspaceService().create(
            session_directories=sessions,
            output=tmp_path / "workspace",
        )


def test_workspace_overwrite_is_transactional(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessions = _sessions(tmp_path)
    destination = tmp_path / "workspace"
    service = ComparisonWorkspaceService()
    service.create(session_directories=sessions, output=destination)
    original_manifest = (destination / "workspace.json").read_bytes()

    def fail_viewer(_destination: Path, _workspace: ComparisonWorkspaceRecord) -> None:
        raise OSError("injected render failure")

    monkeypatch.setattr(workspace_module, "_write_viewer", fail_viewer)
    with pytest.raises(OSError, match="injected"):
        service.create(
            session_directories=sessions,
            output=destination,
            on_conflict=ConflictPolicy.OVERWRITE,
        )

    assert (destination / "workspace.json").read_bytes() == original_manifest
    assert not destination.with_name(".workspace.rollback").exists()


def test_workspace_limits_candidate_count(tmp_path: Path) -> None:
    session = _sessions(tmp_path, count=1)[0]
    with pytest.raises(WorkspaceError, match="two to four"):
        ComparisonWorkspaceService().create(
            session_directories=[session],
            output=tmp_path / "workspace",
        )


def test_workspace_v1_migrates_without_fabricating_diagnostics(tmp_path: Path) -> None:
    sessions = _sessions(tmp_path)
    result = ComparisonWorkspaceService().create(
        session_directories=sessions,
        output=tmp_path / "workspace",
    )
    assert result.workspace is not None
    payload = result.workspace.model_dump(mode="json")
    payload["schema_version"] = 1
    for case in payload["cases"]:
        for candidate in case["candidates"]:
            candidate.pop("postprocess")

    migrated = ComparisonWorkspaceRecord.model_validate(payload)

    assert migrated.schema_version == 2
    assert all(
        view.postprocess is None
        for case in migrated.cases
        for view in case.candidates
    )
