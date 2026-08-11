from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BackendIntegrationStatus(StrEnum):
    INTEGRATED = "integrated"
    CANDIDATE = "candidate"
    REJECTED = "rejected"


class BackendQualificationStatus(StrEnum):
    REFERENCE = "reference"
    PROBE_ONLY = "probe-only"
    QUALIFIED = "qualified"
    REJECTED = "rejected"


class ProviderProbeStatus(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    UNVERIFIED = "unverified"


class BackendPackageSpec(StrictModel):
    distribution: str
    import_name: str
    version_constraint: str | None = None


class BackendProviderSpec(StrictModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    device: str
    platforms: list[str] = Field(min_length=1)
    dtypes: list[str] = Field(min_length=1)
    upstream_provider: str | None = None


class BackendSecuritySpec(StrictModel):
    safe_model_formats: list[str] = Field(default_factory=list)
    risky_model_formats: list[str] = Field(default_factory=list)
    arbitrary_model_loading: bool
    isolation_required_for_risky_formats: bool
    notes: list[str] = Field(default_factory=list)


class BackendSpec(StrictModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    display_name: str
    framework: str
    integration_status: BackendIntegrationStatus
    qualification_status: BackendQualificationStatus
    probe_kind: Literal["pillow", "torch-spandrel", "mlx", "onnxruntime", "ncnn"]
    repository: str
    code_licenses: list[str] = Field(min_length=1)
    packages: list[BackendPackageSpec] = Field(min_length=1)
    providers: list[BackendProviderSpec] = Field(min_length=1)
    conversion_formats: list[str] = Field(default_factory=list)
    security: BackendSecuritySpec
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_status(self) -> BackendSpec:
        provider_ids = [provider.id for provider in self.providers]
        if len(provider_ids) != len(set(provider_ids)):
            raise ValueError("backend provider ids must be unique")
        if (
            self.qualification_status is BackendQualificationStatus.QUALIFIED
            and self.integration_status is not BackendIntegrationStatus.INTEGRATED
        ):
            raise ValueError("only an integrated backend may be qualified")
        return self


class BackendBakeoffPlan(StrictModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    reference_backend: str
    candidate_backends: list[str] = Field(min_length=2)
    fixture_model_id: str
    required_targets: list[str] = Field(min_length=1)
    warmup_runs: int = Field(ge=1)
    measured_runs: int = Field(ge=3)
    required_measurements: list[str] = Field(min_length=1)
    invariants: list[str] = Field(min_length=1)
    acceptance_thresholds_status: Literal["calibration-required", "frozen"]
    status: Literal["pending-hardware", "running", "complete", "rejected"]


class BackendCatalog(StrictModel):
    schema_version: Literal[1] = 1
    backends: list[BackendSpec] = Field(min_length=1)
    bakeoff: BackendBakeoffPlan

    @model_validator(mode="after")
    def validate_catalog(self) -> BackendCatalog:
        backend_ids = [backend.id for backend in self.backends]
        if len(backend_ids) != len(set(backend_ids)):
            raise ValueError("backend ids must be unique")
        known = set(backend_ids)
        referenced = {self.bakeoff.reference_backend, *self.bakeoff.candidate_backends}
        missing = sorted(referenced - known)
        if missing:
            raise ValueError(f"bakeoff references unknown backends: {', '.join(missing)}")
        if (
            self.bakeoff.status == "complete"
            and self.bakeoff.acceptance_thresholds_status != "frozen"
        ):
            raise ValueError("a completed bakeoff requires frozen acceptance thresholds")
        return self


class ProviderProbeRecord(StrictModel):
    declared_provider: str
    requested_device: str
    status: ProviderProbeStatus
    actual_provider: str | None = None
    reason: str | None = None

    @model_validator(mode="after")
    def validate_probe(self) -> ProviderProbeRecord:
        if self.status is ProviderProbeStatus.AVAILABLE and not self.actual_provider:
            raise ValueError("available provider probes require an actual provider")
        if self.status is not ProviderProbeStatus.AVAILABLE and not self.reason:
            raise ValueError("non-available provider probes require a reason")
        return self


class BackendProbeRecord(StrictModel):
    backend_id: str
    integration_status: BackendIntegrationStatus
    qualification_status: BackendQualificationStatus
    package_versions: dict[str, str | None]
    providers: list[ProviderProbeRecord]
    notes: list[str] = Field(default_factory=list)


class BackendProbeReport(StrictModel):
    schema_version: Literal[1] = 1
    os: str
    os_release: str
    machine: str
    python: str
    environment_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    backends: list[BackendProbeRecord]
    bakeoff_status: Literal["pending-hardware", "running", "complete", "rejected"]
    selection: str | None = None
    selection_reason: str

    @model_validator(mode="after")
    def validate_selection(self) -> BackendProbeReport:
        if self.selection is not None and self.bakeoff_status != "complete":
            raise ValueError("a backend cannot be selected before the bakeoff is complete")
        return self
