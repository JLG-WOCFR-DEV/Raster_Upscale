from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field, model_validator

from raster_upscale.measurement.schema import (
    PerformanceProtocolRecord,
    StrictModel,
    canonical_sha256,
)


class RepeatedMeasurementCaseIndex(StrictModel):
    case_id: str = Field(min_length=1)
    status: Literal["pending", "complete", "failed"]
    measurement_path: str
    output_path: str | None = None
    error: str | None = None

    @model_validator(mode="after")
    def validate_index(self) -> RepeatedMeasurementCaseIndex:
        if "\\" in self.measurement_path or (
            self.output_path is not None and "\\" in self.output_path
        ):
            raise ValueError("measurement artifact paths must use POSIX separators")
        if self.status == "complete":
            if self.output_path is None:
                raise ValueError("complete measurement case requires an output path")
            if self.error is not None:
                raise ValueError("complete measurement case cannot contain an error")
        elif self.status == "failed" and not self.error:
            raise ValueError("failed measurement case requires an error")
        return self


class PublishedTimingRow(StrictModel):
    """Warm p50/p95 published only with the exact measurement identity."""

    case_id: str = Field(min_length=1)
    model_id: str = Field(min_length=1)
    driver_version: str | None = None
    resolved_dtype: str = Field(min_length=1)
    tile_size: int | None = Field(default=None, ge=0)
    tile_overlap: int | None = Field(default=None, ge=0)
    input_width: int = Field(ge=1)
    input_height: int = Field(ge=1)
    output_width: int = Field(ge=1)
    output_height: int = Field(ge=1)
    warmup_count: int = Field(ge=0)
    measured_count: int = Field(ge=3)
    warm_p50_seconds: float = Field(ge=0, allow_inf_nan=False)
    warm_p95_seconds: float = Field(ge=0, allow_inf_nan=False)
    output_megapixels_per_second_at_p50_latency: float = Field(
        ge=0,
        allow_inf_nan=False,
    )
    qualification_status: Literal["qualified", "unqualified"]
    qualification_reasons: list[str] = Field(default_factory=list)
    measurement_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class RepeatedMeasurementSessionRecord(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["repeated-measurement-session"] = (
        "repeated-measurement-session"
    )
    session_id: str = Field(min_length=1)
    created_at: datetime
    completed_at: datetime | None = None
    status: Literal["running", "succeeded", "partial", "failed"]
    identity_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_id: str = Field(min_length=1)
    device: str = Field(min_length=1)
    requested_dtype: str = Field(min_length=1)
    resolved_dtype: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    tile_size: int | None = Field(default=None, ge=0)
    tile_overlap: int | None = Field(default=None, ge=0)
    corpus_id: str = Field(min_length=1)
    corpus_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    case_ids: list[str] = Field(min_length=1)
    protocol: PerformanceProtocolRecord
    hardware_receipt_sha256: str | None = Field(
        default=None,
        pattern=r"^[0-9a-f]{64}$",
    )
    hardware_identity_sha256: str | None = Field(
        default=None,
        pattern=r"^[0-9a-f]{64}$",
    )
    source_identity_sha256: str | None = Field(
        default=None,
        pattern=r"^[0-9a-f]{64}$",
    )
    driver_version: str | None = None
    gpu_name: str | None = None
    cases: list[RepeatedMeasurementCaseIndex] = Field(default_factory=list)
    published_timings: list[PublishedTimingRow] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_session(self) -> RepeatedMeasurementSessionRecord:
        if self.created_at.utcoffset() is None:
            raise ValueError("repeated measurement created_at must be timezone-aware")
        if self.completed_at is not None and self.completed_at.utcoffset() is None:
            raise ValueError("repeated measurement completed_at must be timezone-aware")
        expected = repeated_measurement_identity_sha256(
            model_id=self.model_id,
            device=self.device,
            requested_dtype=self.requested_dtype,
            parameters=self.parameters,
            corpus_sha256=self.corpus_sha256,
            case_ids=self.case_ids,
            protocol=self.protocol,
        )
        if self.identity_sha256 != expected:
            raise ValueError("identity_sha256 does not match the measurement request")
        indexed = [item.case_id for item in self.cases]
        if indexed != self.case_ids:
            raise ValueError("case index order must match the requested case ids")
        published_ids = [row.case_id for row in self.published_timings]
        complete_ids = [
            item.case_id for item in self.cases if item.status == "complete"
        ]
        if published_ids != complete_ids:
            raise ValueError("published timings must match complete cases in order")
        if self.status == "succeeded":
            if any(item.status != "complete" for item in self.cases):
                raise ValueError("succeeded measurement session has incomplete cases")
            if self.completed_at is None:
                raise ValueError("succeeded measurement session requires completed_at")
        elif self.status == "running" and self.completed_at is not None:
            raise ValueError("running measurement session cannot be completed")
        return self


def repeated_measurement_identity_sha256(
    *,
    model_id: str,
    device: str,
    requested_dtype: str,
    parameters: dict[str, Any],
    corpus_sha256: str,
    case_ids: list[str],
    protocol: PerformanceProtocolRecord,
) -> str:
    return canonical_sha256(
        {
            "model_id": model_id,
            "device": device,
            "requested_dtype": requested_dtype,
            "parameters": parameters,
            "corpus_sha256": corpus_sha256,
            "case_ids": list(case_ids),
            "protocol": protocol.model_dump(mode="json"),
        }
    )
