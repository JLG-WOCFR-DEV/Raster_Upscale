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
from raster_upscale.contracts.precision import PixelPrecisionRecord
from raster_upscale.measurement import (
    AcceleratorMemoryMetricRecord,
    HardwareReceiptRecord,
    MeasurementQualificationRecord,
)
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


class RunStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class EnvironmentRecord(StrictModel):
    os: str
    os_release: str
    machine: str
    processor: str
    python: str
    executable: str
    packages: dict[str, str | None] = Field(default_factory=dict)


class GeometryRecord(StrictModel):
    source_width: int
    source_height: int
    target_width: int
    target_height: int
    effective_scale_x: float
    effective_scale_y: float


class TimingRecord(StrictModel):
    prepare_seconds: float = 0.0
    load_seconds: float = 0.0
    infer_seconds: float = 0.0
    unload_seconds: float = 0.0
    report_seconds: float = 0.0
    total_seconds: float = 0.0


class MemoryRecord(StrictModel):
    rss_start_mb: float | None = None
    rss_peak_mb: float | None = None
    rss_end_mb: float | None = None
    gpu_peak_memory_mb: float | None = None
    accelerator_metrics: dict[str, AcceleratorMemoryMetricRecord] = Field(default_factory=dict)


class RunRequestRecord(StrictModel):
    model_id: str
    source_path: str
    scale: float | None = None
    target_width: int | None = None
    target_height: int | None = None
    device: str
    dtype: str
    requested_dtype: str | None = None
    actual_dtype: str | None = None
    seed: int | None
    parameters: dict[str, Any] = Field(default_factory=dict)
    model_path: str | None = None
    model_path_sha256: str | None = None
    model_security: dict[str, Any] | None = None
    reference_path: str | None = None
    reference_path_sha256: str | None = None


class ErrorRecord(StrictModel):
    type: str
    message: str
    traceback_path: str | None = None


class RunRecord(StrictModel):
    schema_version: Literal[7] = 7
    document_type: Literal["run"] = "run"
    run_id: str
    created_at: datetime
    completed_at: datetime | None = None
    status: RunStatus
    precision_status: Literal["verified", "unverified"] = "unverified"
    pixel_precision: PixelPrecisionRecord | None = None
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
    request: RunRequestRecord
    model_manifest: dict[str, Any]
    environment: EnvironmentRecord
    context: dict[str, Any] = Field(default_factory=dict)
    geometry: GeometryRecord | None = None
    input: dict[str, Any] | None = None
    reference: dict[str, Any] | None = None
    output: dict[str, Any] | None = None
    timings: TimingRecord = Field(default_factory=TimingRecord)
    memory: MemoryRecord = Field(default_factory=MemoryRecord)
    adapter_metrics: dict[str, Any] = Field(default_factory=dict)
    quality_metrics: dict[str, Any] = Field(default_factory=dict)
    artifacts: dict[str, str] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    error: ErrorRecord | None = None

    @model_validator(mode="before")
    @classmethod
    def migrate_legacy_schema(cls, value: Any) -> Any:
        return migrate_evidence_document(value, kind=DocumentKind.RUN)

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
    def validate_reproducibility_status(self) -> RunRecord:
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
