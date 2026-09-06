from __future__ import annotations

from copy import deepcopy
from enum import StrEnum
from pathlib import Path
from typing import Any


class SchemaMigrationError(ValueError):
    """Raised when a versioned document cannot be upgraded without guessing."""


class DocumentKind(StrEnum):
    RUN = "run"
    BENCHMARK_SESSION = "benchmark-session"
    EVIDENCE_BUNDLE = "evidence-bundle"


CURRENT_EVIDENCE_SCHEMA_VERSIONS = {
    DocumentKind.RUN: 7,
    DocumentKind.BENCHMARK_SESSION: 6,
    DocumentKind.EVIDENCE_BUNDLE: 3,
}


def migrate_evidence_document(value: Any, *, kind: DocumentKind) -> Any:
    """Return a copy upgraded to the current version for its document kind.

    Pydantic also calls validators for already-instantiated models. Those are returned as-is;
    mappings are copied so reading old evidence never mutates the caller or source archive.
    """

    if not isinstance(value, dict):
        return value
    payload = deepcopy(value)
    current_version = CURRENT_EVIDENCE_SCHEMA_VERSIONS[kind]
    version = payload.get("schema_version", current_version)
    if isinstance(version, bool) or not isinstance(version, int):
        raise SchemaMigrationError(
            f"{kind.value} schema_version must be an integer, got {version!r}"
        )
    if version > current_version:
        raise SchemaMigrationError(
            f"{kind.value} schema_version {version} is newer than supported version "
            f"{current_version}"
        )
    if version < 1:
        raise SchemaMigrationError(f"unsupported {kind.value} schema_version {version}")

    while version < current_version:
        if version == 1:
            payload = _migrate_v1_to_v2(payload, kind=kind)
            version = 2
            continue
        if version == 2 and kind in {DocumentKind.RUN, DocumentKind.BENCHMARK_SESSION}:
            payload = _migrate_v2_to_v3(payload, kind=kind)
            version = 3
            continue
        if version == 2 and kind is DocumentKind.EVIDENCE_BUNDLE:
            payload = _migrate_bundle_v2_to_v3(payload)
            version = 3
            continue
        if version == 3 and kind in {DocumentKind.RUN, DocumentKind.BENCHMARK_SESSION}:
            payload = _migrate_v3_to_v4(payload, kind=kind)
            version = 4
            continue
        if version == 4 and kind in {DocumentKind.RUN, DocumentKind.BENCHMARK_SESSION}:
            payload = _migrate_v4_to_v5(payload)
            version = 5
            continue
        if version == 5 and kind in {DocumentKind.RUN, DocumentKind.BENCHMARK_SESSION}:
            payload = _migrate_v5_to_v6(payload, kind=kind)
            version = 6
            continue
        if version == 6 and kind is DocumentKind.RUN:
            payload = _migrate_v6_to_v7(payload)
            version = 7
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


def _migrate_v2_to_v3(payload: dict[str, Any], *, kind: DocumentKind) -> dict[str, Any]:
    migrated = dict(payload)
    migrated["schema_version"] = 3
    migrated.setdefault("reproducibility_status", "unqualified")
    migrated.setdefault(
        "provenance",
        {
            "reasons": ["evidence predates resolved multi-asset provenance"],
            "assets": [],
            "environment": None,
            "worker_environment": None,
        },
    )
    return migrated


def _migrate_v3_to_v4(payload: dict[str, Any], *, kind: DocumentKind) -> dict[str, Any]:
    migrated = dict(payload)
    migrated["schema_version"] = 4
    if kind is DocumentKind.RUN:
        request = dict(migrated.get("request") or {})
        device = str(request.get("device") or "unknown")
        dtype = str(request.get("requested_dtype") or request.get("dtype") or "unknown")
    else:
        device = str(migrated.get("device") or "unknown")
        dtype = str(migrated.get("requested_dtype") or migrated.get("dtype") or "unknown")
    migrated.setdefault(
        "runtime",
        {
            "status": "unverified",
            "requested": {"provider": "auto", "device": device, "dtype": dtype},
            "resolved": None,
            "reasons": ["evidence predates resolved model/runtime contracts"],
            "fallbacks": [],
        },
    )
    return migrated


def _migrate_v4_to_v5(payload: dict[str, Any]) -> dict[str, Any]:
    migrated = dict(payload)
    migrated["schema_version"] = 5
    migrated.setdefault(
        "runtime_cache",
        {
            "key_version": 1,
            "status": "unverified",
            "key_sha256": None,
            "scope": "unknown",
            "mode": "unknown",
            "isolation": "unverified",
            "key_fields": [],
            "material": {},
            "reasons": ["evidence predates runtime cache identity"],
        },
    )
    return migrated


def _migrate_v5_to_v6(
    payload: dict[str, Any], *, kind: DocumentKind
) -> dict[str, Any]:
    migrated = dict(payload)
    migrated["schema_version"] = 6
    migrated["hardware_receipt"] = None
    migrated["measurement_qualification"] = {
        "profile_id": "s10-warm-v1",
        "status": "unqualified",
        "reasons": ["evidence predates measurement qualification"],
    }
    if kind is DocumentKind.RUN:
        raw_memory = migrated.get("memory")
        memory = dict(raw_memory) if isinstance(raw_memory, dict) else {}
        memory["accelerator_metrics"] = {}
        migrated["memory"] = memory
    return migrated


def _migrate_v6_to_v7(payload: dict[str, Any]) -> dict[str, Any]:
    from raster_upscale.contracts.precision import legacy_eight_bit_pixel_precision

    migrated = dict(payload)
    migrated["schema_version"] = 7
    request = migrated.get("request")
    model_id = ""
    if isinstance(request, dict):
        model_id = str(request.get("model_id") or "")
    migrated.setdefault("pixel_precision", legacy_eight_bit_pixel_precision(model_id))
    return migrated


def _migrate_bundle_v2_to_v3(payload: dict[str, Any]) -> dict[str, Any]:
    migrated = dict(payload)
    migrated["schema_version"] = 3
    profile = "structured" if migrated.get("structured_paths_redacted") else "none"
    migrated.setdefault("privacy_profile_version", 1)
    migrated.setdefault("privacy_profile", profile)
    files: list[dict[str, Any]] = []
    for raw_record in migrated.get("files") or []:
        record = dict(raw_record)
        path = str(record.get("path") or "")
        suffix = Path(path).suffix.lower().lstrip(".") or "unknown"
        record.setdefault(
            "privacy",
            {
                "status": "legacy-unverified",
                "format": suffix,
                "redactions": None,
                "scan_status": "unverified",
            },
        )
        files.append(record)
    migrated["files"] = files
    migrated.setdefault(
        "privacy_summary",
        {
            "redacted_files": 0,
            "scanned_files": 0,
            "unscanned_files": len(files),
            "total_redactions": 0,
        },
    )
    return migrated
