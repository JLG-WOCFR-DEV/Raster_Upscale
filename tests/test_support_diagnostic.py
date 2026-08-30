from __future__ import annotations

import pytest
from pydantic import ValidationError

from raster_upscale.support.schema import (
    SUPPORT_DIAGNOSTIC_EXCLUDED_FIELDS,
    SupportDiagnosticRecord,
)


def _payload() -> dict:
    return {
        "schema_version": 1,
        "document_type": "support-diagnostic",
        "created_at_unix_ms": 1_788_044_400_000,
        "diagnostic_id": "a" * 64,
        "application": {
            "product": "raster-upscale",
            "app_version": "0.1.0",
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
