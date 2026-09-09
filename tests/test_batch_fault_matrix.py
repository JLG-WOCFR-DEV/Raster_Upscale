"""G13 fault matrix — simulated windows, not large-image qualification.

| window | action | item A | item B | journal | destination | resume |
| --- | --- | --- | --- | --- | --- | --- |
| before inference | fail orchestrator.run | SUCCEEDED | FAILED | PARTIAL | A only | retry B only |
| after master | SystemExit before encode | RUNNING+canonical | PENDING | recovered INTERRUPTED | none | encode, no re-infer |
| during derived | crash in publish_file_atomic | RUNNING | PENDING | recovered INTERRUPTED | none | encode, no re-infer |
| before receipt | encode then SystemExit | RUNNING+file | PENDING | recovered INTERRUPTED | file present | recover, no re-infer |
| after publication | crash in finalize | SUCCEEDED | SUCCEEDED | recovered INTERRUPTED | both | finalize, no re-infer |
| source changed | mutate source then resume | SUCCEEDED | refused | — | A kept | ValueError |
| dest occupied | plant dest then resume | SUCCEEDED | FAILED | PARTIAL | A unchanged | isolated |
| ENOSPC | OSError on encode of B | SUCCEEDED | FAILED | PARTIAL | A kept | isolated |
| pause boundary | pause after A | SUCCEEDED | PENDING | INTERRUPTED control=pause | A | finish B |
| cancel during item | cancel on B inference | SUCCEEDED | PENDING interrupted | INTERRUPTED no pause | A | finish B |
"""

from __future__ import annotations

import errno
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image

from raster_upscale.batch.delivery import resolve_delivery_spec
from raster_upscale.batch.geometry import build_geometry_request
from raster_upscale.batch.runner import BatchRunner
from raster_upscale.batch.schema import BatchItemStatus, DeliveryFormat
from raster_upscale.conflicts import ConflictPolicy
from raster_upscale.image.io import sha256_file
from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted, PauseToken
from raster_upscale.jobs.fingerprint import build_job_fingerprint
from raster_upscale.jobs.journal import load_job_journal
from raster_upscale.jobs.schema import JobState
from raster_upscale.planning import build_batch_plan
from raster_upscale.recipes.repository import resolve_recipe
from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent
from raster_upscale.runs.orchestrator import RunExecutionError


def _image(path: Path, color: tuple[int, int, int]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 6), color).save(path)
    return path


def _plan(tmp_path: Path):
    return build_batch_plan(
        input_specifications=[str(tmp_path / "inputs")],
        model_id="lanczos",
        output_root=tmp_path / "batch-runs",
        output_directory=tmp_path / "outputs",
        geometry_request=build_geometry_request(
            scale=2,
            width=None,
            height=None,
            long_edge=None,
            megapixels=None,
            physical_width=None,
            physical_height=None,
            physical_unit=None,
            ppi=None,
            restore_1x=False,
        ),
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        model_path=None,
        preserve_tree=False,
        name_suffix="-upscaled",
        conflict_policy=ConflictPolicy.FAIL,
        continue_on_error=True,
        delivery_spec=resolve_delivery_spec(
            output_format=DeliveryFormat.PNG,
            quality=None,
            bit_depth=8,
        ),
        recipe=resolve_recipe(
            model_id="lanczos",
            intent=UpscaleIntent.RESTORE,
            domain=RecipeDomain.PHOTO,
            parameters={},
        ),
    )


def _two_sources(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    _image(tmp_path / "inputs" / "b.png", (40, 50, 60))
    (tmp_path / "outputs").mkdir()


def _batch_dir(tmp_path: Path) -> Path:
    return next((tmp_path / "batch-runs").iterdir())


def test_fault_before_inference_fails_only_the_targeted_item(tmp_path: Path) -> None:
    _two_sources(tmp_path)
    plan = _plan(tmp_path)
    runner = BatchRunner()
    original_run = runner.orchestrator.run

    def fail_b(*args, **kwargs):
        source_path = Path(kwargs["source_path"])
        if source_path.name == "b.png":
            failure_directory = Path(kwargs["output_root"]) / "failed-b"
            failure_directory.mkdir(parents=True)
            raise RunExecutionError("fault before inference", failure_directory)
        return original_run(*args, **kwargs)

    with patch.object(runner.orchestrator, "run", side_effect=fail_b):
        partial, batch_directory = runner.run(
            plan=plan,
            job_fingerprint=build_job_fingerprint(plan),
        )

    assert [item.status for item in partial.items] == [
        BatchItemStatus.SUCCEEDED,
        BatchItemStatus.FAILED,
    ]
    first_output = partial.items[0].delivered_output
    first_hash = partial.items[0].delivered_output_sha256
    assert load_job_journal(batch_directory / "job.json").state is JobState.PARTIAL

    resumed, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
        resume_batch=batch_directory,
        rerun_items={"item-000002"},
    )
    assert resumed.items[0].delivered_output == first_output
    assert resumed.items[0].delivered_output_sha256 == first_hash
    assert all(item.status is BatchItemStatus.SUCCEEDED for item in resumed.items)


def test_fault_after_master_resumes_without_repeating_inference(
    tmp_path: Path,
    monkeypatch,
) -> None:
    import raster_upscale.batch.runner as batch_module

    _two_sources(tmp_path)
    plan = _plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)

    original_encode = batch_module.encode_delivery_atomic

    def crash_before_encode(*args, **kwargs):
        raise SystemExit("simulated crash after master, before derived")

    monkeypatch.setattr(batch_module, "encode_delivery_atomic", crash_before_encode)
    with pytest.raises(SystemExit, match="after master"):
        BatchRunner().run(plan=plan, job_fingerprint=fingerprint)

    batch_directory = _batch_dir(tmp_path)
    payload = json.loads((batch_directory / "batch.json").read_text(encoding="utf-8"))
    assert payload["items"][0]["status"] == "running"
    assert payload["items"][0]["canonical_output_sha256"] is not None
    assert payload["items"][0]["delivered_output"] is None
    assert not list((tmp_path / "outputs").glob("*.png"))

    monkeypatch.setattr(batch_module, "encode_delivery_atomic", original_encode)
    resumed_runner = BatchRunner()
    original_run = resumed_runner.orchestrator.run

    def refuse_recompute_of_a(*args, **kwargs):
        if Path(kwargs["source_path"]).name == "a.png":
            raise AssertionError("after-master recovery must not repeat inference")
        return original_run(*args, **kwargs)

    with patch.object(resumed_runner.orchestrator, "run", side_effect=refuse_recompute_of_a):
        record, _ = resumed_runner.run(
            plan=plan,
            job_fingerprint=fingerprint,
            resume_batch=batch_directory,
        )

    assert record.items[0].status is BatchItemStatus.SUCCEEDED
    assert Path(record.items[0].delivered_output).is_file()
    assert record.items[1].status is BatchItemStatus.SUCCEEDED


def test_fault_during_derived_does_not_leave_a_partial_destination(
    tmp_path: Path,
    monkeypatch,
) -> None:
    import raster_upscale.batch.delivery as delivery_module

    _two_sources(tmp_path)
    plan = _plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)

    def crash_during_publish(*args, **kwargs):
        raise SystemExit("simulated crash during derived publish")

    monkeypatch.setattr(delivery_module, "publish_file_atomic", crash_during_publish)
    with pytest.raises(SystemExit, match="during derived"):
        BatchRunner().run(plan=plan, job_fingerprint=fingerprint)

    batch_directory = _batch_dir(tmp_path)
    payload = json.loads((batch_directory / "batch.json").read_text(encoding="utf-8"))
    assert payload["items"][0]["status"] == "running"
    assert payload["items"][0]["delivered_output"] is None
    assert list((tmp_path / "outputs").glob("*.png")) == []

    from raster_upscale.storage import publish_file_atomic as real_publish

    monkeypatch.setattr(delivery_module, "publish_file_atomic", real_publish)
    resumed_runner = BatchRunner()
    original_run = resumed_runner.orchestrator.run

    def refuse_recompute_of_a(*args, **kwargs):
        if Path(kwargs["source_path"]).name == "a.png":
            raise AssertionError("during-derived recovery must not repeat inference")
        return original_run(*args, **kwargs)

    with patch.object(resumed_runner.orchestrator, "run", side_effect=refuse_recompute_of_a):
        record, _ = resumed_runner.run(
            plan=plan,
            job_fingerprint=fingerprint,
            resume_batch=batch_directory,
        )
    assert Path(record.items[0].delivered_output).is_file()
    assert record.items[0].status is BatchItemStatus.SUCCEEDED
    assert record.items[1].status is BatchItemStatus.SUCCEEDED


def test_fault_before_receipt_recovers_published_bytes(tmp_path: Path, monkeypatch) -> None:
    import raster_upscale.batch.runner as batch_module

    _two_sources(tmp_path)
    plan = _plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)
    original_publish = batch_module.encode_delivery_atomic

    def publish_then_crash(*args, **kwargs):
        original_publish(*args, **kwargs)
        raise SystemExit("simulated crash after derived, before receipt")

    monkeypatch.setattr(batch_module, "encode_delivery_atomic", publish_then_crash)
    with pytest.raises(SystemExit, match="before receipt"):
        BatchRunner().run(plan=plan, job_fingerprint=fingerprint)

    batch_directory = _batch_dir(tmp_path)
    payload = json.loads((batch_directory / "batch.json").read_text(encoding="utf-8"))
    assert payload["items"][0]["status"] == "running"
    dest = tmp_path / "outputs" / "a-upscaled.png"
    assert dest.is_file()
    published_hash = sha256_file(dest)

    monkeypatch.setattr(batch_module, "encode_delivery_atomic", original_publish)
    resumed_runner = BatchRunner()
    original_run = resumed_runner.orchestrator.run

    def refuse_recompute_of_a(*args, **kwargs):
        if Path(kwargs["source_path"]).name == "a.png":
            raise AssertionError("before-receipt recovery must not repeat inference")
        return original_run(*args, **kwargs)

    with patch.object(resumed_runner.orchestrator, "run", side_effect=refuse_recompute_of_a):
        record, _ = resumed_runner.run(
            plan=plan,
            job_fingerprint=fingerprint,
            resume_batch=batch_directory,
        )
    assert record.items[0].status is BatchItemStatus.SUCCEEDED
    assert record.items[0].delivered_output_sha256 == published_hash
    assert sha256_file(dest) == published_hash


def test_fault_after_publication_does_not_recompute_successes(
    tmp_path: Path,
    monkeypatch,
) -> None:
    import raster_upscale.batch.runner as batch_module

    _two_sources(tmp_path)
    plan = _plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)

    def crash_finalize(*args, **kwargs):
        raise SystemExit("simulated crash after item publication")

    monkeypatch.setattr(batch_module, "_finalize_batch", crash_finalize)
    with pytest.raises(SystemExit, match="after item publication"):
        BatchRunner().run(plan=plan, job_fingerprint=fingerprint)

    batch_directory = _batch_dir(tmp_path)
    payload = json.loads((batch_directory / "batch.json").read_text(encoding="utf-8"))
    assert [item["status"] for item in payload["items"]] == ["succeeded", "succeeded"]
    first_hash = payload["items"][0]["delivered_output_sha256"]
    second_hash = payload["items"][1]["delivered_output_sha256"]
    assert load_job_journal(batch_directory / "job.json").state is JobState.RUNNING

    monkeypatch.undo()
    resumed_runner = BatchRunner()
    with patch.object(
        resumed_runner.orchestrator,
        "run",
        side_effect=AssertionError("published items must not be inferred again"),
    ):
        record, _ = resumed_runner.run(
            plan=plan,
            job_fingerprint=fingerprint,
            resume_batch=batch_directory,
        )
    assert [item.status for item in record.items] == [
        BatchItemStatus.SUCCEEDED,
        BatchItemStatus.SUCCEEDED,
    ]
    assert record.items[0].delivered_output_sha256 == first_hash
    assert record.items[1].delivered_output_sha256 == second_hash
    assert load_job_journal(batch_directory / "job.json").state is JobState.SUCCEEDED


def test_resume_refuses_a_changed_source_hash(tmp_path: Path) -> None:
    _two_sources(tmp_path)
    plan = _plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)
    pause = PauseToken()

    def pause_after_first(update) -> None:
        if update.phase == "batch-files" and update.current == 1:
            pause.pause("pause after first durable item", source="test")

    paused, batch_directory = BatchRunner().run(
        plan=plan,
        job_fingerprint=fingerprint,
        progress=pause_after_first,
        pause=pause,
    )
    first_output = paused.items[0].delivered_output
    Image.new("RGB", (8, 6), (1, 2, 3)).save(tmp_path / "inputs" / "b.png")
    with pytest.raises(ValueError, match="SHA-256 changed"):
        BatchRunner().run(
            plan=plan,
            job_fingerprint=fingerprint,
            resume_batch=batch_directory,
        )
    stored = json.loads((batch_directory / "batch.json").read_text(encoding="utf-8"))
    assert stored["items"][0]["delivered_output"] == first_output
    assert stored["items"][0]["status"] == "succeeded"
    assert stored["items"][1]["status"] == "pending"


def test_occupied_destination_fails_only_the_pending_item(tmp_path: Path) -> None:
    _two_sources(tmp_path)
    plan = _plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)
    pause = PauseToken()

    def pause_after_first(update) -> None:
        if update.phase == "batch-files" and update.current == 1:
            pause.pause("pause after first durable item", source="test")

    paused, batch_directory = BatchRunner().run(
        plan=plan,
        job_fingerprint=fingerprint,
        progress=pause_after_first,
        pause=pause,
    )
    first_path = Path(paused.items[0].delivered_output)
    first_hash = sha256_file(first_path)
    planted = tmp_path / "outputs" / "b-upscaled.png"
    Image.new("RGB", (3, 3), (9, 9, 9)).save(planted)
    planted_hash = sha256_file(planted)

    resumed, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=fingerprint,
        resume_batch=batch_directory,
    )
    assert resumed.items[0].status is BatchItemStatus.SUCCEEDED
    assert sha256_file(first_path) == first_hash
    assert resumed.items[1].status is BatchItemStatus.FAILED
    assert planted.is_file()
    assert sha256_file(planted) == planted_hash
    assert load_job_journal(batch_directory / "job.json").state is JobState.PARTIAL


def test_enospc_on_derived_is_isolated(tmp_path: Path, monkeypatch) -> None:
    import raster_upscale.batch.runner as batch_module

    _two_sources(tmp_path)
    plan = _plan(tmp_path)
    original = batch_module.encode_delivery_atomic
    encoded = {"count": 0}

    def fail_second(*args, **kwargs):
        encoded["count"] += 1
        if encoded["count"] == 2:
            raise OSError(errno.ENOSPC, "No space left on device")
        return original(*args, **kwargs)

    monkeypatch.setattr(batch_module, "encode_delivery_atomic", fail_second)
    record, batch_directory = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
    )
    assert record.items[0].status is BatchItemStatus.SUCCEEDED
    assert record.items[1].status is BatchItemStatus.FAILED
    assert "ENOSPC" in (record.items[1].error or "") or "No space" in (record.items[1].error or "")
    assert Path(record.items[0].delivered_output).is_file()
    assert load_job_journal(batch_directory / "job.json").state is JobState.PARTIAL


def test_pause_at_boundary_keeps_the_finished_item(tmp_path: Path) -> None:
    _two_sources(tmp_path)
    plan = _plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)
    pause = PauseToken()

    def pause_after_first(update) -> None:
        if update.phase == "batch-files" and update.current == 1:
            pause.pause("pause after first durable item", source="test")

    paused, batch_directory = BatchRunner().run(
        plan=plan,
        job_fingerprint=fingerprint,
        progress=pause_after_first,
        pause=pause,
    )
    journal = load_job_journal(batch_directory / "job.json")
    assert [item.status for item in paused.items] == [
        BatchItemStatus.SUCCEEDED,
        BatchItemStatus.PENDING,
    ]
    assert journal.state is JobState.INTERRUPTED
    assert journal.transitions[-1].details["control"] == "pause"
    first_run = paused.items[0].run_directory

    resumed, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=fingerprint,
        resume_batch=batch_directory,
    )
    assert resumed.items[0].run_directory == first_run
    assert all(item.status is BatchItemStatus.SUCCEEDED for item in resumed.items)


def test_cancel_during_item_does_not_mark_it_succeeded(tmp_path: Path) -> None:
    _two_sources(tmp_path)
    plan = _plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)
    cancellation = CancellationToken()

    def cancel_on_second_inference(update) -> None:
        message = update.message or ""
        if update.phase == "inference" and "item-000002" in message:
            cancellation.cancel("stop during second item", source="test")

    with pytest.raises(JobInterrupted) as raised:
        BatchRunner().run(
            plan=plan,
            job_fingerprint=fingerprint,
            progress=cancel_on_second_inference,
            cancellation=cancellation,
        )
    batch_directory = Path(raised.value.details["batch_directory"])
    payload = json.loads((batch_directory / "batch.json").read_text(encoding="utf-8"))
    assert payload["items"][0]["status"] == "succeeded"
    assert payload["items"][1]["status"] == "pending"
    assert payload["items"][1]["delivered_output"] is None
    journal = load_job_journal(batch_directory / "job.json")
    assert journal.state is JobState.INTERRUPTED
    assert journal.transitions[-1].details.get("control") != "pause"

    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=fingerprint,
        resume_batch=batch_directory,
    )
    assert all(item.status is BatchItemStatus.SUCCEEDED for item in record.items)
    assert Path(record.items[0].delivered_output).is_file()
    assert Path(record.items[1].delivered_output).is_file()
