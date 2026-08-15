from __future__ import annotations

import json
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


def test_v1_golden_evidence_migrates_to_current_without_mutating_source() -> None:
    run_text = (_FIXTURES / "run.json").read_text(encoding="utf-8")
    session_text = (_FIXTURES / "session.json").read_text(encoding="utf-8")
    bundle_text = (_FIXTURES / "evidence-bundle.json").read_text(encoding="utf-8")

    run = RunRecord.model_validate_json(run_text)
    session = BenchmarkSessionRecord.model_validate_json(session_text)
    bundle = EvidenceBundleManifest.model_validate_json(bundle_text)

    assert (run.schema_version, run.document_type) == (5, "run")
    assert run.request.requested_dtype == "uint8"
    assert run.request.actual_dtype is None
    assert run.precision_status == "unverified"
    assert run.reproducibility_status == "unqualified"
    assert "predates" in run.provenance.reasons[0]
    assert (session.schema_version, session.document_type) == (5, "benchmark-session")
    assert session.requested_dtype == "uint8"
    assert session.model_security is None
    assert (bundle.schema_version, bundle.document_type) == (3, "evidence-bundle")
    assert bundle.privacy_profile == "structured"
    assert json.loads(run_text)["schema_version"] == 1


def test_v2_runs_and_sessions_migrate_to_v5_as_unqualified() -> None:
    run = RunRecord.model_validate_json(
        (_V2_FIXTURES / "run.json").read_text(encoding="utf-8")
    )
    session = BenchmarkSessionRecord.model_validate_json(
        (_V2_FIXTURES / "session.json").read_text(encoding="utf-8")
    )

    assert run.schema_version == 5
    assert session.schema_version == 5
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

    assert run.schema_version == session.schema_version == 5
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

    assert run.schema_version == session.schema_version == 5
    assert run.runtime.status == session.runtime.status == "verified"
    assert run.runtime_cache.status == session.runtime_cache.status == "unverified"
    assert "predates" in run.runtime_cache.reasons[0]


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


def test_future_user_batch_version_fails_closed() -> None:
    with pytest.raises(ValidationError, match="newer than supported"):
        BatchRecord.model_validate({"schema_version": 999})


def test_future_recipe_version_fails_closed() -> None:
    with pytest.raises(ValidationError):
        UpscaleRecipe.model_validate({"schema_version": 999})
