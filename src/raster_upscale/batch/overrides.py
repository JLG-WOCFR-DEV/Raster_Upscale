from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Any

from raster_upscale.batch.delivery import resolve_delivery_spec
from raster_upscale.batch.geometry import BatchGeometryRequest, resolve_batch_geometry
from raster_upscale.batch.schema import (
    BatchItemExecutionSource,
    BatchItemRecord,
    BatchRecord,
    DeliveryFormat,
    DeliverySpec,
    build_item_execution,
)
from raster_upscale.conflicts import ConflictPolicy, resolve_destination
from raster_upscale.manifests.parameters import resolve_parameters
from raster_upscale.manifests.repository import ManifestError, ManifestRepository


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
        _set_item_execution(
            record,
            item,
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
        _align_item_geometry(item, request)
        _set_item_execution(
            record,
            item,
            model_id=item.execution.model_id,
            parameters=item.execution.parameters,
            geometry_request=request,
            delivery_spec=item.execution.delivery_spec,
        )


def apply_item_format_overrides(
    record: BatchRecord,
    overlays: dict[str, dict[str, Any]],
) -> None:
    if not overlays:
        return
    known = {item.input.item_id for item in record.items}
    unknown = sorted(set(overlays) - known)
    if unknown:
        raise ValueError(f"unknown batch item ids for --item-format: {unknown}")
    for item in record.items:
        extra = overlays.get(item.input.item_id)
        if extra is None:
            continue
        raw_format = extra["format"]
        output_format = (
            raw_format
            if isinstance(raw_format, DeliveryFormat)
            else DeliveryFormat(str(raw_format))
        )
        spec = resolve_delivery_spec(
            output_format=output_format,
            quality=extra.get("quality"),
            bit_depth=record.delivery_spec.bit_depth,
        )
        if spec.alpha_policy == "reject" and item.input.source_has_alpha:
            raise ValueError(
                f"JPEG overlay refuses an alpha source for {item.input.item_id}"
            )
        _align_item_destination(record, item, spec.extension)
        _set_item_execution(
            record,
            item,
            model_id=item.execution.model_id,
            parameters=item.execution.parameters,
            geometry_request=item.execution.geometry_request,
            delivery_spec=spec,
        )


def apply_item_model_overrides(record: BatchRecord, overlays: dict[str, str]) -> None:
    if not overlays:
        return
    known = {item.input.item_id for item in record.items}
    unknown = sorted(set(overlays) - known)
    if unknown:
        raise ValueError(f"unknown batch item ids for --item-model: {unknown}")
    repository = ManifestRepository()
    for item in record.items:
        model_id = overlays.get(item.input.item_id)
        if model_id is None:
            continue
        try:
            manifest = repository.get(model_id)
        except ManifestError as error:
            raise ValueError(str(error)) from error
        resolved = resolve_parameters(manifest, {})
        _set_item_execution(
            record,
            item,
            model_id=model_id,
            parameters=resolved,
            geometry_request=item.execution.geometry_request,
            delivery_spec=item.execution.delivery_spec,
        )


def _set_item_execution(
    record: BatchRecord,
    item: BatchItemRecord,
    *,
    model_id: str,
    parameters: dict[str, Any],
    geometry_request: BatchGeometryRequest,
    delivery_spec: DeliverySpec,
) -> None:
    matches_defaults = (
        model_id == record.model_id
        and parameters == record.parameters
        and geometry_request == record.geometry_request
        and delivery_spec == record.delivery_spec
    )
    item.execution = build_item_execution(
        source=(
            BatchItemExecutionSource.INHERIT
            if matches_defaults
            else BatchItemExecutionSource.OVERRIDE
        ),
        model_id=model_id,
        parameters=parameters,
        geometry_request=geometry_request,
        delivery_spec=delivery_spec,
    )


def _align_item_geometry(item: BatchItemRecord, request: BatchGeometryRequest) -> None:
    resolved = resolve_batch_geometry(
        request,
        source_width=item.input.source_width,
        source_height=item.input.source_height,
    )
    item.input.target_width = resolved.target_width
    item.input.target_height = resolved.target_height
    item.input.geometry = resolved


def _align_item_destination(
    record: BatchRecord,
    item: BatchItemRecord,
    extension: str,
) -> None:
    relative = PurePosixPath(item.input.relative_output).with_suffix(extension)
    requested = Path(item.input.destination).with_suffix(extension)
    if (
        PurePosixPath(item.input.relative_output) == relative
        and Path(item.input.destination) == requested
    ):
        return
    occupied = {
        Path(other.input.destination)
        for other in record.items
        if other.input.item_id != item.input.item_id
    }
    if requested in occupied:
        raise ValueError(
            f"item format overlay for {item.input.item_id} collides with another destination"
        )
    resolution = resolve_destination(
        requested,
        policy=ConflictPolicy(record.conflict_policy),
    )
    if resolution.destination in occupied:
        raise ValueError(
            f"item format overlay for {item.input.item_id} collides with another destination"
        )
    item.input.relative_output = relative.as_posix()
    item.input.destination = str(resolution.destination)
    item.input.conflict_action = resolution.action.value
