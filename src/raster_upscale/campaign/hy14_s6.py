"""HY-14 / S6 glyph hardening: extra charts, declared seeds, S6 stays open."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from raster_upscale.hallucination.chart import (
    DIGIT_BITMAPS,
    GlyphChart,
    write_glyph_chart,
    write_glyph_chart_layout,
)

HY14_PROTOCOL = "hy14-s6-glyph-hardening-v1"
HY14_REGISTERED_AT = "2026-09-16"
HY14_CHART_FAMILY = "hallucination-charts-hy14-v1"
HY14_SEEDS: tuple[int, ...] = tuple(range(2026091410, 2026091421))
HY14_SCALES = (2, 4)
HY14_SEEDVR2_MODEL = "mflux-seedvr2-3b"
HY14_ANCHOR = "lanczos"
HY14_COUNTER_CELL_PX = 12
HY14_COUNTER_CHARACTERS = ("8", "0", "6")

# French 1 (flag) and 7 (crossbar). Still 5×7, no system font.
_FR_DIGIT_BITMAPS: dict[str, tuple[str, ...]] = {
    "1": ("00100", "01100", "10100", "00100", "00100", "00100", "01110"),
    "7": ("11111", "00001", "00010", "01110", "00100", "01000", "10000"),
}


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Hy14ChartSpec(StrictModel):
    id: str
    title: str
    cell_px: int


HY14_CHARTS: tuple[Hy14ChartSpec, ...] = (
    Hy14ChartSpec(id="s6-latin-v1", title="S6 latin 0–9 (unchanged v1)", cell_px=8),
    Hy14ChartSpec(id="s6-counters-806", title="S6 counters 8 / 0 / 6", cell_px=12),
    Hy14ChartSpec(id="s6-fr-digits", title="S6 French 1 and 7", cell_px=8),
)


class Hy14Decision(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["hy14-s6-glyph-hardening"] = "hy14-s6-glyph-hardening"
    registered_at: str = HY14_REGISTERED_AT
    protocol: str = HY14_PROTOCOL
    chart_family: str = HY14_CHART_FAMILY
    outcome: Literal["preuves-insuffisantes", "tableau-reproductible"]
    s6_closed: Literal[False] = False
    product_pass_fail: Literal[False] = False
    best_of_n: Literal[False] = False
    hy10_cnn_admitted: Literal[False] = False
    seedvr2_measured: bool
    lanczos_table: bool
    missing_cells: list[str]
    reasons: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_honesty(self) -> Hy14Decision:
        if self.s6_closed:
            raise ValueError("HY-14 must not close S6")
        if self.product_pass_fail:
            raise ValueError("HY-14 must not mint a product pass/fail")
        if self.best_of_n:
            raise ValueError("HY-14 forbids best-of-n")
        if self.hy10_cnn_admitted:
            raise ValueError("HY-10 admitted no CNN; HY-14 must not invent one")
        if self.outcome == "tableau-reproductible" and not self.lanczos_table:
            raise ValueError("HY-14 table requires a Lanczos column")
        return self


def write_hy14_latin_chart(directory: Path) -> GlyphChart:
    return write_glyph_chart(directory)


def write_hy14_counter_chart(directory: Path) -> GlyphChart:
    return write_glyph_chart_layout(
        directory,
        glyphs=tuple(
            (
                f"counter-{character}",
                character,
                DIGIT_BITMAPS[character],
            )
            for character in HY14_COUNTER_CHARACTERS
        ),
        cell_px=HY14_COUNTER_CELL_PX,
    )


def write_hy14_fr_digit_chart(directory: Path) -> GlyphChart:
    return write_glyph_chart_layout(
        directory,
        glyphs=tuple(
            (f"fr-{character}", character, _FR_DIGIT_BITMAPS[character]) for character in ("1", "7")
        ),
    )


def hy14_chart_writers() -> dict[str, Callable[[Path], GlyphChart]]:
    return {
        "s6-latin-v1": write_hy14_latin_chart,
        "s6-counters-806": write_hy14_counter_chart,
        "s6-fr-digits": write_hy14_fr_digit_chart,
    }


def hy14_protocol_gate() -> dict[str, object]:
    return {
        "protocol": HY14_PROTOCOL,
        "registered_at": HY14_REGISTERED_AT,
        "chart_family": HY14_CHART_FAMILY,
        "seeds": list(HY14_SEEDS),
        "seeds_per_cell": 1,
        "best_of_n": False,
        "product_pass_fail": False,
        "s6_closed": False,
        "inference_in_this_lot": False,
        "seedvr2_model": HY14_SEEDVR2_MODEL,
        "anchor": HY14_ANCHOR,
        "hy10_cnn_admitted": [],
        "scales": list(HY14_SCALES),
        "charts": [chart.model_dump() for chart in HY14_CHARTS],
        "latin_v1_unchanged": True,
    }


def decide_hy14(*, lanczos_table: bool, seedvr2_measured: bool) -> Hy14Decision:
    missing: list[str] = []
    reasons: list[str] = []
    if not lanczos_table:
        missing.append("lanczos-hy14-charts")
        reasons.append("Lanczos ×2 on HY-14 charts was not recorded.")
    if not seedvr2_measured:
        missing.append("seedvr2-declared-seeds")
        reasons.append(
            "SeedVR2 3B q8 was not run on the 11 declared HY-14 seeds; n=5 exploratory "
            "is not this protocol."
        )
    reasons.append("HY-10 admitted no conservative CNN; none is added here.")
    reasons.append("S6 stays open: no product pass/fail, no best-of-n.")
    outcome: Literal["preuves-insuffisantes", "tableau-reproductible"] = (
        "tableau-reproductible" if lanczos_table else "preuves-insuffisantes"
    )
    return Hy14Decision(
        outcome=outcome,
        seedvr2_measured=seedvr2_measured,
        lanczos_table=lanczos_table,
        missing_cells=missing,
        reasons=reasons,
    )
