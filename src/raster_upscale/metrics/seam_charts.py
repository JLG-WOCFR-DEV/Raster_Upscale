from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
from PIL import Image

from raster_upscale.image.io import sha256_file
from raster_upscale.storage import write_json_atomic
from raster_upscale.tiling.grid import plan_context_tiles

PROTOCOL_ID = "seam-calibration-v1"
CHART_WIDTH = 96
CHART_HEIGHT = 64
DEFAULT_VERTICAL_BOUNDARY = 48
DEFAULT_HORIZONTAL_BOUNDARY = 32


ChartKind = Literal["absent", "injected", "crossing-edge"]
ChartSplit = Literal["calibration", "holdout"]
Orientation = Literal["vertical", "horizontal"]


@dataclass(frozen=True)
class SeamChartSpec:
    case_id: str
    split: ChartSplit
    kind: ChartKind
    orientation: Orientation
    amplitude: int
    offset: int
    declared_boundary: int
    width: int = CHART_WIDTH
    height: int = CHART_HEIGHT
    source_width: int | None = None
    source_height: int | None = None
    tile_size: int | None = None
    tile_overlap: int | None = None
    scale: int = 1


@dataclass(frozen=True)
class SeamChart:
    spec: SeamChartSpec
    output_path: Path
    reference_path: Path
    sidecar_path: Path
    output_sha256: str
    reference_sha256: str
    vertical_boundaries: tuple[int, ...]
    horizontal_boundaries: tuple[int, ...]


def seam_calibration_specs() -> tuple[SeamChartSpec, ...]:
    """Frozen calibration/holdout chart list. Changing it increments the protocol."""
    return (
        SeamChartSpec("cal-absent-v", "calibration", "absent", "vertical", 0, 0, 48),
        SeamChartSpec("cal-injected-a06-o0", "calibration", "injected", "vertical", 6, 0, 48),
        SeamChartSpec("cal-injected-a12-o0", "calibration", "injected", "vertical", 12, 0, 48),
        SeamChartSpec("cal-injected-a24-o0", "calibration", "injected", "vertical", 24, 0, 48),
        SeamChartSpec("cal-injected-a12-om3", "calibration", "injected", "vertical", 12, -3, 48),
        SeamChartSpec("cal-injected-a12-op3", "calibration", "injected", "vertical", 12, 3, 48),
        SeamChartSpec(
            "cal-crossing-edge-v",
            "calibration",
            "crossing-edge",
            "vertical",
            40,
            0,
            48,
        ),
        SeamChartSpec(
            "cal-scale-x2-a12",
            "calibration",
            "injected",
            "vertical",
            12,
            0,
            48,
            width=96,
            height=64,
            scale=2,
        ),
        SeamChartSpec(
            "cal-overlap-tile32",
            "calibration",
            "injected",
            "vertical",
            12,
            0,
            64,
            width=128,
            height=64,
            source_width=64,
            source_height=32,
            tile_size=32,
            tile_overlap=8,
            scale=2,
        ),
        SeamChartSpec("hold-injected-a08-o0", "holdout", "injected", "vertical", 8, 0, 48),
        SeamChartSpec("hold-injected-a16-o0", "holdout", "injected", "vertical", 16, 0, 48),
        SeamChartSpec("hold-injected-a12-op5", "holdout", "injected", "vertical", 12, 5, 48),
        SeamChartSpec(
            "hold-crossing-edge-v",
            "holdout",
            "crossing-edge",
            "vertical",
            28,
            0,
            48,
        ),
        SeamChartSpec(
            "hold-scale-x4-a12",
            "holdout",
            "injected",
            "vertical",
            12,
            0,
            96,
            width=192,
            height=128,
            scale=4,
        ),
    )


def write_seam_charts(directory: Path) -> tuple[SeamChart, ...]:
    directory.mkdir(parents=True, exist_ok=True)
    return tuple(write_seam_chart(directory, spec) for spec in seam_calibration_specs())


def write_seam_chart(directory: Path, spec: SeamChartSpec) -> SeamChart:
    directory.mkdir(parents=True, exist_ok=True)
    reference, output = _render_pair(spec)
    output_path = directory / f"{spec.case_id}-output.png"
    reference_path = directory / f"{spec.case_id}-reference.png"
    sidecar_path = directory / f"{spec.case_id}.json"
    Image.fromarray(output, mode="RGB").save(output_path)
    Image.fromarray(reference, mode="RGB").save(reference_path)
    vertical, horizontal = _declared_boundaries(spec)
    sidecar = {
        "protocol": PROTOCOL_ID,
        "case_id": spec.case_id,
        "split": spec.split,
        "kind": spec.kind,
        "orientation": spec.orientation,
        "amplitude": spec.amplitude,
        "offset": spec.offset,
        "declared_boundary": spec.declared_boundary,
        "width": spec.width,
        "height": spec.height,
        "scale": spec.scale,
        "tile_size": spec.tile_size,
        "tile_overlap": spec.tile_overlap,
        "vertical_boundaries": list(vertical),
        "horizontal_boundaries": list(horizontal),
    }
    write_json_atomic(sidecar_path, sidecar)
    return SeamChart(
        spec=spec,
        output_path=output_path,
        reference_path=reference_path,
        sidecar_path=sidecar_path,
        output_sha256=sha256_file(output_path),
        reference_sha256=sha256_file(reference_path),
        vertical_boundaries=vertical,
        horizontal_boundaries=horizontal,
    )


def output_tile_boundaries(
    *,
    source_width: int,
    source_height: int,
    tile_size: int,
    overlap: int,
    scale: int,
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    tiles = plan_context_tiles(
        source_width,
        source_height,
        tile_size=tile_size,
        overlap=overlap,
    )
    vertical = tuple(
        sorted({tile.core_left * scale for tile in tiles if tile.core_left > 0})
    )
    horizontal = tuple(
        sorted({tile.core_top * scale for tile in tiles if tile.core_top > 0})
    )
    return vertical, horizontal


def _declared_boundaries(spec: SeamChartSpec) -> tuple[tuple[int, ...], tuple[int, ...]]:
    if spec.tile_size is not None:
        if spec.source_width is None or spec.source_height is None or spec.tile_overlap is None:
            raise ValueError(f"{spec.case_id} is missing tile geometry")
        return output_tile_boundaries(
            source_width=spec.source_width,
            source_height=spec.source_height,
            tile_size=spec.tile_size,
            overlap=spec.tile_overlap,
            scale=spec.scale,
        )
    if spec.orientation == "vertical":
        return (spec.declared_boundary,), ()
    return (), (spec.declared_boundary,)


def _render_pair(spec: SeamChartSpec) -> tuple[np.ndarray, np.ndarray]:
    reference = _gradient(spec.width, spec.height)
    output = reference.copy()
    seam_at = spec.declared_boundary + spec.offset
    if spec.kind == "absent":
        return reference, output
    if spec.kind == "crossing-edge":
        _apply_step(reference, spec.orientation, spec.declared_boundary, spec.amplitude)
        _apply_step(output, spec.orientation, spec.declared_boundary, spec.amplitude)
        return reference, output
    _apply_step(output, spec.orientation, seam_at, spec.amplitude)
    return reference, output


def _gradient(width: int, height: int) -> np.ndarray:
    x = np.linspace(16, 200, width, dtype=np.float32)
    y = np.linspace(0, 24, height, dtype=np.float32)[:, None]
    plane = np.clip(x[None, :] + y, 0, 255)
    return np.stack([plane, plane, plane], axis=2).astype(np.uint8)


def _apply_step(
    image: np.ndarray,
    orientation: Orientation,
    position: int,
    amplitude: int,
) -> None:
    if amplitude == 0:
        return
    height, width = image.shape[:2]
    if orientation == "vertical":
        clipped = min(max(position, 0), width)
        stepped = image[:, clipped:, :].astype(np.int16) + amplitude
        image[:, clipped:, :] = np.clip(stepped, 0, 255).astype(np.uint8)
    else:
        clipped = min(max(position, 0), height)
        stepped = image[clipped:, :, :].astype(np.int16) + amplitude
        image[clipped:, :, :] = np.clip(stepped, 0, 255).astype(np.uint8)
