from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
    model_validator,
)

from raster_upscale.contracts.migrations import DocumentKind, migrate_evidence_document
from raster_upscale.measurement import HardwareReceiptRecord, MeasurementQualificationRecord
from raster_upscale.models.provenance import (
    ReproducibilityRecord,
    unqualified_reproducibility,
)
from raster_upscale.runs.measurement_validation import (
    revalidate_evidence_serialization,
    validate_measurement_qualification_contract,
)
from raster_upscale.runs.runtime import RuntimeResolutionRecord, unresolved_runtime
from raster_upscale.runs.runtime_cache import (
    RuntimeCacheIdentity,
    unresolved_runtime_cache,
)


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

    @field_validator("run_directory", mode="before")
    @classmethod
    def normalize_legacy_run_directory(cls, value: Any) -> Any:
        return value.replace("\\", "/") if isinstance(value, str) else value


class BenchmarkSessionRecord(StrictModel):
    schema_version: Literal[6] = 6
    document_type: Literal["benchmark-session"] = "benchmark-session"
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
    reproducibility_status: Literal["qualified", "unqualified"] = "unqualified"
    provenance: ReproducibilityRecord = Field(
        default_factory=lambda: unqualified_reproducibility(
            "model assets have not been resolved"
        )
    )
    runtime: RuntimeResolutionRecord = Field(
        default_factory=lambda: unresolved_runtime(
            device="unknown",
            dtype="unknown",
            reason="runtime has not been resolved",
        )
    )
    runtime_cache: RuntimeCacheIdentity = Field(
        default_factory=lambda: unresolved_runtime_cache(
            "runtime cache has not been resolved"
        )
    )
    hardware_receipt: HardwareReceiptRecord | None = None
    measurement_qualification: MeasurementQualificationRecord = Field(
        default_factory=MeasurementQualificationRecord
    )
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

    @model_validator(mode="before")
    @classmethod
    def migrate_legacy_schema(cls, value: Any) -> Any:
        return migrate_evidence_document(value, kind=DocumentKind.BENCHMARK_SESSION)

    @field_validator("artifacts", mode="before")
    @classmethod
    def normalize_legacy_artifact_separators(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        return {
            key: relative.replace("\\", "/") if isinstance(relative, str) else relative
            for key, relative in value.items()
        }

    @model_validator(mode="after")
    def validate_reproducibility_status(self) -> BenchmarkSessionRecord:
        if self.reproducibility_status == "qualified" and self.provenance.reasons:
            raise ValueError("qualified reproducibility cannot contain failure reasons")
        if self.reproducibility_status == "unqualified" and not self.provenance.reasons:
            raise ValueError("unqualified reproducibility requires at least one reason")
        validate_measurement_qualification_contract(
            qualification=self.measurement_qualification,
            hardware_receipt=self.hardware_receipt,
            runtime=self.runtime,
            runtime_cache=self.runtime_cache,
        )
        return self

    @model_serializer(mode="wrap")
    def revalidate_before_serialization(
        self,
        handler: SerializerFunctionWrapHandler,
    ) -> Any:
        return revalidate_evidence_serialization(self, handler)
