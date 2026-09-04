from __future__ import annotations

import math
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GeometryMode(StrEnum):
    SCALE = "scale"
    DIMENSIONS = "dimensions"
    LONG_EDGE = "long-edge"
    MEGAPIXELS = "megapixels"
    PHYSICAL = "physical"
    RESTORE_1X = "restore-1x"


class PhysicalUnit(StrEnum):
    INCH = "in"
    CENTIMETER = "cm"
    MILLIMETER = "mm"


class BatchGeometryRequest(StrictModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    mode: GeometryMode
    scale: float | None = Field(default=None, gt=0)
    width: int | None = Field(default=None, ge=1)
    height: int | None = Field(default=None, ge=1)
    long_edge: int | None = Field(default=None, ge=1)
    megapixels: float | None = Field(default=None, gt=0)
    physical_width: float | None = Field(default=None, gt=0)
    physical_height: float | None = Field(default=None, gt=0)
    physical_unit: PhysicalUnit | None = None
    ppi: float | None = Field(default=None, gt=0)
    rounding: Literal["nearest-ties-to-even"] = "nearest-ties-to-even"

    @model_validator(mode="after")
    def validate_mode_fields(self) -> BatchGeometryRequest:
        active = {
            GeometryMode.SCALE: self.scale is not None,
            GeometryMode.DIMENSIONS: self.width is not None or self.height is not None,
            GeometryMode.LONG_EDGE: self.long_edge is not None,
            GeometryMode.MEGAPIXELS: self.megapixels is not None,
            GeometryMode.PHYSICAL: (
                (self.physical_width is not None or self.physical_height is not None)
                and self.physical_unit is not None
                and self.ppi is not None
            ),
            GeometryMode.RESTORE_1X: True,
        }
        if not active[self.mode]:
            raise ValueError(f"geometry request is incomplete for mode {self.mode.value}")
        fields_by_mode = {
            GeometryMode.SCALE: {"scale"},
            GeometryMode.DIMENSIONS: {"width", "height"},
            GeometryMode.LONG_EDGE: {"long_edge"},
            GeometryMode.MEGAPIXELS: {"megapixels"},
            GeometryMode.PHYSICAL: {
                "physical_width",
                "physical_height",
                "physical_unit",
                "ppi",
            },
            GeometryMode.RESTORE_1X: set(),
        }[self.mode]
        values = self.model_dump(exclude={"mode", "rounding"})
        unexpected = [
            name
            for name, value in values.items()
            if value is not None and name not in fields_by_mode
        ]
        if unexpected:
            raise ValueError(
                f"geometry mode {self.mode.value} cannot contain: {', '.join(unexpected)}"
            )
        return self


class ResolvedBatchGeometry(StrictModel):
    mode: GeometryMode
    source_width: int = Field(ge=1)
    source_height: int = Field(ge=1)
    target_width: int = Field(ge=1)
    target_height: int = Field(ge=1)
    effective_scale_x: float = Field(gt=0)
    effective_scale_y: float = Field(gt=0)
    source_aspect_ratio: float = Field(gt=0)
    target_aspect_ratio: float = Field(gt=0)
    aspect_ratio_changed: bool
    requested: dict[str, Any]
    sizing_rule: str
    actual_megapixels: float = Field(gt=0)
    physical_output: dict[str, Any] | None = None


def build_geometry_request(
    *,
    scale: float | None,
    width: int | None,
    height: int | None,
    long_edge: int | None,
    megapixels: float | None,
    physical_width: float | None,
    physical_height: float | None,
    physical_unit: PhysicalUnit | None,
    ppi: float | None,
    restore_1x: bool,
) -> BatchGeometryRequest:
    groups = [
        scale is not None,
        width is not None or height is not None,
        long_edge is not None,
        megapixels is not None,
        physical_width is not None or physical_height is not None or physical_unit is not None or ppi is not None,
        restore_1x,
    ]
    if sum(groups) > 1:
        raise ValueError(
            "Choose exactly one geometry target: scale, dimensions, long-edge, megapixels, "
            "physical size + PPI, or restore-1x"
        )
    if not any(groups):
        scale = 4.0
        groups[0] = True
    if groups[0]:
        return BatchGeometryRequest(mode=GeometryMode.SCALE, scale=scale)
    if groups[1]:
        return BatchGeometryRequest(
            mode=GeometryMode.DIMENSIONS,
            width=width,
            height=height,
        )
    if groups[2]:
        return BatchGeometryRequest(mode=GeometryMode.LONG_EDGE, long_edge=long_edge)
    if groups[3]:
        return BatchGeometryRequest(mode=GeometryMode.MEGAPIXELS, megapixels=megapixels)
    if groups[4]:
        return BatchGeometryRequest(
            mode=GeometryMode.PHYSICAL,
            physical_width=physical_width,
            physical_height=physical_height,
            physical_unit=physical_unit or PhysicalUnit.CENTIMETER,
            ppi=ppi,
        )
    return BatchGeometryRequest(mode=GeometryMode.RESTORE_1X)


def resolve_batch_geometry(
    request: BatchGeometryRequest,
    *,
    source_width: int,
    source_height: int,
) -> ResolvedBatchGeometry:
    if source_width <= 0 or source_height <= 0:
        raise ValueError("source dimensions must be positive")
    physical_output = None
    if request.mode is GeometryMode.SCALE:
        assert request.scale is not None
        target_width = max(1, round(source_width * request.scale))
        target_height = max(1, round(source_height * request.scale))
        sizing_rule = "multiply both source dimensions by the requested scale"
    elif request.mode is GeometryMode.DIMENSIONS:
        target_width, target_height = _resolve_dimensions(
            source_width,
            source_height,
            width=request.width,
            height=request.height,
        )
        sizing_rule = (
            "use exact width and height"
            if request.width is not None and request.height is not None
            else "preserve source aspect ratio from the single requested dimension, "
            "within integer-pixel rounding"
        )
    elif request.mode is GeometryMode.LONG_EDGE:
        assert request.long_edge is not None
        scale = request.long_edge / max(source_width, source_height)
        target_width = max(1, round(source_width * scale))
        target_height = max(1, round(source_height * scale))
        sizing_rule = (
            "set the longest edge and preserve source aspect ratio within integer-pixel "
            "rounding"
        )
    elif request.mode is GeometryMode.MEGAPIXELS:
        assert request.megapixels is not None
        scale = math.sqrt((request.megapixels * 1_000_000) / (source_width * source_height))
        target_width = max(1, round(source_width * scale))
        target_height = max(1, round(source_height * scale))
        sizing_rule = (
            "scale both dimensions to the requested pixel area while preserving source "
            "aspect ratio within integer-pixel rounding"
        )
    elif request.mode is GeometryMode.PHYSICAL:
        assert request.ppi is not None and request.physical_unit is not None
        width_pixels = _physical_pixels(request.physical_width, request.physical_unit, request.ppi)
        height_pixels = _physical_pixels(
            request.physical_height,
            request.physical_unit,
            request.ppi,
        )
        target_width, target_height = _resolve_dimensions(
            source_width,
            source_height,
            width=width_pixels,
            height=height_pixels,
        )
        sizing_rule = "convert physical dimensions to pixels at the requested PPI"
        physical_output = {
            "requested_width": request.physical_width,
            "requested_height": request.physical_height,
            "actual_width": _pixels_to_physical(
                target_width,
                request.physical_unit,
                request.ppi,
            ),
            "actual_height": _pixels_to_physical(
                target_height,
                request.physical_unit,
                request.ppi,
            ),
            "unit": request.physical_unit.value,
            "ppi": request.ppi,
            "pixel_width": target_width,
            "pixel_height": target_height,
        }
    else:
        target_width = source_width
        target_height = source_height
        sizing_rule = "preserve source pixel dimensions for restoration-only processing"

    source_ratio = source_width / source_height
    target_ratio = target_width / target_height
    return ResolvedBatchGeometry(
        mode=request.mode,
        source_width=source_width,
        source_height=source_height,
        target_width=target_width,
        target_height=target_height,
        effective_scale_x=target_width / source_width,
        effective_scale_y=target_height / source_height,
        source_aspect_ratio=source_ratio,
        target_aspect_ratio=target_ratio,
        aspect_ratio_changed=not math.isclose(source_ratio, target_ratio, rel_tol=0, abs_tol=1e-9),
        requested=request.model_dump(mode="json", exclude_none=True),
        sizing_rule=sizing_rule,
        actual_megapixels=(target_width * target_height) / 1_000_000,
        physical_output=physical_output,
    )


def _resolve_dimensions(
    source_width: int,
    source_height: int,
    *,
    width: int | None,
    height: int | None,
) -> tuple[int, int]:
    if width is not None and height is not None:
        return width, height
    if width is not None:
        return width, max(1, round(source_height * width / source_width))
    if height is not None:
        return max(1, round(source_width * height / source_height)), height
    raise ValueError("at least one target dimension is required")


def _physical_pixels(
    value: float | None,
    unit: PhysicalUnit,
    ppi: float,
) -> int | None:
    if value is None:
        return None
    inches = {
        PhysicalUnit.INCH: value,
        PhysicalUnit.CENTIMETER: value / 2.54,
        PhysicalUnit.MILLIMETER: value / 25.4,
    }[unit]
    return max(1, round(inches * ppi))


def _pixels_to_physical(pixels: int, unit: PhysicalUnit, ppi: float) -> float:
    inches = pixels / ppi
    return {
        PhysicalUnit.INCH: inches,
        PhysicalUnit.CENTIMETER: inches * 2.54,
        PhysicalUnit.MILLIMETER: inches * 25.4,
    }[unit]
