from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image
from pydantic import ValidationError

from raster_upscale.batch.delivery import resolve_delivery_spec
from raster_upscale.batch.geometry import build_geometry_request
from raster_upscale.batch.overrides import (
    apply_item_format_overrides,
    apply_item_geometry_overrides,
    apply_item_model_overrides,
    apply_item_parameter_overrides,
)
from raster_upscale.batch.runner import BatchRunner, _prepare_items_for_attempt
from raster_upscale.batch.schema import (
    BatchItemExecutionSource,
    BatchItemStatus,
    BatchRecord,
    DeliveryFormat,
    build_item_execution,
)
from raster_upscale.conflicts import ConflictPolicy
from raster_upscale.jobs.cancellation import PauseToken
from raster_upscale.jobs.fingerprint import build_job_fingerprint
from raster_upscale.planning import build_batch_plan
from raster_upscale.recipes.repository import resolve_recipe
from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent


def _image(path: Path, color: tuple[int, int, int]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 6), color).save(path)
    return path


def _contrast_image(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (8, 6), (10, 20, 30))
    for x in range(8):
        for y in range(6):
            if (x + y) % 2 == 0:
                image.putpixel((x, y), (220, 30, 40))
    image.save(path)
    return path


def _batch_plan(tmp_path: Path, *, frozen_items=None):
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
        frozen_items=frozen_items,
    )


def test_new_batch_records_inherited_execution_identity(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    plan = _batch_plan(tmp_path)
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
    )

    assert record.schema_version == 7
    execution = record.items[0].execution
    assert execution.source is BatchItemExecutionSource.INHERIT
    assert execution.model_id == record.model_id
    assert execution.parameters == record.parameters
    assert execution.geometry_request == record.geometry_request
    assert execution.delivery_spec == record.delivery_spec
    assert record.items[0].executed_identity_sha256 == execution.identity_sha256


def test_user_batch_v6_without_execution_migrates_to_inherited_v7(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    plan = _batch_plan(tmp_path)
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
    )
    legacy = record.model_dump(mode="json")
    legacy["schema_version"] = 6
    for item in legacy["items"]:
        item.pop("execution")
        item.pop("executed_identity_sha256")

    migrated = BatchRecord.model_validate(legacy)

    assert migrated.schema_version == 7
    assert migrated.items[0].execution.source is BatchItemExecutionSource.INHERIT
    assert migrated.items[0].execution.model_id == migrated.model_id
    assert migrated.items[0].executed_identity_sha256 == (
        migrated.items[0].execution.identity_sha256
    )


def test_user_batch_v8_is_refused() -> None:
    with pytest.raises(ValidationError, match="newer than supported 7"):
        BatchRecord.model_validate({"schema_version": 8})


def test_item_override_does_not_mutate_sibling_execution(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    _image(tmp_path / "inputs" / "b.png", (40, 50, 60))
    plan = _batch_plan(tmp_path)
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
    )
    payload = record.model_dump(mode="json")
    first_identity = record.items[0].execution.identity_sha256
    payload["items"][1]["execution"] = build_item_execution(
        source=BatchItemExecutionSource.OVERRIDE,
        model_id=record.model_id,
        parameters={**record.parameters, "sharpening": 0.5},
        geometry_request=record.geometry_request,
        delivery_spec=record.delivery_spec,
    ).model_dump(mode="json")

    loaded = BatchRecord.model_validate(payload)

    assert loaded.items[0].execution.source is BatchItemExecutionSource.INHERIT
    assert loaded.items[0].execution.identity_sha256 == first_identity
    assert loaded.items[1].execution.source is BatchItemExecutionSource.OVERRIDE
    assert loaded.items[1].execution.identity_sha256 != first_identity
    assert loaded.items[1].execution.parameters["sharpening"] == 0.5
    assert loaded.items[0].execution.parameters == record.parameters


def test_changing_one_item_identity_does_not_invalidate_siblings(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    _image(tmp_path / "inputs" / "b.png", (40, 50, 60))
    plan = _batch_plan(tmp_path)
    record, batch_directory = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
    )
    first_run = record.items[0].run_directory
    record.items[1].execution = build_item_execution(
        source=BatchItemExecutionSource.OVERRIDE,
        model_id=record.model_id,
        parameters={**record.parameters, "sharpening": 0.5},
        geometry_request=record.geometry_request,
        delivery_spec=record.delivery_spec,
    )

    pending = _prepare_items_for_attempt(
        record,
        batch_directory=batch_directory,
        delivery_root=tmp_path / "outputs",
        rerun_failed=False,
        rerun_items=None,
    )

    assert [item.input.item_id for item in pending] == [record.items[1].input.item_id]
    assert record.items[0].status is BatchItemStatus.SUCCEEDED
    assert record.items[0].run_directory == first_run
    assert record.items[1].status is BatchItemStatus.PENDING
    assert record.items[1].attempts[-1].status == "invalidated"
    assert record.items[1].attempts[-1].error == "item execution identity changed"
    assert all(attempt.status != "invalidated" for attempt in record.items[0].attempts)


def test_inherited_execution_must_match_batch_defaults(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    plan = _batch_plan(tmp_path)
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
    )
    payload = record.model_dump(mode="json")
    payload["items"][0]["execution"] = build_item_execution(
        source=BatchItemExecutionSource.INHERIT,
        model_id=record.model_id,
        parameters={**record.parameters, "sharpening": 0.5},
        geometry_request=record.geometry_request,
        delivery_spec=record.delivery_spec,
    ).model_dump(mode="json")

    with pytest.raises(ValidationError, match="inherited item execution must match"):
        BatchRecord.model_validate(payload)


def test_override_identical_to_defaults_is_refused(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    plan = _batch_plan(tmp_path)
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
    )
    payload = record.model_dump(mode="json")
    payload["items"][0]["execution"] = build_item_execution(
        source=BatchItemExecutionSource.OVERRIDE,
        model_id=record.model_id,
        parameters=record.parameters,
        geometry_request=record.geometry_request,
        delivery_spec=record.delivery_spec,
    ).model_dump(mode="json")

    with pytest.raises(ValidationError, match="overridden item execution must differ"):
        BatchRecord.model_validate(payload)


def test_tampered_execution_identity_hash_is_refused(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    plan = _batch_plan(tmp_path)
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
    )
    payload = record.model_dump(mode="json")
    payload["items"][0]["execution"]["identity_sha256"] = "0" * 64

    with pytest.raises(ValidationError, match="identity_sha256 does not match"):
        BatchRecord.model_validate(payload)


def test_mixed_model_override_is_accepted_on_the_record(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    _image(tmp_path / "inputs" / "b.png", (40, 50, 60))
    plan = _batch_plan(tmp_path)
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
    )
    payload = record.model_dump(mode="json")
    payload["items"][1]["execution"] = build_item_execution(
        source=BatchItemExecutionSource.OVERRIDE,
        model_id="realplksr-nomos",
        parameters=record.parameters,
        geometry_request=record.geometry_request,
        delivery_spec=record.delivery_spec,
    ).model_dump(mode="json")

    loaded = BatchRecord.model_validate(payload)

    assert loaded.items[0].execution.model_id == "lanczos"
    assert loaded.items[1].execution.model_id == "realplksr-nomos"
    assert loaded.items[1].execution.source is BatchItemExecutionSource.OVERRIDE


def test_item_parameter_override_runs_without_changing_plan_hash(tmp_path: Path) -> None:
    _contrast_image(tmp_path / "inputs" / "a.png")
    _contrast_image(tmp_path / "inputs" / "b.png")
    plan = _batch_plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=fingerprint,
        item_parameter_overrides={"item-000002": {"sharpening": 0.5}},
    )

    assert record.plan_hash == plan.plan_hash
    assert record.items[0].execution.source is BatchItemExecutionSource.INHERIT
    assert record.items[1].execution.source is BatchItemExecutionSource.OVERRIDE
    assert record.items[1].execution.parameters["sharpening"] == 0.5
    assert (
        Path(record.items[0].delivered_output).read_bytes()
        != Path(record.items[1].delivered_output).read_bytes()
    )


def test_item_parameter_override_unknown_id_is_refused(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    plan = _batch_plan(tmp_path)
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
    )
    with pytest.raises(ValueError, match="unknown batch item ids"):
        apply_item_parameter_overrides(record, {"item-000009": {"sharpening": 0.5}})


def test_item_geometry_override_runs_without_changing_plan_hash(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    _image(tmp_path / "inputs" / "b.png", (40, 50, 60))
    plan = _batch_plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)
    overlay = build_geometry_request(
        scale=4.0,
        width=None,
        height=None,
        long_edge=None,
        megapixels=None,
        physical_width=None,
        physical_height=None,
        physical_unit=None,
        ppi=None,
        restore_1x=False,
    )
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=fingerprint,
        item_geometry_overrides={"item-000002": overlay},
    )

    assert record.plan_hash == plan.plan_hash
    assert record.items[0].execution.source is BatchItemExecutionSource.INHERIT
    assert record.items[1].execution.source is BatchItemExecutionSource.OVERRIDE
    assert record.items[1].execution.geometry_request.scale == 4.0
    with Image.open(record.items[0].delivered_output) as first:
        assert first.size == (16, 12)
    with Image.open(record.items[1].delivered_output) as second:
        assert second.size == (32, 24)


def test_item_geometry_override_unknown_id_is_refused(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    plan = _batch_plan(tmp_path)
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
    )
    overlay = build_geometry_request(
        scale=4.0,
        width=None,
        height=None,
        long_edge=None,
        megapixels=None,
        physical_width=None,
        physical_height=None,
        physical_unit=None,
        ppi=None,
        restore_1x=False,
    )
    with pytest.raises(ValueError, match="unknown batch item ids"):
        apply_item_geometry_overrides(record, {"item-000009": overlay})


def test_item_format_override_runs_without_changing_plan_hash(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    _image(tmp_path / "inputs" / "b.png", (40, 50, 60))
    plan = _batch_plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)
    record, batch_directory = BatchRunner().run(
        plan=plan,
        job_fingerprint=fingerprint,
        item_format_overrides={"item-000002": {"format": DeliveryFormat.JPEG}},
    )

    assert record.plan_hash == plan.plan_hash
    assert record.items[0].execution.source is BatchItemExecutionSource.INHERIT
    assert record.items[1].execution.source is BatchItemExecutionSource.OVERRIDE
    assert record.items[1].execution.delivery_spec.format is DeliveryFormat.JPEG
    assert Path(record.items[0].delivered_output).suffix == ".png"
    assert Path(record.items[1].delivered_output).suffix == ".jpg"
    with Image.open(record.items[1].delivered_output) as second:
        assert second.format == "JPEG"
    reloaded = BatchRecord.model_validate_json(
        (batch_directory / "batch.json").read_text(encoding="utf-8")
    )
    assert reloaded.items[1].input.destination.endswith(".jpg")


def test_item_format_override_unknown_id_is_refused(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    plan = _batch_plan(tmp_path)
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
    )
    with pytest.raises(ValueError, match="unknown batch item ids"):
        apply_item_format_overrides(record, {"item-000009": {"format": DeliveryFormat.JPEG}})


def test_item_format_override_refuses_jpeg_on_alpha(tmp_path: Path) -> None:
    path = tmp_path / "inputs" / "a.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (8, 6), (10, 20, 30, 255)).save(path)
    plan = _batch_plan(tmp_path)
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
    )
    with pytest.raises(ValueError, match="alpha source"):
        apply_item_format_overrides(record, {"item-000001": {"format": DeliveryFormat.JPEG}})


def test_item_model_override_is_recorded_without_changing_plan_hash(tmp_path: Path) -> None:
    from raster_upscale.batch.effective import materialize_effective_record

    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    _image(tmp_path / "inputs" / "b.png", (40, 50, 60))
    plan = _batch_plan(tmp_path)
    record = materialize_effective_record(
        plan,
        item_model_overrides={"item-000002": "mflux-seedvr2-3b"},
    )

    assert record.plan_hash == plan.plan_hash
    assert record.items[0].execution.source is BatchItemExecutionSource.INHERIT
    assert record.items[0].execution.model_id == "lanczos"
    assert record.items[1].execution.source is BatchItemExecutionSource.OVERRIDE
    assert record.items[1].execution.model_id == "mflux-seedvr2-3b"


def test_item_model_override_unknown_id_is_refused(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    plan = _batch_plan(tmp_path)
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
    )
    with pytest.raises(ValueError, match="unknown batch item ids"):
        apply_item_model_overrides(record, {"item-000009": "realplksr-nomos"})


def _pause_after_first():
    pause = PauseToken()

    def on_progress(update) -> None:
        if update.phase == "batch-files" and update.current == 1:
            pause.pause("pause after first durable item", source="test")

    return pause, on_progress


def test_resume_plan_keeps_envelope_hash_when_frozen_item_has_overlays(
    tmp_path: Path,
) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    _image(tmp_path / "inputs" / "b.png", (40, 50, 60))
    plan = _batch_plan(tmp_path)
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
        item_format_overrides={"item-000002": {"format": DeliveryFormat.JPEG}},
    )
    frozen = [item.input.model_dump(mode="json") for item in record.items]
    assert frozen[1]["relative_output"].endswith(".jpg")

    resume_plan = _batch_plan(tmp_path, frozen_items=frozen)
    assert resume_plan.plan_hash == plan.plan_hash
    assert resume_plan.intent["inputs"][1]["relative_output"].endswith(".png")

    frozen[0]["source_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="resume batch item changed"):
        _batch_plan(tmp_path, frozen_items=frozen)


def test_item_format_override_resume_reuses_success_and_finishes_pending(
    tmp_path: Path,
) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    _image(tmp_path / "inputs" / "b.png", (40, 50, 60))
    plan = _batch_plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)
    pause, on_progress = _pause_after_first()
    paused, batch_directory = BatchRunner().run(
        plan=plan,
        job_fingerprint=fingerprint,
        progress=on_progress,
        pause=pause,
        item_format_overrides={"item-000001": {"format": DeliveryFormat.JPEG}},
    )
    first_output = paused.items[0].delivered_output
    assert Path(first_output).suffix == ".jpg"
    assert paused.items[1].status is BatchItemStatus.PENDING

    frozen = [item.input.model_dump(mode="json") for item in paused.items]
    resume_plan = _batch_plan(tmp_path, frozen_items=frozen)
    resumed, resumed_directory = BatchRunner().run(
        plan=resume_plan,
        job_fingerprint=build_job_fingerprint(resume_plan),
        resume_batch=batch_directory,
    )

    assert resumed_directory == batch_directory
    assert resume_plan.plan_hash == plan.plan_hash
    assert resumed.items[0].delivered_output == first_output
    assert Path(resumed.items[0].delivered_output).suffix == ".jpg"
    assert Path(resumed.items[1].delivered_output).suffix == ".png"
    assert all(item.status is BatchItemStatus.SUCCEEDED for item in resumed.items)


def test_resume_refuses_new_item_overlays(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    _image(tmp_path / "inputs" / "b.png", (40, 50, 60))
    plan = _batch_plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)
    pause, on_progress = _pause_after_first()
    paused, batch_directory = BatchRunner().run(
        plan=plan,
        job_fingerprint=fingerprint,
        progress=on_progress,
        pause=pause,
    )
    frozen = [item.input.model_dump(mode="json") for item in paused.items]
    resume_plan = _batch_plan(tmp_path, frozen_items=frozen)
    with pytest.raises(ValueError, match="resume refuses new item overlays"):
        BatchRunner().run(
            plan=resume_plan,
            job_fingerprint=build_job_fingerprint(resume_plan),
            resume_batch=batch_directory,
            item_format_overrides={"item-000002": {"format": DeliveryFormat.JPEG}},
        )


def test_item_geometry_override_resume_keeps_overlay_without_new_flags(
    tmp_path: Path,
) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    _image(tmp_path / "inputs" / "b.png", (40, 50, 60))
    plan = _batch_plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)
    four_x = build_geometry_request(
        scale=4,
        width=None,
        height=None,
        long_edge=None,
        megapixels=None,
        physical_width=None,
        physical_height=None,
        physical_unit=None,
        ppi=None,
        restore_1x=False,
    )
    pause, on_progress = _pause_after_first()
    paused, batch_directory = BatchRunner().run(
        plan=plan,
        job_fingerprint=fingerprint,
        progress=on_progress,
        pause=pause,
        item_geometry_overrides={"item-000001": four_x},
    )
    with Image.open(paused.items[0].delivered_output) as first:
        assert first.size == (32, 24)

    frozen = [item.input.model_dump(mode="json") for item in paused.items]
    resume_plan = _batch_plan(tmp_path, frozen_items=frozen)
    resumed, _ = BatchRunner().run(
        plan=resume_plan,
        job_fingerprint=build_job_fingerprint(resume_plan),
        resume_batch=batch_directory,
    )

    assert resume_plan.plan_hash == plan.plan_hash
    with Image.open(resumed.items[0].delivered_output) as first:
        assert first.size == (32, 24)
    with Image.open(resumed.items[1].delivered_output) as second:
        assert second.size == (16, 12)
