from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from raster_upscale.metrics.registry import CalibrationStatus


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


DiagnosticValue = str | float | int | bool | None
EvidenceValue = str | float | int | bool | None


class DiagnosticCategory(StrEnum):
    GEOMETRY = "geometry"
    ALPHA = "alpha"
    ICC = "icc"
    CLIPPING = "clipping"
    REDGRADATION = "redgradation"
    SEAMS = "seams"


class DiagnosticAvailability(StrEnum):
    OBSERVED = "observed"
    NOT_APPLICABLE = "not-applicable"
    UNAVAILABLE = "unavailable"


class PostprocessSignal(StrictModel):
    signal_id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    category: DiagnosticCategory
    label: str = Field(min_length=1)
    value: DiagnosticValue = None
    unit: str = Field(min_length=1)
    protocol: str = Field(min_length=1)
    calibration: CalibrationStatus
    availability: DiagnosticAvailability
    evidence: dict[str, EvidenceValue] = Field(default_factory=dict)
    limitation: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_availability(self) -> PostprocessSignal:
        if self.availability is DiagnosticAvailability.OBSERVED and self.value is None:
            raise ValueError("observed postprocess signal requires a value")
        if self.availability is not DiagnosticAvailability.OBSERVED and self.value is not None:
            raise ValueError("unavailable or inapplicable signal cannot carry a value")
        return self


class PostprocessDiagnosticRecord(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["postprocess-diagnostics"] = "postprocess-diagnostics"
    run_id: str = Field(min_length=1)
    created_at: datetime
    scope: Literal["reference-free"] = "reference-free"
    input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    output_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    signals: list[PostprocessSignal] = Field(min_length=6)
    metric_values: dict[str, float] = Field(default_factory=dict)
    artifacts: dict[str, str] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def reject_implicit_verdicts(self) -> PostprocessDiagnosticRecord:
        forbidden = {"status", "verdict", "passed", "failed", "overall_score"}
        for signal in self.signals:
            if forbidden & set(signal.evidence):
                raise ValueError("postprocess evidence cannot contain implicit verdict fields")
        return self
