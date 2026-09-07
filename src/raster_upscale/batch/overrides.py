from __future__ import annotations

from typing import Any

from raster_upscale.batch.geometry import BatchGeometryRequest
from raster_upscale.batch.schema import (
    BatchItemExecutionSource,
    BatchRecord,
    build_item_execution,
)
from raster_upscale.manifests.parameters import resolve_parameters
from raster_upscale.manifests.repository import ManifestRepository


def apply_item_parameter_overrides(
    record: BatchRecord,
    overlays: dict[str, dict[str, Any]],
) -> None:
    if not overlays:
        return
    known = {item.input.item_id for item in record.items}
    unknown = sorted(set(overlays) - known)
    if unknown:
        raise ValueError(f"unknown batch item ids for --item-param: {unknown}")
    manifest = ManifestRepository().get(record.model_id)
    for item in record.items:
        extra = overlays.get(item.input.item_id)
        if extra is None:
            continue
        resolved = resolve_parameters(manifest, {**record.parameters, **extra})
        matches_defaults = (
            item.execution.model_id == record.model_id
            and resolved == record.parameters
            and item.execution.geometry_request == record.geometry_request
            and item.execution.delivery_spec == record.delivery_spec
        )
        item.execution = build_item_execution(
            source=(
                BatchItemExecutionSource.INHERIT
                if matches_defaults
                else BatchItemExecutionSource.OVERRIDE
            ),
            model_id=item.execution.model_id,
            parameters=resolved,
            geometry_request=item.execution.geometry_request,
            delivery_spec=item.execution.delivery_spec,
        )


def apply_item_geometry_overrides(
    record: BatchRecord,
    overlays: dict[str, BatchGeometryRequest],
) -> None:
    if not overlays:
        return
    known = {item.input.item_id for item in record.items}
    unknown = sorted(set(overlays) - known)
    if unknown:
        raise ValueError(f"unknown batch item ids for --item-geometry: {unknown}")
    for item in record.items:
        request = overlays.get(item.input.item_id)
        if request is None:
            continue
        matches_defaults = (
            item.execution.model_id == record.model_id
            and item.execution.parameters == record.parameters
            and request == record.geometry_request
            and item.execution.delivery_spec == record.delivery_spec
        )
        item.execution = build_item_execution(
            source=(
                BatchItemExecutionSource.INHERIT
                if matches_defaults
                else BatchItemExecutionSource.OVERRIDE
            ),
            model_id=item.execution.model_id,
            parameters=item.execution.parameters,
            geometry_request=request,
            delivery_spec=item.execution.delivery_spec,
        )
