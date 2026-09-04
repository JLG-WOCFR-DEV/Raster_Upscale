"""Desktop transport validation; all pixel arithmetic stays in the shared planner."""

from __future__ import annotations

from typing import Any

from raster_upscale.batch.geometry import BatchGeometryRequest, GeometryMode


def validate_desktop_geometry(
    values: dict[str, list[str]], flags: set[str]
) -> BatchGeometryRequest:
    groups = {
        GeometryMode.SCALE: {"--scale"},
        GeometryMode.DIMENSIONS: {"--width", "--height"},
        GeometryMode.LONG_EDGE: {"--long-edge"},
        GeometryMode.MEGAPIXELS: {"--megapixels"},
        GeometryMode.PHYSICAL: {
            "--physical-width",
            "--physical-height",
            "--physical-unit",
            "--ppi",
        },
        GeometryMode.RESTORE_1X: {"--restore-1x"},
    }
    selected = [mode for mode, options in groups.items() if options & flags]
    if len(selected) != 1:
        raise ValueError("desktop execution requires exactly one explicit geometry target")
    mode = selected[0]
    fields: dict[str, Any] = {
        option.removeprefix("--").replace("-", "_"): entries[0]
        for option, entries in values.items()
        if option in groups[mode]
    }
    for field in ("width", "height", "long_edge"):
        if field in fields:
            try:
                fields[field] = int(fields[field])
            except ValueError as error:
                raise ValueError(f"desktop geometry {field} must be an integer") from error
    # Unlike the interactive CLI, the desktop must send its physical unit explicitly.
    request = BatchGeometryRequest.model_validate({"mode": mode, **fields})
    if mode is GeometryMode.SCALE and request.scale not in (2, 4):
        raise ValueError("desktop execution scale must be 2 or 4")
    return request
