from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageCms

from raster_upscale.color.icc import freeze_icc_creation_datetime
from raster_upscale.storage import write_json_atomic

# 5x7 bitmap digits. No system font: the chart must be hash-stable.
_DIGIT_BITMAPS: dict[str, tuple[str, ...]] = {
    "0": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00010", "00100", "01000", "11111"),
    "3": ("01110", "10001", "00001", "00110", "00001", "10001", "01110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("01110", "10000", "11110", "10001", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00001", "01110"),
}

CELL_PX = 8
GLYPH_GAP = 16
CHART_MARGIN = 24
GLYPHS = tuple("0123456789")


@dataclass(frozen=True)
class GlyphBox:
    glyph_id: str
    character: str
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class GlyphChart:
    path: Path
    mask_path: Path
    sidecar_path: Path
    width: int
    height: int
    glyphs: tuple[GlyphBox, ...]
    mask: NDArray[np.bool_]


def write_glyph_chart(directory: Path) -> GlyphChart:
    directory.mkdir(parents=True, exist_ok=True)
    glyph_w = 5 * CELL_PX
    glyph_h = 7 * CELL_PX
    width = CHART_MARGIN * 2 + len(GLYPHS) * glyph_w + (len(GLYPHS) - 1) * GLYPH_GAP
    height = CHART_MARGIN * 2 + glyph_h
    pixels = np.zeros((height, width, 3), dtype=np.uint8)
    mask = np.zeros((height, width), dtype=bool)
    boxes: list[GlyphBox] = []
    for index, character in enumerate(GLYPHS):
        x = CHART_MARGIN + index * (glyph_w + GLYPH_GAP)
        y = CHART_MARGIN
        bitmap = _DIGIT_BITMAPS[character]
        for row, pattern in enumerate(bitmap):
            for column, bit in enumerate(pattern):
                if bit != "1":
                    continue
                y0 = y + row * CELL_PX
                x0 = x + column * CELL_PX
                pixels[y0 : y0 + CELL_PX, x0 : x0 + CELL_PX] = 255
                mask[y0 : y0 + CELL_PX, x0 : x0 + CELL_PX] = True
        boxes.append(
            GlyphBox(
                glyph_id=f"digit-{character}",
                character=character,
                x=x,
                y=y,
                width=glyph_w,
                height=glyph_h,
            )
        )
    icc = freeze_icc_creation_datetime(
        ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    )
    image_path = directory / "glyph-chart.png"
    mask_path = directory / "glyph-mask.png"
    Image.fromarray(pixels, mode="RGB").save(image_path, icc_profile=icc)
    Image.fromarray((mask.astype(np.uint8) * 255), mode="L").save(mask_path)
    sidecar = directory / "glyph-chart.json"
    write_json_atomic(
        sidecar,
        {
            "schema_version": 1,
            "document_type": "glyph-chart",
            "width": width,
            "height": height,
            "cell_px": CELL_PX,
            "glyphs": [
                {
                    "glyph_id": box.glyph_id,
                    "character": box.character,
                    "x": box.x,
                    "y": box.y,
                    "width": box.width,
                    "height": box.height,
                }
                for box in boxes
            ],
        },
    )
    return GlyphChart(
        path=image_path,
        mask_path=mask_path,
        sidecar_path=sidecar,
        width=width,
        height=height,
        glyphs=tuple(boxes),
        mask=mask,
    )


def load_glyph_chart(directory: Path) -> GlyphChart:
    sidecar = directory / "glyph-chart.json"
    payload = json.loads(sidecar.read_text(encoding="utf-8"))
    if payload.get("document_type") != "glyph-chart":
        raise ValueError(f"not a glyph chart sidecar: {sidecar}")
    with Image.open(directory / "glyph-mask.png") as mask_image:
        mask = np.asarray(mask_image.convert("L")) > 127
    glyphs = tuple(
        GlyphBox(
            glyph_id=str(item["glyph_id"]),
            character=str(item["character"]),
            x=int(item["x"]),
            y=int(item["y"]),
            width=int(item["width"]),
            height=int(item["height"]),
        )
        for item in payload["glyphs"]
    )
    return GlyphChart(
        path=directory / "glyph-chart.png",
        mask_path=directory / "glyph-mask.png",
        sidecar_path=sidecar,
        width=int(payload["width"]),
        height=int(payload["height"]),
        glyphs=glyphs,
        mask=mask,
    )
