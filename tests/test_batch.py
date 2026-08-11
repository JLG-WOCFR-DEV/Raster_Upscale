from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image

from raster_upscale.batch.inputs import output_relative_path, resolve_batch_inputs
from raster_upscale.batch.runner import BatchRunner
from raster_upscale.batch.schema import BatchItemStatus
from raster_upscale.conflicts import ConflictPolicy
from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted
from raster_upscale.jobs.fingerprint import build_job_fingerprint
from raster_upscale.jobs.journal import load_job_journal
from raster_upscale.jobs.schema import JobState
from raster_upscale.planning import build_batch_plan


def _image(path: Path, color: tuple[int, int, int]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 6), color).save(path)
    return path


def test_batch_inputs_expand_directories_globs_and_deduplicate_deterministically(
    tmp_path: Path,
) -> None:
    root = tmp_path / "inputs"
    first = _image(root / "a" / "first.png", (1, 2, 3))
    second = _image(root / "b" / "second.jpg", (4, 5, 6))
    (root / "ignored.txt").write_text("not an image", encoding="utf-8")

    resolved = resolve_batch_inputs(
        [str(root), str(root / "**" / "*.png")],
        preserve_tree=True,
    )

    assert [item.source for item in resolved] == sorted(
        [first.resolve(), second.resolve()],
        key=lambda path: path.as_posix().casefold(),
    )
    assert {item.relative_source.as_posix() for item in resolved} == {
        "a/first.png",
        "b/second.jpg",
    }
    assert {output_relative_path(item, name_suffix="-4x").as_posix() for item in resolved} == {
        "a/first-4x.png",
        "b/second-4x.png",
    }


def test_flat_batch_rejects_ambiguous_input_names(tmp_path: Path) -> None:
    first = _image(tmp_path / "one" / "same.png", (1, 2, 3))
    second = _image(tmp_path / "two" / "same.png", (4, 5, 6))

    with pytest.raises(ValueError, match="Input naming collision"):
        resolve_batch_inputs([str(first), str(second)], preserve_tree=False)


def test_batch_plan_freezes_hashes_geometry_destinations_and_conflicts(
    tmp_path: Path,
) -> None:
    source = _image(tmp_path / "inputs" / "photo.png", (10, 20, 30))
    delivery = tmp_path / "outputs"
    delivery.mkdir()
    _image(delivery / "photo-upscaled.png", (0, 0, 0))

    plan = build_batch_plan(
        input_specifications=[str(source)],
        model_id="lanczos",
        output_root=tmp_path / "batch-runs",
        output_directory=delivery,
        scale=2,
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        model_path=None,
        preserve_tree=False,
        name_suffix="-upscaled",
        conflict_policy=ConflictPolicy.RENAME,
        continue_on_error=True,
    )

    assert plan.command == "batch.run"
    assert plan.can_execute is True
    item = plan.intent["inputs"][0]
    assert item["source_path"] == str(source.resolve())
    assert item["target_width"] == 16
    assert item["target_height"] == 12
    assert item["conflict_action"] == "rename"
    assert item["destination"].endswith("photo-upscaled-2.png")
    assert plan.intent["pipeline"] == {
        "decode_capacity": 1,
        "inference_lanes": 1,
        "encode_capacity": 1,
        "backpressure": "sequential",
    }


def test_batch_run_loads_model_once_and_delivers_deterministic_tree(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "one" / "a.png", (10, 20, 30))
    _image(tmp_path / "inputs" / "two" / "b.png", (40, 50, 60))
    plan = _batch_plan(tmp_path, preserve_tree=True)

    record, batch_directory = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
    )

    assert [item.status for item in record.items] == [
        BatchItemStatus.SUCCEEDED,
        BatchItemStatus.SUCCEEDED,
    ]
    assert record.model_session["reuse_count"] == 2
    assert record.pipeline["inference_lanes"] == 1
    assert (tmp_path / "outputs" / "one" / "a-upscaled.png").is_file()
    assert (tmp_path / "outputs" / "two" / "b-upscaled.png").is_file()
    assert (batch_directory / "batch.json").is_file()
    assert load_job_journal(batch_directory / "job.json").state is JobState.SUCCEEDED


def test_batch_skip_conflict_does_not_load_model(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    _image(tmp_path / "outputs" / "a-upscaled.png", (1, 1, 1))
    plan = _batch_plan(tmp_path, conflict_policy=ConflictPolicy.SKIP)
    runner = BatchRunner()

    with patch.object(
        runner.orchestrator,
        "open_session",
        side_effect=AssertionError("skip-only batch must not load a model"),
    ):
        record, batch_directory = runner.run(
            plan=plan,
            job_fingerprint=build_job_fingerprint(plan),
        )

    assert record.items[0].status is BatchItemStatus.SKIPPED
    assert record.items[0].attempts[0].status == "skipped"
    assert load_job_journal(batch_directory / "job.json").state is JobState.SUCCEEDED


def test_batch_resume_reuses_verified_output_and_finishes_remaining_item(
    tmp_path: Path,
) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    _image(tmp_path / "inputs" / "b.png", (40, 50, 60))
    plan = _batch_plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)
    cancellation = CancellationToken()

    def cancel_after_first(update) -> None:
        if update.phase == "batch-files" and update.current == 1:
            cancellation.cancel("stop batch after first", source="test")

    with pytest.raises(JobInterrupted) as raised:
        BatchRunner().run(
            plan=plan,
            job_fingerprint=fingerprint,
            progress=cancel_after_first,
            cancellation=cancellation,
        )
    batch_directory = Path(raised.value.details["batch_directory"])
    interrupted_payload = json.loads((batch_directory / "batch.json").read_text(encoding="utf-8"))
    first_run = interrupted_payload["items"][0]["run_directory"]

    record, resumed_directory = BatchRunner().run(
        plan=plan,
        job_fingerprint=fingerprint,
        resume_batch=batch_directory,
    )

    assert resumed_directory == batch_directory
    assert record.items[0].run_directory == first_run
    assert all(item.status is BatchItemStatus.SUCCEEDED for item in record.items)
    assert [
        attempt.state for attempt in load_job_journal(batch_directory / "job.json").attempts
    ] == [
        JobState.INTERRUPTED,
        JobState.SUCCEEDED,
    ]


def test_batch_resume_invalidates_changed_delivery_hash(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    _image(tmp_path / "inputs" / "b.png", (40, 50, 60))
    plan = _batch_plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)
    cancellation = CancellationToken()

    def cancel_after_first(update) -> None:
        if update.phase == "batch-files" and update.current == 1:
            cancellation.cancel("stop batch after first", source="test")

    with pytest.raises(JobInterrupted) as raised:
        BatchRunner().run(
            plan=plan,
            job_fingerprint=fingerprint,
            progress=cancel_after_first,
            cancellation=cancellation,
        )
    batch_directory = Path(raised.value.details["batch_directory"])
    delivered = tmp_path / "outputs" / "a-upscaled.png"
    delivered.write_bytes(delivered.read_bytes() + b"changed")

    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=fingerprint,
        resume_batch=batch_directory,
    )

    assert [attempt.status for attempt in record.items[0].attempts] == [
        "succeeded",
        "invalidated",
        "succeeded",
    ]


def test_batch_resume_recovers_delivery_published_before_hard_crash(
    tmp_path: Path,
    monkeypatch,
) -> None:
    import raster_upscale.batch.runner as batch_module

    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    plan = _batch_plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)
    original_publish = batch_module._publish_delivery

    def publish_then_crash(*args, **kwargs) -> None:
        original_publish(*args, **kwargs)
        raise SystemExit("simulated hard crash after atomic delivery")

    monkeypatch.setattr(batch_module, "_publish_delivery", publish_then_crash)
    with pytest.raises(SystemExit, match="simulated hard crash"):
        BatchRunner().run(plan=plan, job_fingerprint=fingerprint)

    batch_directory = next((tmp_path / "batch-runs").iterdir())
    partial = json.loads((batch_directory / "batch.json").read_text(encoding="utf-8"))
    assert partial["items"][0]["status"] == "running"
    assert partial["items"][0]["canonical_output_sha256"] is not None
    assert partial["items"][0]["delivered_output"] is None
    assert load_job_journal(batch_directory / "job.json").state is JobState.RUNNING

    monkeypatch.setattr(batch_module, "_publish_delivery", original_publish)
    resumed_runner = BatchRunner()
    with patch.object(
        resumed_runner.orchestrator,
        "open_session",
        side_effect=AssertionError("durable delivery recovery must not repeat inference"),
    ):
        record, _ = resumed_runner.run(
            plan=plan,
            job_fingerprint=fingerprint,
            resume_batch=batch_directory,
        )

    assert record.items[0].status is BatchItemStatus.SUCCEEDED
    assert [attempt.status for attempt in record.items[0].attempts] == ["succeeded"]
    assert load_job_journal(batch_directory / "job.json").state is JobState.SUCCEEDED


def _batch_plan(
    tmp_path: Path,
    *,
    preserve_tree: bool = False,
    conflict_policy: ConflictPolicy = ConflictPolicy.FAIL,
):
    return build_batch_plan(
        input_specifications=[str(tmp_path / "inputs")],
        model_id="lanczos",
        output_root=tmp_path / "batch-runs",
        output_directory=tmp_path / "outputs",
        scale=2,
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        model_path=None,
        preserve_tree=preserve_tree,
        name_suffix="-upscaled",
        conflict_policy=conflict_policy,
        continue_on_error=True,
    )
