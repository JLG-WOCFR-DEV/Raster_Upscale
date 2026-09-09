from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from PIL import Image

from raster_upscale.batch.delivery import resolve_delivery_spec
from raster_upscale.batch.geometry import build_geometry_request
from raster_upscale.batch.runner import BatchRunner
from raster_upscale.batch.schema import BatchItemExecutionSource, BatchItemStatus, DeliveryFormat
from raster_upscale.conflicts import ConflictPolicy
from raster_upscale.image.io import sha256_file
from raster_upscale.jobs.fingerprint import build_job_fingerprint
from raster_upscale.jobs.journal import load_job_journal
from raster_upscale.jobs.schema import JobState
from raster_upscale.planning import build_batch_plan
from raster_upscale.recipes.repository import resolve_recipe
from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent
from raster_upscale.runs.orchestrator import RunExecutionError

ITEM_COUNT = 200


def _image(path: Path, color: tuple[int, int, int]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 6), color).save(path)
    return path


def _scale4():
    return build_geometry_request(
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


def _capacity(record) -> dict[str, int]:
    return {
        "planned": len(record.items),
        "succeeded": sum(item.status is BatchItemStatus.SUCCEEDED for item in record.items),
        "failed": sum(item.status is BatchItemStatus.FAILED for item in record.items),
        "skipped": sum(item.status is BatchItemStatus.SKIPPED for item in record.items),
        "pending": sum(item.status is BatchItemStatus.PENDING for item in record.items),
    }


def _batch_plan(tmp_path: Path, *, conflict_policy: ConflictPolicy = ConflictPolicy.SKIP):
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
        conflict_policy=conflict_policy,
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


def test_batch_schedules_two_hundred_light_items_with_isolated_override(
    tmp_path: Path,
) -> None:
    inputs = tmp_path / "inputs"
    outputs = tmp_path / "outputs"
    outputs.mkdir()
    for index in range(ITEM_COUNT):
        _image(inputs / f"img-{index:03d}.png", (index % 256, 20, 30))
        if 0 < index < ITEM_COUNT - 1:
            _image(outputs / f"img-{index:03d}-upscaled.png", (1, 1, 1))

    plan = _batch_plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)
    overlay_id = f"item-{ITEM_COUNT:06d}"
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=fingerprint,
        item_parameter_overrides={overlay_id: {"sharpening": 0.65}},
    )

    assert [item.input.item_id for item in record.items] == [
        f"item-{index:06d}" for index in range(1, ITEM_COUNT + 1)
    ]
    assert record.plan_hash == plan.plan_hash
    assert record.items[0].status is BatchItemStatus.SUCCEEDED
    assert record.items[0].execution.source is BatchItemExecutionSource.INHERIT
    assert all(item.status is BatchItemStatus.SKIPPED for item in record.items[1:-1])
    overlay = record.items[-1]
    assert overlay.input.item_id == overlay_id
    assert overlay.status is BatchItemStatus.SUCCEEDED
    assert overlay.execution.source is BatchItemExecutionSource.OVERRIDE
    assert overlay.execution.parameters["sharpening"] == 0.65
    assert overlay.executed_identity_sha256 == overlay.execution.identity_sha256
    assert overlay.execution.identity_sha256 != record.items[0].execution.identity_sha256
    assert _capacity(record) == {
        "planned": 200,
        "succeeded": 2,
        "failed": 0,
        "skipped": 198,
        "pending": 0,
    }
    assert record.model_session["session_loads"] == ["lanczos"]
    assert record.model_session["reuse_count"] == 2


def test_batch_renders_two_hundred_tiny_lanczos_items(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    (tmp_path / "outputs").mkdir()
    for index in range(ITEM_COUNT):
        _image(inputs / f"img-{index:03d}.png", (index % 256, 40, 50))

    plan = _batch_plan(tmp_path, conflict_policy=ConflictPolicy.FAIL)
    runner = BatchRunner()
    inferences = {"count": 0}
    original_run = runner.orchestrator.run

    def count_inferences(*args, **kwargs):
        inferences["count"] += 1
        return original_run(*args, **kwargs)

    with patch.object(runner.orchestrator, "run", side_effect=count_inferences):
        record, batch_directory = runner.run(
            plan=plan,
            job_fingerprint=build_job_fingerprint(plan),
        )

    counts = _capacity(record)
    assert counts == {
        "planned": 200,
        "succeeded": 200,
        "failed": 0,
        "skipped": 0,
        "pending": 0,
    }
    assert inferences["count"] == 200
    assert record.model_session["session_loads"] == ["lanczos"]
    assert record.model_session["reuse_count"] == 200
    assert load_job_journal(batch_directory / "job.json").state is JobState.SUCCEEDED
    assert [item.input.item_id for item in record.items] == [
        f"item-{index:06d}" for index in range(1, ITEM_COUNT + 1)
    ]
    for item in record.items:
        source = Path(item.input.source_path)
        delivered = Path(item.delivered_output)
        assert sha256_file(source) == item.input.source_sha256
        assert delivered.is_file()
        assert delivered.suffix == ".png"
        assert sha256_file(delivered) == item.delivered_output_sha256
        assert item.delivery is not None
        assert item.delivery.width == 16
        assert item.delivery.height == 12
        assert item.executed_identity_sha256 == item.execution.identity_sha256


def test_batch_renders_two_hundred_tiny_items_with_three_overlay_families(
    tmp_path: Path,
) -> None:
    inputs = tmp_path / "inputs"
    (tmp_path / "outputs").mkdir()
    for index in range(ITEM_COUNT):
        _image(inputs / f"img-{index:03d}.png", (index % 256, 80, 90))

    param_overlays: dict[str, dict[str, float]] = {}
    geometry_overlays = {}
    format_overlays: dict[str, dict[str, DeliveryFormat]] = {}
    for index in range(1, ITEM_COUNT + 1):
        item_id = f"item-{index:06d}"
        family = index % 3
        if family == 1:
            param_overlays[item_id] = {"sharpening": 0.65}
        elif family == 2:
            geometry_overlays[item_id] = _scale4()
        else:
            format_overlays[item_id] = {"format": DeliveryFormat.JPEG}

    plan = _batch_plan(tmp_path, conflict_policy=ConflictPolicy.FAIL)
    runner = BatchRunner()
    inferences = {"count": 0}
    original_run = runner.orchestrator.run

    def count_inferences(*args, **kwargs):
        inferences["count"] += 1
        return original_run(*args, **kwargs)

    with patch.object(runner.orchestrator, "run", side_effect=count_inferences):
        record, _ = runner.run(
            plan=plan,
            job_fingerprint=build_job_fingerprint(plan),
            item_parameter_overrides=param_overlays,
            item_geometry_overrides=geometry_overlays,
            item_format_overrides=format_overlays,
        )

    assert record.plan_hash == plan.plan_hash
    assert _capacity(record)["succeeded"] == 200
    assert inferences["count"] == 200
    assert record.model_session["session_loads"] == ["lanczos"]
    assert len({item.execution.model_id for item in record.items}) == 1
    sharpening = [item for item in record.items if item.input.item_id in param_overlays]
    geometry = [item for item in record.items if item.input.item_id in geometry_overlays]
    jpeg = [item for item in record.items if item.input.item_id in format_overlays]
    assert len(sharpening) == 67
    assert len(geometry) == 67
    assert len(jpeg) == 66
    assert all(item.execution.source is BatchItemExecutionSource.OVERRIDE for item in sharpening)
    assert all(item.execution.geometry_request.scale == 4.0 for item in geometry)
    assert all(Path(item.delivered_output).suffix == ".jpg" for item in jpeg)
    assert all(item.delivery is not None and item.delivery.width == 32 for item in geometry)
    assert all(item.delivery is not None and item.delivery.width == 16 for item in jpeg)
    assert all(
        sha256_file(Path(item.delivered_output)) == item.delivered_output_sha256
        for item in record.items
    )


def test_batch_two_hundred_collision_skips_and_isolated_failure(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    outputs = tmp_path / "outputs"
    outputs.mkdir()
    colliding = {10, 11, 12}
    for index in range(ITEM_COUNT):
        _image(inputs / f"img-{index:03d}.png", (index % 256, 5, 6))
        if index in colliding:
            _image(outputs / f"img-{index:03d}-upscaled.png", (9, 9, 9))

    plan = _batch_plan(tmp_path)
    runner = BatchRunner()
    original_run = runner.orchestrator.run
    failed_name = "img-004.png"

    def fail_one(*args, **kwargs):
        source_path = Path(kwargs["source_path"])
        if source_path.name == failed_name:
            failure_directory = Path(kwargs["output_root"]) / "failed-isolated"
            failure_directory.mkdir(parents=True)
            raise RunExecutionError("isolated synthetic failure", failure_directory)
        return original_run(*args, **kwargs)

    with patch.object(runner.orchestrator, "run", side_effect=fail_one):
        record, batch_directory = runner.run(
            plan=plan,
            job_fingerprint=build_job_fingerprint(plan),
        )

    assert _capacity(record) == {
        "planned": 200,
        "succeeded": 196,
        "failed": 1,
        "skipped": 3,
        "pending": 0,
    }
    failed = next(item for item in record.items if item.status is BatchItemStatus.FAILED)
    assert Path(failed.input.source_path).name == failed_name
    skipped_names = {
        Path(item.input.source_path).name
        for item in record.items
        if item.status is BatchItemStatus.SKIPPED
    }
    assert skipped_names == {"img-010.png", "img-011.png", "img-012.png"}
    first_hash = record.items[0].delivered_output_sha256
    assert Path(record.items[0].delivered_output).is_file()
    assert first_hash == sha256_file(Path(record.items[0].delivered_output))
    assert load_job_journal(batch_directory / "job.json").state is JobState.PARTIAL
    assert record.items[0].status is BatchItemStatus.SUCCEEDED
