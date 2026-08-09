from __future__ import annotations

from copy import deepcopy
from enum import StrEnum
from typing import Any


class SchemaMigrationError(ValueError):
    """Raised when a versioned document cannot be upgraded without guessing."""


class DocumentKind(StrEnum):
    RUN = "run"
    BENCHMARK_SESSION = "benchmark-session"
    EVIDENCE_BUNDLE = "evidence-bundle"


CURRENT_EVIDENCE_SCHEMA_VERSION = 2


def migrate_evidence_document(value: Any, *, kind: DocumentKind) -> Any:
    """Return a v2 copy of a canonical evidence document.

    Pydantic also calls validators for already-instantiated models. Those are returned as-is;
    mappings are copied so reading old evidence never mutates the caller or source archive.
    """

    if not isinstance(value, dict):
        return value
    payload = deepcopy(value)
    version = payload.get("schema_version", CURRENT_EVIDENCE_SCHEMA_VERSION)
    if isinstance(version, bool) or not isinstance(version, int):
        raise SchemaMigrationError(
            f"{kind.value} schema_version must be an integer, got {version!r}"
        )
    if version > CURRENT_EVIDENCE_SCHEMA_VERSION:
        raise SchemaMigrationError(
            f"{kind.value} schema_version {version} is newer than supported version "
            f"{CURRENT_EVIDENCE_SCHEMA_VERSION}"
        )
    if version < 1:
        raise SchemaMigrationError(f"unsupported {kind.value} schema_version {version}")

    while version < CURRENT_EVIDENCE_SCHEMA_VERSION:
        if version == 1:
            payload = _migrate_v1_to_v2(payload, kind=kind)
            version = 2
            continue
        raise SchemaMigrationError(
            f"no migration from {kind.value} schema_version {version}"
        )

    declared_kind = payload.get("document_type")
    if declared_kind is not None and declared_kind != kind.value:
        raise SchemaMigrationError(
            f"document_type {declared_kind!r} does not match {kind.value!r}"
        )
    payload.setdefault("document_type", kind.value)
    return payload


def _migrate_v1_to_v2(payload: dict[str, Any], *, kind: DocumentKind) -> dict[str, Any]:
    migrated = dict(payload)
    migrated["schema_version"] = 2
    migrated["document_type"] = kind.value
    if kind is DocumentKind.RUN:
        request = dict(migrated.get("request") or {})
        request.setdefault("requested_dtype", request.get("dtype"))
        request.setdefault("actual_dtype", None)
        request.setdefault("model_security", None)
        migrated["request"] = request
        migrated.setdefault(
            "precision_status",
            "verified" if request.get("actual_dtype") else "unverified",
        )
    elif kind is DocumentKind.BENCHMARK_SESSION:
        migrated.setdefault("requested_dtype", migrated.get("dtype"))
        migrated.setdefault("actual_dtype", None)
        migrated.setdefault("model_security", None)
        migrated.setdefault(
            "precision_status",
            "verified" if migrated.get("actual_dtype") else "unverified",
        )
    return migrated
