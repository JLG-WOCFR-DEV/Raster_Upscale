from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path

import pytest
from pydantic import ValidationError

from raster_upscale.batch.schema import BatchRecord
from raster_upscale.benchmark.schema import BenchmarkSessionRecord
from raster_upscale.bundles.schema import EvidenceBundleManifest
from raster_upscale.contracts.json_schema import exported_json_schemas
from raster_upscale.recipes.schema import UpscaleRecipe
from raster_upscale.runs.schema import RunRecord

_FIXTURES = Path(__file__).parent / "fixtures" / "schema-v1"
_V2_FIXTURES = Path(__file__).parent / "fixtures" / "schema-v2"
_V3_FIXTURES = Path(__file__).parent / "fixtures" / "schema-v3"
_V4_FIXTURES = Path(__file__).parent / "fixtures" / "schema-v4"
_V5_FIXTURES = Path(__file__).parent / "fixtures" / "schema-v5"


def _canonical_sha256(value: object) -> str:
    encoded = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _nested_strings(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [
            text
            for child in value.values()
            for text in _nested_strings(child)
        ]
    if isinstance(value, list):
        return [text for child in value for text in _nested_strings(child)]
    return []


def test_v1_golden_evidence_migrates_to_current_without_mutating_source() -> None:
    run_text = (_FIXTURES / "run.json").read_text(encoding="utf-8")
    session_text = (_FIXTURES / "session.json").read_text(encoding="utf-8")
    bundle_text = (_FIXTURES / "evidence-bundle.json").read_text(encoding="utf-8")

    run = RunRecord.model_validate_json(run_text)
    session = BenchmarkSessionRecord.model_validate_json(session_text)
    bundle = EvidenceBundleManifest.model_validate_json(bundle_text)

    assert (run.schema_version, run.document_type) == (7, "run")
    assert run.request.requested_dtype == "uint8"
    assert run.request.actual_dtype is None
    assert run.precision_status == "unverified"
    assert run.reproducibility_status == "unqualified"
    assert "predates" in run.provenance.reasons[0]
    assert (session.schema_version, session.document_type) == (6, "benchmark-session")
    assert session.requested_dtype == "uint8"
    assert session.model_security is None
    assert (bundle.schema_version, bundle.document_type) == (3, "evidence-bundle")
    assert bundle.privacy_profile == "structured"
    assert json.loads(run_text)["schema_version"] == 1


def test_v2_runs_and_sessions_migrate_to_v6_as_unqualified() -> None:
    run = RunRecord.model_validate_json(
        (_V2_FIXTURES / "run.json").read_text(encoding="utf-8")
    )
    session = BenchmarkSessionRecord.model_validate_json(
        (_V2_FIXTURES / "session.json").read_text(encoding="utf-8")
    )

    assert run.schema_version == 7
    assert session.schema_version == 6
    assert run.precision_status == session.precision_status == "verified"
    assert run.reproducibility_status == session.reproducibility_status == "unqualified"
    assert run.provenance.reasons == session.provenance.reasons
    assert run.runtime.status == session.runtime.status == "unverified"


def test_v3_runs_and_sessions_migrate_with_explicit_unverified_runtime() -> None:
    run = RunRecord.model_validate_json(
        (_V3_FIXTURES / "run.json").read_text(encoding="utf-8")
    )
    session = BenchmarkSessionRecord.model_validate_json(
        (_V3_FIXTURES / "session.json").read_text(encoding="utf-8")
    )

    assert run.schema_version == 7
    assert session.schema_version == 6
    assert run.runtime.requested.device == session.runtime.requested.device == "cpu"
    assert run.runtime.requested.dtype == session.runtime.requested.dtype == "uint8"
    assert run.runtime.resolved is session.runtime.resolved is None
    assert "predates" in run.runtime.reasons[0]


def test_v4_runs_and_sessions_migrate_with_unverified_runtime_cache() -> None:
    run = RunRecord.model_validate_json(
        (_V4_FIXTURES / "run.json").read_text(encoding="utf-8")
    )
    session = BenchmarkSessionRecord.model_validate_json(
        (_V4_FIXTURES / "session.json").read_text(encoding="utf-8")
    )

    assert run.schema_version == 7
    assert session.schema_version == 6
    assert run.runtime.status == session.runtime.status == "verified"
    assert run.runtime_cache.status == session.runtime_cache.status == "unverified"
    assert "predates" in run.runtime_cache.reasons[0]
    assert run.hardware_receipt is None
    assert run.memory.accelerator_metrics == {}
    assert session.hardware_receipt is None
    assert session.measurement_qualification.status == "unqualified"


def test_v5_runs_and_sessions_migrate_with_explicit_legacy_measurement_status() -> None:
    run_payload = json.loads((_V5_FIXTURES / "run.json").read_text(encoding="utf-8"))
    session_payload = json.loads(
        (_V5_FIXTURES / "session.json").read_text(encoding="utf-8")
    )
    expected_run_cache = deepcopy(run_payload["runtime_cache"])
    expected_session_cache = deepcopy(session_payload["runtime_cache"])
    expected_environment_sha256 = _canonical_sha256(
        run_payload["provenance"]["environment"]["details"]
    )

    run = RunRecord.model_validate(run_payload)
    session = BenchmarkSessionRecord.model_validate(session_payload)

    assert run.schema_version == 7
    assert session.schema_version == 6
    assert run.runtime.status == session.runtime.status == "verified"
    assert run.provenance.assets == session.provenance.assets
    assert run.runtime_cache.key_version == session.runtime_cache.key_version == 1
    assert run.runtime_cache.model_dump(mode="json") == expected_run_cache
    assert session.runtime_cache.model_dump(mode="json") == expected_session_cache
    assert run.provenance.environment is not None
    assert session.provenance.environment is not None
    assert run.provenance.environment.sha256 == expected_environment_sha256
    assert session.provenance.environment.sha256 == expected_environment_sha256
    assert (
        expected_run_cache["material"]["runtime"]["environment_sha256"]
        == expected_environment_sha256
    )
    assert run.hardware_receipt is None
    assert run.memory.rss_start_mb == 779.941
    assert run.memory.rss_peak_mb == 1177.977
    assert run.memory.rss_end_mb == 1133.258
    assert run.memory.gpu_peak_memory_mb == 30.824
    assert run.memory.accelerator_metrics == {}
    assert run.measurement_qualification.status == "unqualified"
    assert run.measurement_qualification.profile_id == "s10-warm-v1"
    assert run.measurement_qualification.reasons == [
        "evidence predates measurement qualification"
    ]
    assert session.hardware_receipt is None
    assert session.measurement_qualification.status == "unqualified"
    assert session.measurement_qualification.profile_id == "s10-warm-v1"
    assert session.results[0].run_id == run.run_id
    assert session.model_session["runtime_cache"] == expected_session_cache
    assert run_payload["schema_version"] == session_payload["schema_version"] == 5
    assert "hardware_receipt" not in run_payload
    assert "measurement_qualification" not in session_payload
    assert "accelerator_metrics" not in run_payload["memory"]


@pytest.mark.parametrize("filename", ["run.json", "session.json"])
def test_v5_goldens_only_contain_synthetic_windows_host_paths(filename: str) -> None:
    payload = json.loads((_V5_FIXTURES / filename).read_text(encoding="utf-8"))
    values = _nested_strings(payload)
    lowered = [value.casefold() for value in values]

    assert not any("wocfr" in value for value in lowered)
    assert not any(r"i:\03_code\07_clone\upscale" in value for value in lowered)
    assert not any(r"c:\users" in value for value in lowered)
    assert any(value.startswith(r"c:\fixture") for value in lowered)


def test_partially_resumed_v5_session_preserves_valid_runtime_cache_identity() -> None:
    session_payload = json.loads(
        (_V5_FIXTURES / "session.json").read_text(encoding="utf-8")
    )
    expected_cache = deepcopy(session_payload["runtime_cache"])
    session_payload["completed_at"] = None
    session_payload["error"] = "benchmark interrupted after the first completed case"
    session_payload["selected_cases"].append("technical-alpha")
    session_payload["results"].append(
        {
            "case_id": "technical-alpha",
            "family": "technical",
            "status": "failed",
            "run_id": None,
            "run_directory": None,
            "quality_metrics": {},
            "total_seconds": None,
            "error": "interrupted before inference",
        }
    )
    session_payload["model_session"]["resumed"] = True
    session_payload["model_session"]["resume_count"] = 1
    session_payload["model_session"]["history"] = [
        {
            "event": "resumed",
            "created_at": "2026-08-14T23:38:00Z",
            "completed_case_ids": ["technical-seams"],
        }
    ]

    session = BenchmarkSessionRecord.model_validate(session_payload)

    assert session.schema_version == 6
    assert session.completed_at is None
    assert session.error == "benchmark interrupted after the first completed case"
    assert [result.status for result in session.results] == ["succeeded", "failed"]
    assert session.model_session["resumed"] is True
    assert session.model_session["resume_count"] == 1
    assert session.runtime_cache.model_dump(mode="json") == expected_cache
    assert session.model_session["runtime_cache"] == expected_cache
    assert session.runtime_cache.key_version == 1
    assert session.runtime_cache.key_sha256 == (
        "8d0821ee3a19136b111567bdeed34247f7e01e86ac7d099808c7db78928a524b"
    )
    assert session.hardware_receipt is None
    assert session.measurement_qualification.status == "unqualified"


def test_v5_migration_overwrites_injected_v6_fields() -> None:
    run_payload = json.loads((_V5_FIXTURES / "run.json").read_text(encoding="utf-8"))
    session_payload = json.loads(
        (_V5_FIXTURES / "session.json").read_text(encoding="utf-8")
    )
    expected_memory = deepcopy(run_payload["memory"])
    expected_run_cache = deepcopy(run_payload["runtime_cache"])
    expected_session_cache = deepcopy(session_payload["runtime_cache"])
    run_payload["hardware_receipt"] = {"status": "verified"}
    run_payload["measurement_qualification"] = {
        "profile_id": "forged",
        "status": "qualified",
    }
    run_payload["memory"]["accelerator_metrics"] = {
        "forged": {
            "metric_id": "cuda.max-memory-allocated",
            "source": "forged legacy payload",
            "unit": "bytes",
            "scope": "process-device",
            "definition": "A syntactically valid but untrusted injected metric.",
            "excludes": [],
            "value_bytes": 1,
        }
    }
    session_payload["hardware_receipt"] = {"status": "verified"}
    session_payload["measurement_qualification"] = {
        "profile_id": "forged",
        "status": "qualified",
    }

    run = RunRecord.model_validate(run_payload)
    session = BenchmarkSessionRecord.model_validate(session_payload)

    assert run.hardware_receipt is None
    assert run.measurement_qualification.status == "unqualified"
    assert run.measurement_qualification.profile_id == "s10-warm-v1"
    assert run.measurement_qualification.reasons == [
        "evidence predates measurement qualification"
    ]
    assert run.memory.model_dump(mode="json", exclude={"accelerator_metrics"}) == (
        expected_memory
    )
    assert run.memory.accelerator_metrics == {}
    assert run.runtime_cache.model_dump(mode="json") == expected_run_cache
    assert session.hardware_receipt is None
    assert session.measurement_qualification.status == "unqualified"
    assert session.measurement_qualification.profile_id == "s10-warm-v1"
    assert session.measurement_qualification.reasons == [
        "evidence predates measurement qualification"
    ]
    assert session.runtime_cache.model_dump(mode="json") == expected_session_cache


def test_legacy_windows_record_paths_normalize_to_portable_separators() -> None:
    run_payload = json.loads((_V4_FIXTURES / "run.json").read_text(encoding="utf-8"))
    run_payload["artifacts"] = {"output": r"artifacts\output.png"}
    session_payload = json.loads(
        (_V4_FIXTURES / "session.json").read_text(encoding="utf-8")
    )
    session_payload["results"] = [
        {
            "case_id": "fixture-case",
            "family": "photo",
            "status": "succeeded",
            "run_directory": r"runs\fixture-run",
        }
    ]
    session_payload["artifacts"] = {"report": r"reports\index.html"}

    run = RunRecord.model_validate(run_payload)
    session = BenchmarkSessionRecord.model_validate(session_payload)

    assert run.artifacts["output"] == "artifacts/output.png"
    assert session.results[0].run_directory == "runs/fixture-run"
    assert session.artifacts["report"] == "reports/index.html"


def test_v2_bundle_migrates_with_unverified_per_file_privacy() -> None:
    bundle = EvidenceBundleManifest.model_validate_json(
        (_V2_FIXTURES / "evidence-bundle.json").read_text(encoding="utf-8")
    )

    assert bundle.schema_version == 3
    assert bundle.privacy_profile == "structured"
    assert bundle.files[0].privacy.status == "legacy-unverified"
    assert bundle.files[0].privacy.scan_status == "unverified"


@pytest.mark.parametrize(
    ("model", "fixture"),
    [
        (RunRecord, "run.json"),
        (BenchmarkSessionRecord, "session.json"),
        (EvidenceBundleManifest, "evidence-bundle.json"),
    ],
)
def test_future_evidence_versions_fail_closed(model, fixture: str) -> None:
    payload = json.loads((_FIXTURES / fixture).read_text(encoding="utf-8"))
    payload["schema_version"] = 999

    with pytest.raises(ValidationError, match="newer than supported"):
        model.model_validate(payload)


def test_checked_in_json_schemas_match_models() -> None:
    root = Path(__file__).parents[1] / "schemas"
    for filename, expected in exported_json_schemas().items():
        actual = json.loads((root / filename).read_text(encoding="utf-8"))
        assert actual == expected


def test_frozen_user_batch_v6_schema_stays_eight_bit() -> None:
    root = Path(__file__).parents[1] / "schemas"
    schema = json.loads((root / "user-batch-v6.schema.json").read_text(encoding="utf-8"))
    spec = schema["$defs"]["DeliverySpec"]["properties"]["bit_depth"]
    assert spec["const"] == 8
    assert "user-batch-v6.schema.json" not in exported_json_schemas()
    assert "user-batch-v7.schema.json" in exported_json_schemas()


def test_frozen_support_diagnostic_v1_schema_has_no_build_identity() -> None:
    root = Path(__file__).parents[1] / "schemas"
    schema = json.loads((root / "support-diagnostic-v1.schema.json").read_text(encoding="utf-8"))
    application = schema["$defs"]["SupportDiagnosticApplicationRecord"]["properties"]
    assert not {"build_revision", "build_tree_state", "build_date_utc"} & application.keys()
    assert "support-diagnostic-v1.schema.json" not in exported_json_schemas()
    assert "support-diagnostic-v2.schema.json" in exported_json_schemas()


def test_future_user_batch_version_fails_closed() -> None:
    with pytest.raises(ValidationError, match="newer than supported"):
        BatchRecord.model_validate({"schema_version": 999})


def test_future_recipe_version_fails_closed() -> None:
    with pytest.raises(ValidationError):
        UpscaleRecipe.model_validate({"schema_version": 999})
