from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from raster_upscale.contracts.migrations import DocumentKind, migrate_evidence_document


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BundlePrivacyProfile(StrEnum):
    STRICT = "strict"
    STRUCTURED = "structured"
    NONE = "none"


class BundleFilePrivacyRecord(StrictModel):
    status: Literal[
        "redacted",
        "scanned-clean",
        "not-scanned",
        "not-applicable",
        "legacy-unverified",
    ]
    format: str
    redactions: int | None = Field(default=None, ge=0)
    scan_status: Literal["passed", "not-run", "unverified"]


class BundlePrivacySummary(StrictModel):
    redacted_files: int = Field(default=0, ge=0)
    scanned_files: int = Field(default=0, ge=0)
    unscanned_files: int = Field(default=0, ge=0)
    total_redactions: int = Field(default=0, ge=0)


class BundleFileRecord(StrictModel):
    path: str
    size_bytes: int
    sha256: str
    role: str
    privacy: BundleFilePrivacyRecord


class SessionAuditRecord(StrictModel):
    session_id: str | None = None
    successful_runs: int = 0
    failed_runs: int = 0
    checked_artifacts: int = 0
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class EvidenceBundleManifest(StrictModel):
    schema_version: Literal[3] = 3
    document_type: Literal["evidence-bundle"] = "evidence-bundle"
    bundle_id: str
    created_at: datetime
    source_type: Literal["benchmark-session"] = "benchmark-session"
    raster_upscale_version: str
    session_id: str
    structured_paths_redacted: bool
    privacy_profile_version: Literal[1] = 1
    privacy_profile: BundlePrivacyProfile
    privacy_summary: BundlePrivacySummary
    includes_model_weights: Literal[False] = False
    redaction_scope: str
    audit: SessionAuditRecord
    files: list[BundleFileRecord]

    @model_validator(mode="before")
    @classmethod
    def migrate_legacy_schema(cls, value: Any) -> Any:
        return migrate_evidence_document(value, kind=DocumentKind.EVIDENCE_BUNDLE)

    @model_validator(mode="after")
    def validate_privacy_contract(self) -> EvidenceBundleManifest:
        paths = [record.path for record in self.files]
        if len(paths) != len(set(paths)):
            raise ValueError("bundle file paths must be unique")
        expected_redacted = self.privacy_profile is not BundlePrivacyProfile.NONE
        if self.structured_paths_redacted != expected_redacted:
            raise ValueError(
                "structured_paths_redacted contradicts the declared privacy profile"
            )
        expected = BundlePrivacySummary(
            redacted_files=sum(record.privacy.status == "redacted" for record in self.files),
            scanned_files=sum(
                record.privacy.scan_status == "passed" for record in self.files
            ),
            unscanned_files=sum(
                record.privacy.status in {"not-scanned", "legacy-unverified"}
                for record in self.files
            ),
            total_redactions=sum(record.privacy.redactions or 0 for record in self.files),
        )
        if self.privacy_summary != expected:
            raise ValueError("privacy_summary does not match per-file privacy receipts")
        return self
