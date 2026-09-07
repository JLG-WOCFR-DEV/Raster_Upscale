from __future__ import annotations

from pathlib import Path

from PIL import Image

from raster_upscale.batch.delivery import resolve_delivery_spec
from raster_upscale.batch.geometry import build_geometry_request
from raster_upscale.batch.runner import BatchRunner
from raster_upscale.batch.schema import BatchItemExecutionSource, BatchItemStatus, DeliveryFormat
from raster_upscale.conflicts import ConflictPolicy
from raster_upscale.jobs.fingerprint import build_job_fingerprint
from raster_upscale.planning import build_batch_plan
from raster_upscale.recipes.repository import resolve_recipe
from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent

ITEM_COUNT = 200


def _image(path: Path, color: tuple[int, int, int]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 6), color).save(path)
    return path


def _batch_plan(tmp_path: Path):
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
        conflict_policy=ConflictPolicy.SKIP,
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
    assert all(
        item.status is BatchItemStatus.SKIPPED for item in record.items[1:-1]
    )
    overlay = record.items[-1]
    assert overlay.input.item_id == overlay_id
    assert overlay.status is BatchItemStatus.SUCCEEDED
    assert overlay.execution.source is BatchItemExecutionSource.OVERRIDE
    assert overlay.execution.parameters["sharpening"] == 0.65
    assert overlay.executed_identity_sha256 == overlay.execution.identity_sha256
    assert overlay.execution.identity_sha256 != record.items[0].execution.identity_sha256
