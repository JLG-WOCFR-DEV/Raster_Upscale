from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image

from raster_upscale.batch.delivery import encode_delivery_atomic, resolve_delivery_spec
from raster_upscale.batch.geometry import (
    BatchGeometryRequest,
    GeometryMode,
    build_geometry_request,
    resolve_batch_geometry,
)
from raster_upscale.batch.schema import BatchRecord, DeliveryFormat
from raster_upscale.conflicts import ConflictPolicy
from raster_upscale.planning import build_batch_plan
from raster_upscale.recipes.repository import resolve_recipe
from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent


@pytest.mark.parametrize(
    ("geometry_request", "expected", "mode"),
    [
        (BatchGeometryRequest(mode="scale", scale=2), (800, 400), "scale"),
        (BatchGeometryRequest(mode="dimensions", width=1000), (1000, 500), "dimensions"),
        (
            BatchGeometryRequest(mode="dimensions", width=1000, height=1000),
            (1000, 1000),
            "dimensions",
        ),
        (BatchGeometryRequest(mode="long-edge", long_edge=600), (600, 300), "long-edge"),
        (BatchGeometryRequest(mode="megapixels", megapixels=0.5), (1000, 500), "megapixels"),
        (BatchGeometryRequest(mode="restore-1x"), (400, 200), "restore-1x"),
    ],
)
def test_geometry_modes_resolve_explicit_pixel_targets(
    geometry_request: BatchGeometryRequest,
    expected: tuple[int, int],
    mode: str,
) -> None:
    resolved = resolve_batch_geometry(
        geometry_request,
        source_width=400,
        source_height=200,
    )

    assert (resolved.target_width, resolved.target_height) == expected
    assert resolved.mode.value == mode
    assert resolved.actual_megapixels == expected[0] * expected[1] / 1_000_000
    assert resolved.aspect_ratio_changed is (expected == (1000, 1000))


def test_physical_geometry_records_requested_and_realized_print_size() -> None:
    request = BatchGeometryRequest(
        mode="physical",
        physical_width=10,
        physical_unit="cm",
        ppi=300,
    )

    resolved = resolve_batch_geometry(request, source_width=400, source_height=200)

    assert (resolved.target_width, resolved.target_height) == (1181, 590)
    assert resolved.physical_output is not None
    assert resolved.physical_output["requested_width"] == 10
    assert resolved.physical_output["requested_height"] is None
    assert resolved.physical_output["actual_width"] == pytest.approx(9.9991333333)
    assert resolved.physical_output["actual_height"] == pytest.approx(4.9953333333)
    assert resolved.physical_output["unit"] == "cm"


def test_geometry_request_is_exclusive_and_has_explicit_default() -> None:
    assert _build_request().model_dump(exclude_none=True) == {
        "mode": GeometryMode.SCALE,
        "scale": 4.0,
        "rounding": "nearest-ties-to-even",
    }
    with pytest.raises(ValueError, match="exactly one geometry target"):
        _build_request(scale=2, width=800)
    with pytest.raises(ValueError, match="incomplete for mode physical"):
        _build_request(physical_width=10)
    with pytest.raises(ValueError, match="cannot contain"):
        BatchGeometryRequest(mode="scale", scale=2, ppi=300)


@pytest.mark.parametrize("output_format", [DeliveryFormat.PNG, DeliveryFormat.JPEG, DeliveryFormat.TIFF])
def test_delivery_encoder_verifies_requested_ppi(
    tmp_path: Path,
    output_format: DeliveryFormat,
) -> None:
    canonical = tmp_path / "canonical.png"
    Image.new("RGB", (9, 7), (20, 30, 40)).save(canonical)
    spec = resolve_delivery_spec(
        output_format=output_format,
        quality=(91 if output_format is DeliveryFormat.JPEG else None),
        bit_depth=8,
    )
    destination = tmp_path / f"delivery{spec.extension}"

    artifact = encode_delivery_atomic(
        canonical,
        destination,
        spec,
        resolution_ppi=300,
    )

    assert artifact.requested_resolution_ppi == 300
    assert artifact.output_resolution_ppi == pytest.approx(300, abs=0.02)
    with Image.open(destination) as image:
        assert image.info["dpi"][0] == pytest.approx(300, abs=0.02)


def test_physical_webp_is_rejected_before_execution(tmp_path: Path) -> None:
    source = _image(tmp_path / "input.png", (400, 200))
    with pytest.raises(ValueError, match="Physical sizing requires PNG, JPEG, or TIFF"):
        _plan(
            tmp_path,
            source,
            request=BatchGeometryRequest(
                mode="physical",
                physical_width=10,
                physical_unit="cm",
                ppi=300,
            ),
            output_format=DeliveryFormat.WEBP,
        )


def test_native_scale_only_model_rejects_non_native_geometry(tmp_path: Path) -> None:
    source = _image(tmp_path / "input.png", (400, 200))
    with pytest.raises(ValueError, match="does not declare arbitrary target sizing"):
        _plan(
            tmp_path,
            source,
            request=BatchGeometryRequest(mode="restore-1x"),
            model_id="pisasr",
            intent=UpscaleIntent.CREATIVE_EXPERIMENTAL,
        )


def test_user_batch_v2_migrates_to_frozen_v3_geometry(tmp_path: Path) -> None:
    source = _image(tmp_path / "input.png", (8, 6))
    plan = _plan(
        tmp_path,
        source,
        request=BatchGeometryRequest(mode="scale", scale=2),
    )
    intent = plan.intent
    payload = {
        "schema_version": 2,
        "document_type": "user-batch",
        "batch_id": "migration",
        "created_at": "2026-08-11T00:00:00Z",
        "completed_at": None,
        "plan_hash": plan.plan_hash,
        "model_id": "lanczos",
        "device": "cpu",
        "dtype": "uint8",
        "actual_dtype": None,
        "seed": 42,
        "scale": 2,
        "parameters": {},
        "output_root": str(tmp_path / "batch-runs"),
        "output_directory": str(tmp_path / "outputs"),
        "preserve_tree": False,
        "name_suffix": "-upscaled",
        "conflict_policy": "fail",
        "delivery_spec": intent["delivery"],
        "pipeline": intent["pipeline"],
        "model_session": {},
        "items": [
            {
                "input": {
                    key: value
                    for key, value in intent["inputs"][0].items()
                    if key != "geometry"
                },
                "status": "pending",
                "attempts": [],
                "run_directory": None,
                "canonical_output": None,
                "canonical_output_sha256": None,
                "delivered_output": None,
                "delivered_output_sha256": None,
                "delivery": None,
                "error": None,
            }
        ],
    }

    migrated = BatchRecord.model_validate_json(json.dumps(payload))

    assert migrated.schema_version == 3
    assert migrated.geometry_request == BatchGeometryRequest(mode="scale", scale=2)
    assert migrated.items[0].input.geometry.target_width == 16
    assert migrated.items[0].input.geometry.target_height == 12


def _build_request(**overrides) -> BatchGeometryRequest:
    values = {
        "scale": None,
        "width": None,
        "height": None,
        "long_edge": None,
        "megapixels": None,
        "physical_width": None,
        "physical_height": None,
        "physical_unit": None,
        "ppi": None,
        "restore_1x": False,
    }
    values.update(overrides)
    return build_geometry_request(**values)


def _image(path: Path, size: tuple[int, int]) -> Path:
    Image.new("RGB", size, (10, 20, 30)).save(path)
    return path


def _plan(
    tmp_path: Path,
    source: Path,
    *,
    request: BatchGeometryRequest,
    output_format: DeliveryFormat = DeliveryFormat.PNG,
    model_id: str = "lanczos",
    intent: UpscaleIntent = UpscaleIntent.RESTORE,
):
    return build_batch_plan(
        input_specifications=[str(source)],
        model_id=model_id,
        output_root=tmp_path / "batch-runs",
        output_directory=tmp_path / "outputs",
        geometry_request=request,
        device="cpu" if model_id == "lanczos" else "cuda",
        dtype="uint8" if model_id == "lanczos" else "fp16",
        seed=42,
        parameters={},
        model_path=None,
        preserve_tree=False,
        name_suffix="-upscaled",
        conflict_policy=ConflictPolicy.FAIL,
        continue_on_error=True,
        delivery_spec=resolve_delivery_spec(
            output_format=output_format,
            quality=(90 if output_format is DeliveryFormat.WEBP else None),
            bit_depth=8,
        ),
        recipe=resolve_recipe(
            model_id=model_id,
            intent=intent,
            domain=RecipeDomain.PHOTO,
            parameters={},
        ),
    )
