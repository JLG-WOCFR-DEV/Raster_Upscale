"""HY-09 / A05 named ROIs: lashes, glyphs, real words — no ranking."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from raster_upscale.corpus.schema import RegionOfInterest
from raster_upscale.hallucination.chart import GlyphChart
from raster_upscale.hallucination.lines import LineChart

DEFAULT_SPEC_PATH = Path(__file__).resolve().parent / "builtin" / "a05-hybrid-rois-v1.yaml"
REQUIRED_ROLE_IDS = (
    "lashes",
    "hair-part",
    "skin-control",
    "glyph-s6",
    "line-s6",
    "word-funsd",
    "word-xfund",
    "logo-flat",
)
WORD_MIN_WIDTH = 32
WORD_MIN_HEIGHT = 16
WORD_MAX_WIDTH_RATIO = 0.85
LINE_PAD_PX = 8

# Single-face smoke portrait (variant != 4): center (320, 246) on 640×480.
_PORTRAIT_ROIS = (
    RegionOfInterest(id="lashes", label="Œil / cils", x=246, y=186, width=64, height=56),
    RegionOfInterest(id="hair-part", label="Raie / cheveux", x=292, y=62, width=56, height=80),
    RegionOfInterest(
        id="skin-control",
        label="Peau plane (contrôle)",
        x=300,
        y=300,
        width=64,
        height=48,
    ),
)
_LOGO_FLAT = RegionOfInterest(
    id="logo-flat",
    label="Aplat logo",
    x=118,
    y=168,
    width=64,
    height=64,
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HybridJpegSpec(StrictModel):
    funsd_xfund: list[int] = Field(min_length=1)
    synthetic_portrait: str


class HybridRole(StrictModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    split: Literal["synthetic", "real"]
    family: str
    label: str
    judges: list[str] = Field(min_length=1)
    placement: str


class HybridRoiCatalog(StrictModel):
    schema_version: Literal[1] = 1
    id: str
    title: str
    registered_at: str
    protocol: str
    preregistration: str
    recommendation_status: Literal["not-evaluated"]
    candidates_added: list[str]
    notes: str = ""
    splits: list[Literal["synthetic", "real"]]
    scales: list[int]
    jpeg: HybridJpegSpec
    exclusions: list[str] = Field(min_length=1)
    roles: list[HybridRole]


def load_hybrid_roi_catalog(path: Path | None = None) -> HybridRoiCatalog:
    payload = yaml.safe_load((path or DEFAULT_SPEC_PATH).read_text(encoding="utf-8"))
    catalog = HybridRoiCatalog.model_validate(payload)
    role_ids = [role.id for role in catalog.roles]
    missing = [role_id for role_id in REQUIRED_ROLE_IDS if role_id not in role_ids]
    if missing:
        raise ValueError(f"A05 hybrid ROI catalog missing roles: {missing}")
    if catalog.candidates_added:
        raise ValueError("HY-09 must not add engine candidates")
    if set(catalog.scales) != {2, 4}:
        raise ValueError("A05 hybrid ROI cells are ×2 and ×4, declared separately")
    if set(catalog.splits) != {"synthetic", "real"}:
        raise ValueError("A05 hybrid ROI splits must separate synthetic and real")
    return catalog


def hybrid_rois_for_family(family: str) -> list[RegionOfInterest]:
    if family == "portrait":
        return [roi.model_copy() for roi in _PORTRAIT_ROIS]
    if family == "illustration":
        return [_LOGO_FLAT.model_copy()]
    return []


def s6_glyph_rois(chart: GlyphChart) -> list[RegionOfInterest]:
    return [
        RegionOfInterest(
            id=f"glyph-s6-{box.character}",
            label=f"Glyphe S6 {box.character}",
            x=box.x,
            y=box.y,
            width=box.width,
            height=box.height,
        )
        for box in chart.glyphs
    ]


def s6_line_rois(chart: LineChart) -> list[RegionOfInterest]:
    rois: list[RegionOfInterest] = []
    for line in chart.lines:
        left = max(0, min(line.x0, line.x1) - LINE_PAD_PX)
        top = max(0, min(line.y0, line.y1) - LINE_PAD_PX)
        right = min(chart.width, max(line.x0, line.x1) + LINE_PAD_PX + 1)
        bottom = min(chart.height, max(line.y0, line.y1) + LINE_PAD_PX + 1)
        rois.append(
            RegionOfInterest(
                id=f"line-s6-{line.line_id}",
                label=f"Ligne S6 {line.line_id}",
                x=left,
                y=top,
                width=max(1, right - left),
                height=max(1, bottom - top),
            )
        )
    return rois


def word_roi_from_entities(
    entities: list[dict[str, Any]],
    *,
    image_width: int,
    image_height: int,
    roi_id: str,
    label: str,
    scale: float = 1.0,
) -> RegionOfInterest | None:
    """Pick the first alphanumeric word/entity that fits the A05 size gate."""
    for entity in entities:
        for candidate in _entity_boxes(entity):
            box = _xywh(
                candidate.get("box"),
                image_width=image_width,
                image_height=image_height,
                scale=scale,
            )
            if box is None:
                continue
            x, y, width, height = box
            if width < WORD_MIN_WIDTH or height < WORD_MIN_HEIGHT:
                continue
            if width > image_width * WORD_MAX_WIDTH_RATIO:
                continue
            if not _has_letter_or_digit(candidate.get("text")):
                continue
            return RegionOfInterest(id=roi_id, label=label, x=x, y=y, width=width, height=height)
    return None


def _entity_boxes(entity: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for word in entity.get("words") or []:
        if isinstance(word, dict):
            items.append(word)
    items.append(entity)
    return items


def _has_letter_or_digit(value: object) -> bool:
    return any(character.isalnum() for character in str(value))


def _xywh(
    raw: object,
    *,
    image_width: int,
    image_height: int,
    scale: float,
) -> tuple[int, int, int, int] | None:
    if isinstance(raw, dict):
        try:
            x = int(raw["x"])
            y = int(raw["y"])
            width = int(raw["width"])
            height = int(raw["height"])
        except (KeyError, TypeError, ValueError):
            return None
        right = x + width
        bottom = y + height
    elif isinstance(raw, (list, tuple)) and len(raw) == 4:
        try:
            x1, y1, x2, y2 = (int(value) for value in raw)
        except (TypeError, ValueError):
            return None
        x, right = sorted((x1, x2))
        y, bottom = sorted((y1, y2))
        width = right - x
        height = bottom - y
    else:
        return None
    if scale != 1.0:
        x = int(round(x * scale))
        y = int(round(y * scale))
        right = int(round(right * scale))
        bottom = int(round(bottom * scale))
        width = right - x
        height = bottom - y
    if min(x, y) < 0 or width <= 0 or height <= 0:
        return None
    if x + width > image_width or y + height > image_height:
        width = min(width, image_width - x)
        height = min(height, image_height - y)
    if width <= 0 or height <= 0:
        return None
    return x, y, width, height
