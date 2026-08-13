from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageCms

from raster_upscale.color.icc import freeze_icc_creation_datetime
from raster_upscale.storage import write_json_atomic

CHART_WIDTH = 256
CHART_HEIGHT = 192
LINE_MARGIN = 24


@dataclass(frozen=True)
class LineSpec:
    line_id: str
    kind: str
    x0: int
    y0: int
    x1: int
    y1: int


@dataclass(frozen=True)
class LineChart:
    path: Path
    mask_path: Path
    sidecar_path: Path
    width: int
    height: int
    lines: tuple[LineSpec, ...]
    mask: NDArray[np.bool_]


def write_line_chart(directory: Path) -> LineChart:
    directory.mkdir(parents=True, exist_ok=True)
    width, height = CHART_WIDTH, CHART_HEIGHT
    pixels = np.zeros((height, width, 3), dtype=np.uint8)
    mask = np.zeros((height, width), dtype=bool)
    lines = (
        LineSpec("horizontal", "axis", LINE_MARGIN, height // 3, width - LINE_MARGIN - 1, height // 3),
        LineSpec(
            "vertical",
            "axis",
            width // 3,
            LINE_MARGIN,
            width // 3,
            height - LINE_MARGIN - 1,
        ),
        LineSpec(
            "diagonal",
            "diagonal",
            LINE_MARGIN,
            LINE_MARGIN,
            width - LINE_MARGIN - 1,
            height - LINE_MARGIN - 1,
        ),
    )
    for line in lines:
        line_mask = rasterize_line(line, width, height)
        mask |= line_mask
        pixels[line_mask] = 255
    icc = freeze_icc_creation_datetime(
        ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    )
    image_path = directory / "line-chart.png"
    mask_path = directory / "line-mask.png"
    Image.fromarray(pixels, mode="RGB").save(image_path, icc_profile=icc)
    Image.fromarray((mask.astype(np.uint8) * 255), mode="L").save(mask_path)
    sidecar = directory / "line-chart.json"
    write_json_atomic(
        sidecar,
        {
            "schema_version": 1,
            "document_type": "line-chart",
            "width": width,
            "height": height,
            "lines": [
                {
                    "line_id": line.line_id,
                    "kind": line.kind,
                    "x0": line.x0,
                    "y0": line.y0,
                    "x1": line.x1,
                    "y1": line.y1,
                }
                for line in lines
            ],
        },
    )
    return LineChart(
        path=image_path,
        mask_path=mask_path,
        sidecar_path=sidecar,
        width=width,
        height=height,
        lines=lines,
        mask=mask,
    )


def load_line_chart(directory: Path) -> LineChart:
    sidecar = directory / "line-chart.json"
    payload = json.loads(sidecar.read_text(encoding="utf-8"))
    if payload.get("document_type") != "line-chart":
        raise ValueError(f"not a line chart sidecar: {sidecar}")
    with Image.open(directory / "line-mask.png") as mask_image:
        mask = np.asarray(mask_image.convert("L")) > 127
    lines = tuple(
        LineSpec(
            line_id=str(item["line_id"]),
            kind=str(item["kind"]),
            x0=int(item["x0"]),
            y0=int(item["y0"]),
            x1=int(item["x1"]),
            y1=int(item["y1"]),
        )
        for item in payload["lines"]
    )
    return LineChart(
        path=directory / "line-chart.png",
        mask_path=directory / "line-mask.png",
        sidecar_path=sidecar,
        width=int(payload["width"]),
        height=int(payload["height"]),
        lines=lines,
        mask=mask,
    )


def rasterize_line(line: LineSpec, width: int, height: int) -> NDArray[np.bool_]:
    mask = np.zeros((height, width), dtype=bool)
    for x, y in _bresenham(line.x0, line.y0, line.x1, line.y1):
        if 0 <= y < height and 0 <= x < width:
            mask[y, x] = True
    return mask


def nearest_scale_mask(mask: NDArray[np.bool_], scale: int) -> NDArray[np.bool_]:
    if scale < 1:
        raise ValueError("line mask scale must be a positive integer")
    if scale == 1:
        return mask
    height, width = mask.shape
    return (
        np.asarray(
            Image.fromarray(mask.astype(np.uint8) * 255, mode="L").resize(
                (width * scale, height * scale),
                resample=Image.Resampling.NEAREST,
            )
        )
        > 127
    )


def _bresenham(x0: int, y0: int, x1: int, y1: int) -> list[tuple[int, int]]:
    points: list[tuple[int, int]] = []
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    error = dx + dy
    x, y = x0, y0
    while True:
        points.append((x, y))
        if x == x1 and y == y1:
            break
        doubled = 2 * error
        if doubled >= dy:
            error += dy
            x += sx
        if doubled <= dx:
            error += dx
            y += sy
    return points
