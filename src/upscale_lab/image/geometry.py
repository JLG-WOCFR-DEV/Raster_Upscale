from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TargetGeometry:
    source_width: int
    source_height: int
    target_width: int
    target_height: int
    effective_scale_x: float
    effective_scale_y: float


def resolve_target_geometry(
    source_width: int,
    source_height: int,
    *,
    scale: float | None = None,
    target_width: int | None = None,
    target_height: int | None = None,
) -> TargetGeometry:
    if source_width <= 0 or source_height <= 0:
        raise ValueError("source dimensions must be positive")
    if scale is not None and (target_width is not None or target_height is not None):
        raise ValueError("use either scale or target dimensions, not both")
    if scale is None and target_width is None and target_height is None:
        scale = 4.0

    if scale is not None:
        if scale <= 0:
            raise ValueError("scale must be positive")
        width = max(1, round(source_width * scale))
        height = max(1, round(source_height * scale))
    elif target_width is not None and target_height is not None:
        width, height = target_width, target_height
    elif target_width is not None:
        width = target_width
        height = max(1, round(source_height * (target_width / source_width)))
    else:
        assert target_height is not None
        height = target_height
        width = max(1, round(source_width * (target_height / source_height)))

    if width <= 0 or height <= 0:
        raise ValueError("target dimensions must be positive")

    return TargetGeometry(
        source_width=source_width,
        source_height=source_height,
        target_width=width,
        target_height=height,
        effective_scale_x=width / source_width,
        effective_scale_y=height / source_height,
    )
