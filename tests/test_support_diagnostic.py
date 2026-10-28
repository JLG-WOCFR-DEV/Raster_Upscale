from __future__ import annotations

import pytest
from pydantic import ValidationError

from raster_upscale.support.schema import (
    BUILD_IDENTITY_NOT_RECORDED,
    SUPPORT_DIAGNOSTIC_EXCLUDED_FIELDS,
    SupportDiagnosticRecord,
)

_REVISION = "0123456789abcdef0123456789abcdef01234567"


def _payload() -> dict:
    return {
        "schema_version": 2,
        "document_type": "support-diagnostic",
        "created_at_unix_ms": 1_788_044_400_000,
        "diagnostic_id": "a" * 64,
        "application": {
            "product": "raster-upscale",
            "app_version": "0.2.0",
            "build_revision": _REVISION,
            "build_tree_state": "clean",
            "build_date_utc": "2026-10-28T14:03:09Z",
            "runtime_version": "0.5.0",
            "runtime_source_class": "project-environment",
        },
        "platform": {
            "os": "macos",
            "os_version": "15.6.1",
            "architecture": "aarch64",
            "total_memory_bytes": 34_359_738_368,
        },
        "runtime": {
            "core_available": True,
            "status": "degraded",
            "core_reason_code": None,
            "engines": [
                {
                    "engine_id": "lanczos",
                    "available": True,
                    "experimental": False,
                    "runtime_id": "pillow-lanczos",
                    "provider": "pillow-cpu",
                    "device": "cpu",
                    "dtype": "uint8",
                    "reason_code": None,
                },
                {
                    "engine_id": "mflux-seedvr2-3b",
                    "available": False,
                    "experimental": True,
                    "runtime_id": "mflux-seedvr2",
                    "provider": "mlx-metal",
                    "device": "mlx",
                    "dtype": "fp16-q8",
                    "reason_code": "optional-runtime-missing",
                },
            ],
        },
        "privacy": {
            "profile": "support-safe-v1",
            "status": "verified",
            "local_only": True,
            "inspection": "allowlist-and-string-scan",
            "excluded_fields": list(SUPPORT_DIAGNOSTIC_EXCLUDED_FIELDS),
            "omission_count": len(SUPPORT_DIAGNOSTIC_EXCLUDED_FIELDS),
            "redaction_count": 0,
        },
    }


def test_support_diagnostic_accepts_only_the_share_safe_contract() -> None:
    record = SupportDiagnosticRecord.model_validate(_payload())

    assert record.runtime.status == "degraded"
    assert record.privacy.status == "verified"
    assert record.privacy.local_only is True
    assert "local-paths" in record.privacy.excluded_fields


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("application", "runtime_version"), "/Users/alice/.venv/python"),
        (("platform", "os_version"), "token=secret"),
        (("runtime", "status"), "ready"),
        (("privacy", "excluded_fields"), ["images"]),
    ],
)
def test_support_diagnostic_rejects_unsafe_or_inconsistent_values(
    path: tuple[str, str], value: object
) -> None:
    payload = _payload()
    payload[path[0]][path[1]] = value

    with pytest.raises(ValidationError):
        SupportDiagnosticRecord.model_validate(payload)


def _v1_payload() -> dict:
    payload = _payload()
    payload["schema_version"] = 1
    payload["application"] = {
        "product": "raster-upscale",
        "app_version": "0.1.0",
        "runtime_version": "0.5.0",
        "runtime_source_class": "project-environment",
    }
    return payload


def test_support_diagnostic_labels_the_build_like_the_app() -> None:
    record = SupportDiagnosticRecord.model_validate(_payload())

    # Same literal as build_identity.rs::labels_distinguish_revision_tree_state_and_build_minute.
    assert record.build_identity_label() == "0.2.0 · 0123456789ab · 2026-10-28 14:03 UTC"

    dirty = _payload()
    dirty["application"]["build_tree_state"] = "dirty"
    assert (
        SupportDiagnosticRecord.model_validate(dirty)
        .build_identity_label()
        .endswith(" · arbre modifié")
    )

    unknown = _payload()
    unknown["application"]["build_revision"] = None
    unknown["application"]["build_tree_state"] = "unknown"
    assert (
        SupportDiagnosticRecord.model_validate(unknown).build_identity_label()
        == "0.2.0 · révision inconnue · 2026-10-28 14:03 UTC"
    )


def test_support_diagnostic_v1_stays_readable_without_a_build_identity() -> None:
    record = SupportDiagnosticRecord.model_validate(_v1_payload())

    assert record.schema_version == 1
    assert record.application.build_revision is None
    assert record.build_identity_label() == BUILD_IDENTITY_NOT_RECORDED == "non enregistré"


def test_support_diagnostic_accepts_the_bundled_sidecar_source() -> None:
    payload = _payload()
    payload["application"]["runtime_source_class"] = "bundled-sidecar"

    assert (
        SupportDiagnosticRecord.model_validate(payload).application.runtime_source_class
        == "bundled-sidecar"
    )


@pytest.mark.parametrize(
    "mutate",
    [
        lambda payload: payload["application"].pop("build_date_utc"),
        lambda payload: payload["application"].pop("build_revision"),
        lambda payload: payload["application"].update(build_revision=None),
        lambda payload: payload["application"].update(build_tree_state="unknown"),
        lambda payload: payload["application"].update(build_revision=_REVISION[:12]),
        lambda payload: payload["application"].update(build_date_utc="2026-10-28 14:03"),
        lambda payload: payload.update(schema_version=3),
    ],
)
def test_support_diagnostic_v2_requires_a_coherent_build_identity(mutate) -> None:
    payload = _payload()
    mutate(payload)

    with pytest.raises(ValidationError):
        SupportDiagnosticRecord.model_validate(payload)


def test_support_diagnostic_v1_cannot_claim_a_build_identity() -> None:
    payload = _v1_payload()
    payload["application"]["build_tree_state"] = "clean"

    with pytest.raises(ValidationError):
        SupportDiagnosticRecord.model_validate(payload)
