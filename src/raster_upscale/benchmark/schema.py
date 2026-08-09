from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CaseBenchmarkStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class CaseBenchmarkRecord(StrictModel):
    case_id: str
    family: str
    status: CaseBenchmarkStatus
    run_id: str | None = None
    run_directory: str | None = None
    quality_metrics: dict[str, Any] = Field(default_factory=dict)
    total_seconds: float | None = None
    error: str | None = None


class BenchmarkSessionRecord(StrictModel):
    schema_version: Literal[1] = 1
    session_id: str
    created_at: datetime
    completed_at: datetime | None = None
    model_id: str
    corpus_manifest: str
    corpus_sha256: str
    device: str
    dtype: str
    requested_dtype: str | None = None
    actual_dtype: str | None = None
    precision_status: Literal["verified", "unverified"] = "unverified"
    seed: int | None
    parameters: dict[str, Any] = Field(default_factory=dict)
    model_path: str | None = None
    model_path_sha256: str | None = None
    model_security: dict[str, Any] | None = None
    model_session: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    selected_families: list[str] = Field(default_factory=list)
    selected_cases: list[str] = Field(default_factory=list)
    results: list[CaseBenchmarkRecord] = Field(default_factory=list)
    artifacts: dict[str, str] = Field(default_factory=dict)
