from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SUPPORT_DIAGNOSTIC_EXCLUDED_FIELDS = (
    "images",
    "local-paths",
    "host-name",
    "user-name",
    "environment-variables",
    "credentials",
    "model-assets",
    "runtime-details",
)

SupportDiagnosticExcludedFields = tuple[
    Literal["images"],
    Literal["local-paths"],
    Literal["host-name"],
    Literal["user-name"],
    Literal["environment-variables"],
    Literal["credentials"],
    Literal["model-assets"],
    Literal["runtime-details"],
]

_SAFE_IDENTIFIER = r"^[A-Za-z0-9][A-Za-z0-9._+()-]{0,79}$"
_SAFE_CODE = r"^[a-z0-9][a-z0-9._-]{0,79}$"
_GIT_REVISION = r"^[0-9a-f]{40}$"
_UTC_TIMESTAMP = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$"
_BUILD_FIELDS = frozenset({"build_revision", "build_tree_state", "build_date_utc"})
BUILD_IDENTITY_NOT_RECORDED = "non enregistré"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SupportDiagnosticApplicationRecord(StrictModel):
    product: Literal["raster-upscale"] = "raster-upscale"
    app_version: str = Field(pattern=_SAFE_IDENTIFIER)
    # Identité de build, présente à partir du schéma 2 (R16-09a).
    build_revision: str | None = Field(default=None, pattern=_GIT_REVISION)
    build_tree_state: Literal["clean", "dirty", "unknown"] | None = None
    build_date_utc: str | None = Field(default=None, pattern=_UTC_TIMESTAMP)
    runtime_version: str | None = Field(default=None, pattern=_SAFE_IDENTIFIER)
    runtime_source_class: Literal[
        "bundled-sidecar",
        "configured-environment",
        "project-environment",
        "local-path",
        "unresolved",
        "unknown",
    ]


class SupportDiagnosticPlatformRecord(StrictModel):
    os: Literal["macos", "linux", "windows", "unknown"]
    os_version: str | None = Field(default=None, pattern=_SAFE_IDENTIFIER)
    architecture: str = Field(pattern=_SAFE_IDENTIFIER)
    total_memory_bytes: int | None = Field(default=None, ge=1)


class SupportDiagnosticEngineRecord(StrictModel):
    engine_id: str = Field(pattern=_SAFE_CODE)
    available: bool
    experimental: bool
    runtime_id: str = Field(pattern=_SAFE_CODE)
    provider: str = Field(pattern=_SAFE_CODE)
    device: str = Field(pattern=_SAFE_CODE)
    dtype: str = Field(pattern=_SAFE_CODE)
    reason_code: str | None = Field(default=None, pattern=_SAFE_CODE)

    @model_validator(mode="after")
    def validate_reason(self) -> SupportDiagnosticEngineRecord:
        if self.available and self.reason_code is not None:
            raise ValueError("an available engine cannot contain a failure reason")
        if not self.available and self.reason_code is None:
            raise ValueError("an unavailable engine requires a failure reason")
        return self


class SupportDiagnosticRuntimeRecord(StrictModel):
    core_available: bool
    status: Literal["ready", "degraded", "unavailable"]
    core_reason_code: str | None = Field(default=None, pattern=_SAFE_CODE)
    engines: list[SupportDiagnosticEngineRecord] = Field(max_length=16)

    @model_validator(mode="after")
    def validate_status(self) -> SupportDiagnosticRuntimeRecord:
        if not self.core_available:
            if self.status != "unavailable" or self.core_reason_code is None or self.engines:
                raise ValueError("an unavailable core requires one reason and no engine report")
            return self
        if self.core_reason_code is not None:
            raise ValueError("an available core cannot contain a failure reason")
        expected = (
            "ready"
            if self.engines and all(engine.available for engine in self.engines)
            else "degraded"
        )
        if self.status != expected:
            raise ValueError(f"runtime status must be {expected}")
        return self


class SupportDiagnosticPrivacyRecord(StrictModel):
    profile: Literal["support-safe-v1"] = "support-safe-v1"
    status: Literal["verified"] = "verified"
    local_only: Literal[True] = True
    inspection: Literal["allowlist-and-string-scan"] = "allowlist-and-string-scan"
    excluded_fields: SupportDiagnosticExcludedFields
    omission_count: Literal[8] = 8
    redaction_count: Literal[0] = 0


class SupportDiagnosticRecord(StrictModel):
    schema_version: Literal[1, 2] = 2
    document_type: Literal["support-diagnostic"] = "support-diagnostic"
    created_at_unix_ms: int = Field(ge=0)
    diagnostic_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    application: SupportDiagnosticApplicationRecord
    platform: SupportDiagnosticPlatformRecord
    runtime: SupportDiagnosticRuntimeRecord
    privacy: SupportDiagnosticPrivacyRecord

    @model_validator(mode="after")
    def validate_build_identity(self) -> SupportDiagnosticRecord:
        application = self.application
        present = _BUILD_FIELDS & application.model_fields_set
        if self.schema_version == 1:
            if present:
                raise ValueError("a schema 1 diagnostic cannot contain a build identity")
            return self
        if present != _BUILD_FIELDS:
            raise ValueError("a schema 2 diagnostic requires the complete build identity")
        if application.build_tree_state is None or application.build_date_utc is None:
            raise ValueError("a schema 2 diagnostic requires a build tree state and date")
        if (application.build_revision is None) != (application.build_tree_state == "unknown"):
            raise ValueError("only an unknown build tree may omit its revision")
        return self

    def build_identity_label(self) -> str:
        """Même libellé que l'app ; un export v1 n'a pas d'identité de build."""
        application = self.application
        if self.schema_version == 1 or application.build_date_utc is None:
            return BUILD_IDENTITY_NOT_RECORDED
        revision = (
            application.build_revision[:12]
            if application.build_revision is not None
            else "révision inconnue"
        )
        date = application.build_date_utc
        label = f"{application.app_version} · {revision} · {date[:10]} {date[11:16]} UTC"
        if application.build_tree_state == "dirty":
            label += " · arbre modifié"
        return label
