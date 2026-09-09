from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from raster_upscale.batch.geometry import BatchGeometryRequest
from raster_upscale.batch.identity import reorder_by_item_id
from raster_upscale.batch.overrides import (
    apply_item_format_overrides,
    apply_item_geometry_overrides,
    apply_item_model_overrides,
    apply_item_parameter_overrides,
)
from raster_upscale.batch.schema import (
    BatchInputRecord,
    BatchItemExecutionSource,
    BatchItemRecord,
    BatchRecord,
    DeliverySpec,
    build_item_execution,
    sync_inherited_executions,
)
from raster_upscale.manifests.parameters import resolve_parameters
from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.planning.preflight import PreflightPlan
from raster_upscale.recipes.schema import UpscaleRecipe


def build_preview_batch_record(plan: PreflightPlan) -> BatchRecord:
    if plan.command != "batch.run":
        raise ValueError("effective item plan requires a batch.run plan")
    intent = plan.intent
    model_id = str(intent["model_id"])
    geometry_request = BatchGeometryRequest.model_validate(intent["geometry_request"])
    delivery_spec = DeliverySpec.model_validate(intent["delivery"])
    parameters = dict(intent.get("parameters") or {})
    return BatchRecord(
        batch_id="preview",
        created_at=datetime.now(UTC),
        plan_hash=plan.plan_hash,
        model_id=model_id,
        device=str(intent["device"]),
        dtype=str(intent["dtype"]),
        seed=intent.get("seed"),
        scale=(float(intent["scale"]) if intent.get("scale") is not None else None),
        geometry_request=geometry_request,
        parameters=parameters,
        output_root=str(intent["output_root"]),
        output_directory=str(intent["output_directory"]),
        preserve_tree=bool(intent.get("preserve_tree")),
        name_suffix=str(intent.get("name_suffix") or ""),
        name_template=intent.get("name_template"),
        conflict_policy=str(intent["conflict_policy"]),
        delivery_spec=delivery_spec,
        pipeline=dict(intent["pipeline"]),
        items=[
            BatchItemRecord(
                input=BatchInputRecord.model_validate(item),
                execution=build_item_execution(
                    source=BatchItemExecutionSource.INHERIT,
                    model_id=model_id,
                    parameters=parameters,
                    geometry_request=geometry_request,
                    delivery_spec=delivery_spec,
                ),
            )
            for item in intent["inputs"]
        ],
    )


def materialize_effective_record(
    plan: PreflightPlan,
    *,
    item_parameter_overrides: dict[str, dict[str, Any]] | None = None,
    item_geometry_overrides: dict[str, BatchGeometryRequest] | None = None,
    item_format_overrides: dict[str, dict[str, Any]] | None = None,
    item_model_overrides: dict[str, str] | None = None,
    item_order: list[str] | None = None,
) -> BatchRecord:
    record = build_preview_batch_record(plan)
    if item_order:
        record.items = reorder_by_item_id(
            record.items,
            lambda item: item.input.item_id,
            item_order,
        )
    if item_parameter_overrides:
        apply_item_parameter_overrides(record, item_parameter_overrides)
    if item_geometry_overrides:
        apply_item_geometry_overrides(record, item_geometry_overrides)
    if item_format_overrides:
        apply_item_format_overrides(record, item_format_overrides)
    if item_model_overrides:
        apply_item_model_overrides(record, item_model_overrides)
    record.parameters = resolve_parameters(
        ManifestRepository().get(record.model_id),
        record.parameters,
    )
    sync_inherited_executions(record)
    UpscaleRecipe.model_validate(plan.intent["recipe"])
    return record


def serialize_effective_items(record: BatchRecord) -> list[dict[str, Any]]:
    return [
        {
            "item_id": item.input.item_id,
            "source_path": item.input.source_path,
            "model_id": item.execution.model_id,
            "parameters": item.execution.parameters,
            "geometry_request": item.execution.geometry_request.model_dump(mode="json"),
            "target_width": item.input.target_width,
            "target_height": item.input.target_height,
            "delivery_spec": item.execution.delivery_spec.model_dump(mode="json"),
            "relative_output": item.input.relative_output,
            "destination": item.input.destination,
            "identity_sha256": item.execution.identity_sha256,
            "source": item.execution.source.value,
        }
        for item in record.items
    ]
