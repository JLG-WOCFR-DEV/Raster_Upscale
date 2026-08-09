from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from raster_upscale.contracts.migrations import DocumentKind, migrate_evidence_document


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BundleFileRecord(StrictModel):
    path: str
    size_bytes: int
    sha256: str
    role: str


class SessionAuditRecord(StrictModel):
    session_id: str | None = None
    successful_runs: int = 0
    failed_runs: int = 0
    checked_artifacts: int = 0
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class EvidenceBundleManifest(StrictModel):
    schema_version: Literal[2] = 2
    document_type: Literal["evidence-bundle"] = "evidence-bundle"
    bundle_id: str
    created_at: datetime
    source_type: Literal["benchmark-session"] = "benchmark-session"
    raster_upscale_version: str
    session_id: str
    structured_paths_redacted: bool
    includes_model_weights: Literal[False] = False
    redaction_scope: str
    audit: SessionAuditRecord
    files: list[BundleFileRecord]

    @model_validator(mode="before")
    @classmethod
    def migrate_legacy_schema(cls, value: Any) -> Any:
        return migrate_evidence_document(value, kind=DocumentKind.EVIDENCE_BUNDLE)
