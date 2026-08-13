from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GlyphRegionObservation(StrictModel):
    glyph_id: str = Field(min_length=1)
    character: str = Field(min_length=1, max_length=1)
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(ge=1)
    height: int = Field(ge=1)
    stroke_deletion_fraction: float = Field(ge=0, le=1)
    near_field_addition_fraction: float = Field(ge=0, le=1)
    counter_fill_fraction: float | None = Field(default=None, ge=0, le=1)


class GlyphHallucinationEvaluation(StrictModel):
    schema_version: Literal[2] = 2
    document_type: Literal["glyph-hallucination-evaluation"] = "glyph-hallucination-evaluation"
    created_at: datetime
    protocol: Literal["glyph-addition-deletion-v1", "glyph-addition-deletion-v2"] = (
        "glyph-addition-deletion-v2"
    )
    calibration: Literal["uncalibrated"] = "uncalibrated"
    qualification_status: Literal["exploratory"] = "exploratory"
    scale: int = Field(ge=1)
    ink_threshold: int = Field(ge=0, le=255)
    margin_px: int = Field(ge=0)
    far_field_addition_fraction: float = Field(ge=0, le=1)
    stroke_deletion_fraction: float = Field(ge=0, le=1)
    near_field_addition_fraction: float = Field(ge=0, le=1)
    counter_fill_fraction: float | None = Field(default=None, ge=0, le=1)
    glyphs: list[GlyphRegionObservation] = Field(min_length=1)
    artifacts: dict[str, str] = Field(default_factory=dict)
    limitations: list[str] = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def migrate_and_reject_future(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        version = value.get("schema_version", 2)
        if isinstance(version, bool) or not isinstance(version, int):
            raise ValueError(
                f"glyph hallucination schema_version must be an integer, got {version!r}"
            )
        if version > 2:
            raise ValueError(
                f"glyph hallucination schema_version {version} is newer than supported version 2"
            )
        if version < 1:
            raise ValueError(f"unsupported glyph hallucination schema_version {version}")
        if version == 1:
            return _migrate_v1_to_v2(value)
        return value


class GlyphSeedObservation(StrictModel):
    seed: int
    far_field_addition_fraction: float = Field(ge=0, le=1)
    stroke_deletion_fraction: float = Field(ge=0, le=1)
    near_field_addition_fraction: float = Field(ge=0, le=1)
    counter_fill_fraction: float | None = Field(default=None, ge=0, le=1)
    report_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class GlyphHallucinationSeedStudy(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["glyph-hallucination-seed-study"] = "glyph-hallucination-seed-study"
    created_at: datetime
    protocol: Literal["glyph-seed-study-v1"] = "glyph-seed-study-v1"
    calibration: Literal["uncalibrated"] = "uncalibrated"
    qualification_status: Literal["exploratory"] = "exploratory"
    engine: str = Field(min_length=1)
    scale: int = Field(ge=1)
    seeds: list[int] = Field(min_length=1)
    far_field_positive_rate: float = Field(ge=0, le=1)
    far_field_max: float = Field(ge=0, le=1)
    counter_fill_max: float | None = Field(default=None, ge=0, le=1)
    observations: list[GlyphSeedObservation] = Field(min_length=1)
    artifacts: dict[str, str] = Field(default_factory=dict)
    limitations: list[str] = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def reject_future_versions(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        version = value.get("schema_version", 1)
        if isinstance(version, bool) or not isinstance(version, int):
            raise ValueError(
                f"glyph seed study schema_version must be an integer, got {version!r}"
            )
        if version > 1:
            raise ValueError(
                f"glyph seed study schema_version {version} is newer than supported version 1"
            )
        if version < 1:
            raise ValueError(f"unsupported glyph seed study schema_version {version}")
        return value


class LineRegionObservation(StrictModel):
    line_id: str = Field(min_length=1)
    kind: str = Field(min_length=1)
    stroke_break_fraction: float = Field(ge=0, le=1)
    corridor_addition_fraction: float = Field(ge=0, le=1)
    stroke_bead_fraction: float | None = Field(default=None, ge=0, le=1)


class LineHallucinationEvaluation(StrictModel):
    schema_version: Literal[2] = 2
    document_type: Literal["line-hallucination-evaluation"] = "line-hallucination-evaluation"
    created_at: datetime
    protocol: Literal["line-addition-break-v1", "line-addition-break-v2"] = (
        "line-addition-break-v2"
    )
    calibration: Literal["uncalibrated"] = "uncalibrated"
    qualification_status: Literal["exploratory"] = "exploratory"
    scale: int = Field(ge=1)
    ink_threshold: int = Field(ge=0, le=255)
    margin_px: int = Field(ge=0)
    far_field_addition_fraction: float = Field(ge=0, le=1)
    stroke_break_fraction: float = Field(ge=0, le=1)
    corridor_addition_fraction: float = Field(ge=0, le=1)
    stroke_bead_fraction: float | None = Field(default=None, ge=0, le=1)
    junction_halo_fraction: float | None = Field(default=None, ge=0, le=1)
    lines: list[LineRegionObservation] = Field(min_length=1)
    artifacts: dict[str, str] = Field(default_factory=dict)
    limitations: list[str] = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def migrate_and_reject_future(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        version = value.get("schema_version", 2)
        if isinstance(version, bool) or not isinstance(version, int):
            raise ValueError(
                f"line hallucination schema_version must be an integer, got {version!r}"
            )
        if version > 2:
            raise ValueError(
                f"line hallucination schema_version {version} is newer than supported version 2"
            )
        if version < 1:
            raise ValueError(f"unsupported line hallucination schema_version {version}")
        if version == 1:
            return _migrate_line_v1_to_v2(value)
        return value


def _migrate_v1_to_v2(value: dict[str, Any]) -> dict[str, Any]:
    migrated = deepcopy(value)
    migrated["schema_version"] = 2
    migrated.setdefault("protocol", "glyph-addition-deletion-v1")
    migrated.setdefault("counter_fill_fraction", None)
    for glyph in migrated.get("glyphs") or []:
        if isinstance(glyph, dict):
            glyph.setdefault("counter_fill_fraction", None)
    limitations = list(migrated.get("limitations") or [])
    note = (
        "Migrated from glyph-hallucination-evaluation v1; counter-fill was not recorded "
        "and remains absent."
    )
    if note not in limitations:
        limitations.append(note)
    migrated["limitations"] = limitations
    return migrated


def _migrate_line_v1_to_v2(value: dict[str, Any]) -> dict[str, Any]:
    migrated = deepcopy(value)
    migrated["schema_version"] = 2
    migrated.setdefault("protocol", "line-addition-break-v1")
    migrated.setdefault("stroke_bead_fraction", None)
    migrated.setdefault("junction_halo_fraction", None)
    for line in migrated.get("lines") or []:
        if isinstance(line, dict):
            line.setdefault("stroke_bead_fraction", None)
    limitations = list(migrated.get("limitations") or [])
    note = (
        "Migrated from line-hallucination-evaluation v1; bead and junction-halo were "
        "not recorded and remain absent."
    )
    if note not in limitations:
        limitations.append(note)
    migrated["limitations"] = limitations
    return migrated
