from __future__ import annotations

import hashlib
import json
import os
import stat
import tempfile
import zipfile
from pathlib import Path

import pytest

from raster_upscale.benchmark.runner import BenchmarkRunner
from raster_upscale.bundles.archive import (
    BundleError,
    audit_benchmark_session,
    create_session_bundle,
    extract_session_bundle,
    extract_untrusted_zip,
    verify_session_bundle,
)
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.jobs.fingerprint import build_job_fingerprint
from raster_upscale.jobs.journal import load_job_journal
from raster_upscale.jobs.schema import JobState
from raster_upscale.measurement import (
    HardwareReceiptRecord,
    canonical_sha256,
    hardware_identity_material,
)
from raster_upscale.planning import build_benchmark_plan


def _make_session(tmp_path: Path) -> Path:
    _, corpus_path = generate_smoke_corpus(
        tmp_path / "corpus",
        cases_per_family=1,
        include_technical=False,
    )
    _, session_directory = BenchmarkRunner().run(
        corpus_manifest=corpus_path,
        model_id="lanczos",
        output_root=tmp_path / "benchmarks",
        device="cpu",
        dtype="uint8",
        seed=9,
        parameters={},
        limit=1,
    )
    return session_directory


def _attach_text_artifacts(
    session: Path,
    artifacts: dict[str, tuple[str, str]],
) -> Path:
    session_payload = json.loads((session / "session.json").read_text(encoding="utf-8"))
    run_directory = session / session_payload["results"][0]["run_directory"]
    run_path = run_directory / "run.json"
    run_payload = json.loads(run_path.read_text(encoding="utf-8"))
    for name, (relative, content) in artifacts.items():
        path = run_directory / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        run_payload["artifacts"][name] = relative
    run_path.write_text(json.dumps(run_payload), encoding="utf-8")
    return run_path


def _read_bundle_payloads(bundle_path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(bundle_path, "r") as source:
        return {name: source.read(name) for name in source.namelist()}


def _replace_declared_json_member(
    payloads: dict[str, bytes],
    member: str,
    payload: dict[str, object],
) -> None:
    encoded = json.dumps(payload).encode("utf-8")
    payloads[member] = encoded
    manifest = json.loads(payloads["bundle-manifest.json"])
    record = next(item for item in manifest["files"] if item["path"] == member)
    record["size_bytes"] = len(encoded)
    record["sha256"] = hashlib.sha256(encoded).hexdigest()
    payloads["bundle-manifest.json"] = json.dumps(manifest).encode("utf-8")


def _write_bundle_payloads(path: Path, payloads: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, payload in payloads.items():
            archive.writestr(name, payload)


def test_bundle_audit_create_verify_and_extract(tmp_path: Path) -> None:
    session = _make_session(tmp_path)
    audit = audit_benchmark_session(session)
    assert audit.errors == []
    assert audit.successful_runs == 1
    assert audit.checked_artifacts > 0

    manifest, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "evidence.zip",
        redact_structured_paths=True,
    )
    assert manifest.includes_model_weights is False
    assert manifest.structured_paths_redacted is True
    assert verify_session_bundle(bundle_path).bundle_id == manifest.bundle_id

    _, extracted = extract_session_bundle(
        bundle_path=bundle_path,
        output_directory=tmp_path / "extracted",
    )
    extracted_session = json.loads(
        (extracted / "session" / "session.json").read_text(encoding="utf-8")
    )
    assert extracted_session["corpus_manifest"].startswith("redacted://local/")
    assert (extracted / "bundle-manifest.json").is_file()


def test_bundle_rejects_successful_result_without_run_id_in_audit_and_verify(
    tmp_path: Path,
) -> None:
    session = _make_session(tmp_path)
    _, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "evidence.zip",
    )

    session_path = session / "session.json"
    local_payload = json.loads(session_path.read_text(encoding="utf-8"))
    local_payload["results"][0]["run_id"] = None
    session_path.write_text(json.dumps(local_payload), encoding="utf-8")
    audit = audit_benchmark_session(session)
    assert any("Successful case" in error and "no run id" in error for error in audit.errors)

    payloads = _read_bundle_payloads(bundle_path)
    bundled_session = json.loads(payloads["session/session.json"])
    bundled_session["results"][0]["run_id"] = None
    _replace_declared_json_member(payloads, "session/session.json", bundled_session)
    forged = tmp_path / "forged-missing-run-id.zip"
    _write_bundle_payloads(forged, payloads)

    with pytest.raises(BundleError, match="Successful case .* has no run id"):
        verify_session_bundle(forged)


def test_bundle_rechecks_failed_result_run_record_in_audit_and_verify(
    tmp_path: Path,
) -> None:
    session = _make_session(tmp_path)
    _, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "evidence.zip",
    )

    session_path = session / "session.json"
    local_payload = json.loads(session_path.read_text(encoding="utf-8"))
    local_payload["results"][0]["status"] = "failed"
    local_payload["results"][0]["error"] = "forged failure"
    session_path.write_text(json.dumps(local_payload), encoding="utf-8")
    audit = audit_benchmark_session(session)
    assert audit.successful_runs == 0
    assert audit.failed_runs == 1
    assert any("is not marked failed" in error for error in audit.errors)

    payloads = _read_bundle_payloads(bundle_path)
    bundled_session = json.loads(payloads["session/session.json"])
    bundled_session["results"][0]["status"] = "failed"
    bundled_session["results"][0]["error"] = "forged failure"
    _replace_declared_json_member(payloads, "session/session.json", bundled_session)
    manifest = json.loads(payloads["bundle-manifest.json"])
    manifest["audit"]["successful_runs"] = 0
    manifest["audit"]["failed_runs"] = 1
    payloads["bundle-manifest.json"] = json.dumps(manifest).encode("utf-8")
    forged = tmp_path / "forged-failed-result.zip"
    _write_bundle_payloads(forged, payloads)

    with pytest.raises(BundleError, match="is not marked failed"):
        verify_session_bundle(forged)


def test_bundle_verify_rejects_manifest_audit_run_count_mismatch(tmp_path: Path) -> None:
    session = _make_session(tmp_path)
    _, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "evidence.zip",
    )
    payloads = _read_bundle_payloads(bundle_path)
    manifest = json.loads(payloads["bundle-manifest.json"])
    manifest["audit"]["successful_runs"] = 0
    manifest["audit"]["failed_runs"] = 1
    payloads["bundle-manifest.json"] = json.dumps(manifest).encode("utf-8")
    forged = tmp_path / "forged-audit-counts.zip"
    _write_bundle_payloads(forged, payloads)

    with pytest.raises(BundleError, match="audit run counts do not match"):
        verify_session_bundle(forged)


def test_bundle_rejects_missing_v6_model_session_contract_in_audit_and_verify(
    tmp_path: Path,
) -> None:
    session = _make_session(tmp_path)
    _, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "evidence.zip",
    )

    session_path = session / "session.json"
    local_payload = json.loads(session_path.read_text(encoding="utf-8"))
    del local_payload["model_session"]["runtime"]
    session_path.write_text(json.dumps(local_payload), encoding="utf-8")
    audit = audit_benchmark_session(session)
    assert any("missing required runtime" in error for error in audit.errors)

    payloads = _read_bundle_payloads(bundle_path)
    bundled_session = json.loads(payloads["session/session.json"])
    del bundled_session["model_session"]["runtime"]
    _replace_declared_json_member(payloads, "session/session.json", bundled_session)
    forged = tmp_path / "forged-missing-model-session-contract.zip"
    _write_bundle_payloads(forged, payloads)

    with pytest.raises(BundleError, match="missing required runtime"):
        verify_session_bundle(forged)


def test_bundle_preserves_legacy_v5_session_without_embedded_contracts(
    tmp_path: Path,
) -> None:
    session = _make_session(tmp_path)
    session_path = session / "session.json"
    session_payload = json.loads(session_path.read_text(encoding="utf-8"))
    run_path = session / session_payload["results"][0]["run_directory"] / "run.json"
    run_payload = json.loads(run_path.read_text(encoding="utf-8"))
    for payload in (session_payload, run_payload):
        payload["schema_version"] = 5
        payload.pop("hardware_receipt", None)
        payload.pop("measurement_qualification", None)
    for key in (
        "hardware_receipt",
        "provenance",
        "runtime",
        "runtime_cache",
        "reproducibility_status",
    ):
        session_payload["model_session"].pop(key, None)
    session_path.write_text(json.dumps(session_payload), encoding="utf-8")
    run_path.write_text(json.dumps(run_payload), encoding="utf-8")

    audit = audit_benchmark_session(session)
    assert audit.errors == []
    _, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "legacy-v5-evidence.zip",
    )
    verify_session_bundle(bundle_path)


def test_one_shot_worker_session_adopts_execution_receipt_before_bundle(
    tmp_path: Path,
) -> None:
    _, corpus_path = generate_smoke_corpus(
        tmp_path / "corpus-one-shot",
        cases_per_family=1,
        include_technical=False,
    )
    session, session_directory = BenchmarkRunner().run(
        corpus_manifest=corpus_path,
        model_id="worker-reference",
        output_root=tmp_path / "benchmarks-one-shot",
        device="cpu",
        dtype="uint8",
        seed=9,
        parameters={},
        limit=2,
    )

    assert session.hardware_receipt is not None
    assert session.model_session["hardware_receipt"]["receipt_sha256"] == (
        session.hardware_receipt.receipt_sha256
    )
    run_receipts = [
        json.loads(
            (session_directory / result.run_directory / "run.json").read_text(
                encoding="utf-8"
            )
        )["hardware_receipt"]
        for result in session.results
    ]
    assert all(
        receipt["hardware_identity_sha256"]
        == session.hardware_receipt.hardware_identity_sha256
        for receipt in run_receipts
    )
    assert len({receipt["receipt_sha256"] for receipt in run_receipts}) == 2
    assert run_receipts[-1]["receipt_sha256"] == session.hardware_receipt.receipt_sha256
    _, bundle_path = create_session_bundle(
        session_directory=session_directory,
        output_path=tmp_path / "one-shot-evidence.zip",
        redact_structured_paths=True,
    )
    verify_session_bundle(bundle_path)


def test_bundle_includes_and_validates_declared_benchmark_job(tmp_path: Path) -> None:
    _, corpus_path = generate_smoke_corpus(
        tmp_path / "corpus-job",
        cases_per_family=1,
        include_technical=False,
    )
    arguments = {
        "corpus_manifest": corpus_path,
        "model_id": "lanczos",
        "output_root": tmp_path / "benchmarks-job",
        "device": "cpu",
        "dtype": "uint8",
        "seed": 9,
        "parameters": {},
        "model_path": None,
        "families": None,
        "case_ids": None,
        "limit": 1,
        "continue_on_error": True,
    }
    plan = build_benchmark_plan(**arguments)
    _, session = BenchmarkRunner().run(
        **arguments,
        preflight_plan_hash=plan.plan_hash,
        job_fingerprint=build_job_fingerprint(plan),
    )

    _, bundle = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "job-evidence.zip",
        privacy="strict",
    )
    verify_session_bundle(bundle)
    with zipfile.ZipFile(bundle) as archive:
        assert "session/job.json" in archive.namelist()
    _, extracted = extract_session_bundle(
        bundle_path=bundle,
        output_directory=tmp_path / "job-extracted",
    )
    journal = load_job_journal(extracted / "session" / "job.json")
    assert journal.state is JobState.SUCCEEDED


def test_bundle_detects_tampering(tmp_path: Path) -> None:
    session = _make_session(tmp_path)
    _, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "evidence.zip",
    )
    tampered = tmp_path / "tampered.zip"
    with zipfile.ZipFile(bundle_path, "r") as source, zipfile.ZipFile(
        tampered, "w", compression=zipfile.ZIP_DEFLATED
    ) as destination:
        for info in source.infolist():
            payload = source.read(info.filename)
            if info.filename.endswith("session.json"):
                payload += b" "
            destination.writestr(info, payload)
    with pytest.raises(BundleError, match="mismatch|does not match|Size"):
        verify_session_bundle(tampered)


def test_bundle_verify_rejects_primary_output_rehashed_only_in_outer_manifest(
    tmp_path: Path,
) -> None:
    session = _make_session(tmp_path)
    _, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "evidence.zip",
    )
    forged = tmp_path / "forged-output.zip"
    with zipfile.ZipFile(bundle_path, "r") as source:
        payloads = {name: source.read(name) for name in source.namelist()}

    session_payload = json.loads(payloads["session/session.json"])
    run_directory = session_payload["results"][0]["run_directory"].replace("\\", "/")
    run_member = f"session/{run_directory}/run.json"
    run_payload = json.loads(payloads[run_member])
    output_relative = run_payload["artifacts"]["output"].replace("\\", "/")
    output_member = f"session/{run_directory}/{output_relative}"
    forged_output = payloads[output_member] + b"forged"
    payloads[output_member] = forged_output

    manifest = json.loads(payloads["bundle-manifest.json"])
    output_record = next(
        item for item in manifest["files"] if item["path"] == output_member
    )
    output_record["size_bytes"] = len(forged_output)
    output_record["sha256"] = hashlib.sha256(forged_output).hexdigest()
    payloads["bundle-manifest.json"] = json.dumps(manifest).encode("utf-8")

    with zipfile.ZipFile(forged, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, payload in payloads.items():
            archive.writestr(name, payload)

    with pytest.raises(BundleError, match="recorded output SHA-256 mismatch"):
        verify_session_bundle(forged)


def test_bundle_verify_rejects_missing_successful_output_despite_audit_errors(
    tmp_path: Path,
) -> None:
    session = _make_session(tmp_path)
    _, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "evidence.zip",
    )
    forged = tmp_path / "forged-incomplete.zip"
    with zipfile.ZipFile(bundle_path, "r") as source:
        payloads = {name: source.read(name) for name in source.namelist()}

    session_payload = json.loads(payloads["session/session.json"])
    run_directory = session_payload["results"][0]["run_directory"].replace("\\", "/")
    run_member = f"session/{run_directory}/run.json"
    run_payload = json.loads(payloads[run_member])
    output_relative = run_payload["artifacts"]["output"].replace("\\", "/")
    output_member = f"session/{run_directory}/{output_relative}"
    del payloads[output_member]

    manifest = json.loads(payloads["bundle-manifest.json"])
    manifest["files"] = [
        item for item in manifest["files"] if item["path"] != output_member
    ]
    manifest["audit"]["errors"].append("synthetic incomplete marker")
    payloads["bundle-manifest.json"] = json.dumps(manifest).encode("utf-8")

    with zipfile.ZipFile(forged, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, payload in payloads.items():
            archive.writestr(name, payload)

    with pytest.raises(BundleError, match="missing declared artifact output"):
        verify_session_bundle(forged)


def test_bundle_verify_rejects_duplicate_manifest_file_paths(tmp_path: Path) -> None:
    session = _make_session(tmp_path)
    _, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "evidence.zip",
    )
    forged = tmp_path / "forged-duplicate-manifest-path.zip"
    with zipfile.ZipFile(bundle_path, "r") as source:
        payloads = {name: source.read(name) for name in source.namelist()}
    manifest = json.loads(payloads["bundle-manifest.json"])
    duplicate = json.loads(json.dumps(manifest["files"][0]))
    manifest["files"].append(duplicate)
    privacy = duplicate["privacy"]
    manifest["privacy_summary"]["redacted_files"] += privacy["status"] == "redacted"
    manifest["privacy_summary"]["scanned_files"] += privacy["scan_status"] == "passed"
    manifest["privacy_summary"]["unscanned_files"] += privacy["status"] in {
        "not-scanned",
        "legacy-unverified",
    }
    manifest["privacy_summary"]["total_redactions"] += privacy["redactions"] or 0
    payloads["bundle-manifest.json"] = json.dumps(manifest).encode("utf-8")
    with zipfile.ZipFile(forged, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, payload in payloads.items():
            archive.writestr(name, payload)

    with pytest.raises(BundleError, match="file paths must be unique"):
        verify_session_bundle(forged)


def test_bundle_verify_cross_checks_session_result_summaries(tmp_path: Path) -> None:
    session = _make_session(tmp_path)
    _, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "evidence.zip",
    )
    with zipfile.ZipFile(bundle_path, "r") as source:
        original = {name: source.read(name) for name in source.namelist()}

    variants = (
        ("case-id", {"case_id": "forged-case"}, "Case id mismatch"),
        ("family", {"family": "forged-family"}, "Case family mismatch"),
        ("quality", {"quality_metrics": {"psnr": 999}}, "Quality metrics mismatch"),
        ("timing", {"total_seconds": 0.0001}, "Total timing mismatch"),
    )
    for label, changes, expected_error in variants:
        payloads = dict(original)
        session_payload = json.loads(payloads["session/session.json"])
        session_payload["results"][0].update(changes)
        encoded_session = json.dumps(session_payload).encode("utf-8")
        payloads["session/session.json"] = encoded_session
        manifest = json.loads(payloads["bundle-manifest.json"])
        session_record = next(
            item for item in manifest["files"] if item["path"] == "session/session.json"
        )
        session_record["size_bytes"] = len(encoded_session)
        session_record["sha256"] = hashlib.sha256(encoded_session).hexdigest()
        payloads["bundle-manifest.json"] = json.dumps(manifest).encode("utf-8")
        forged = tmp_path / f"forged-session-{label}.zip"
        with zipfile.ZipFile(forged, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, payload in payloads.items():
                archive.writestr(name, payload)

        with pytest.raises(BundleError, match=expected_error):
            verify_session_bundle(forged)


def test_bundle_verify_rejects_run_hardware_identity_rewritten_in_outer_manifest(
    tmp_path: Path,
) -> None:
    session = _make_session(tmp_path)
    _, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "evidence.zip",
    )
    with zipfile.ZipFile(bundle_path, "r") as source:
        payloads = {name: source.read(name) for name in source.namelist()}
    session_payload = json.loads(payloads["session/session.json"])
    run_directory = session_payload["results"][0]["run_directory"]
    run_member = f"session/{run_directory}/run.json"
    run_payload = json.loads(payloads[run_member])
    receipt = HardwareReceiptRecord.model_validate(run_payload["hardware_receipt"])
    draft = receipt.model_copy(
        update={"host": receipt.host.model_copy(update={"machine": "forged-machine"})}
    )
    forged_receipt = json.loads(json.dumps(run_payload["hardware_receipt"]))
    forged_receipt["host"]["machine"] = "forged-machine"
    forged_receipt["hardware_identity_sha256"] = canonical_sha256(
        hardware_identity_material(draft)
    )
    forged_receipt.pop("receipt_sha256", None)
    forged_receipt["receipt_sha256"] = canonical_sha256(forged_receipt)
    HardwareReceiptRecord.model_validate(forged_receipt)
    run_payload["hardware_receipt"] = forged_receipt
    encoded_run = json.dumps(run_payload).encode("utf-8")
    payloads[run_member] = encoded_run
    manifest = json.loads(payloads["bundle-manifest.json"])
    run_manifest = next(item for item in manifest["files"] if item["path"] == run_member)
    run_manifest["size_bytes"] = len(encoded_run)
    run_manifest["sha256"] = hashlib.sha256(encoded_run).hexdigest()
    payloads["bundle-manifest.json"] = json.dumps(manifest).encode("utf-8")
    forged = tmp_path / "forged-hardware-identity.zip"
    with zipfile.ZipFile(forged, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, payload in payloads.items():
            archive.writestr(name, payload)

    with pytest.raises(BundleError, match="Hardware receipt mismatch"):
        verify_session_bundle(forged)


def test_bundle_verify_rejects_run_runtime_rewritten_in_outer_manifest(
    tmp_path: Path,
) -> None:
    session = _make_session(tmp_path)
    _, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "evidence.zip",
    )
    with zipfile.ZipFile(bundle_path, "r") as source:
        payloads = {name: source.read(name) for name in source.namelist()}
    session_payload = json.loads(payloads["session/session.json"])
    run_directory = session_payload["results"][0]["run_directory"]
    run_member = f"session/{run_directory}/run.json"
    run_payload = json.loads(payloads[run_member])
    run_payload["runtime"]["resolved"]["provider"] = "forged-provider"
    encoded_run = json.dumps(run_payload).encode("utf-8")
    payloads[run_member] = encoded_run
    manifest = json.loads(payloads["bundle-manifest.json"])
    run_manifest = next(item for item in manifest["files"] if item["path"] == run_member)
    run_manifest["size_bytes"] = len(encoded_run)
    run_manifest["sha256"] = hashlib.sha256(encoded_run).hexdigest()
    payloads["bundle-manifest.json"] = json.dumps(manifest).encode("utf-8")
    forged = tmp_path / "forged-runtime.zip"
    with zipfile.ZipFile(forged, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, payload in payloads.items():
            archive.writestr(name, payload)

    with pytest.raises(BundleError, match="Runtime resolution mismatch"):
        verify_session_bundle(forged)


def test_bundle_verify_rejects_explicit_directory_members(tmp_path: Path) -> None:
    session = _make_session(tmp_path)
    _, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "evidence.zip",
    )
    forged = tmp_path / "forged-directory-alias.zip"
    forged.write_bytes(bundle_path.read_bytes())
    directory = zipfile.ZipInfo("session/session.json/")
    directory.create_system = 3
    directory.external_attr = (stat.S_IFDIR | 0o755) << 16
    with zipfile.ZipFile(forged, "a") as archive:
        archive.writestr(directory, b"")

    with pytest.raises(BundleError, match="unsupported explicit directory entry"):
        verify_session_bundle(forged)


def test_bundle_audit_rejects_postprocess_sidecar_tampering(tmp_path: Path) -> None:
    session = _make_session(tmp_path)
    session_payload = json.loads((session / "session.json").read_text(encoding="utf-8"))
    run_directory = session / session_payload["results"][0]["run_directory"]
    run_payload = json.loads((run_directory / "run.json").read_text(encoding="utf-8"))
    sidecar = run_directory / run_payload["artifacts"]["postprocess_diagnostics"]
    sidecar.write_bytes(sidecar.read_bytes() + b"tampered")

    audit = audit_benchmark_session(session)

    assert any("postprocess diagnostics SHA-256 mismatch" in error for error in audit.errors)


def test_bundle_redaction_refreshes_postprocess_sidecar_hash(tmp_path: Path) -> None:
    session = _make_session(tmp_path)
    session_payload = json.loads((session / "session.json").read_text(encoding="utf-8"))
    run_directory = session / session_payload["results"][0]["run_directory"]
    run_path = run_directory / "run.json"
    run_payload = json.loads(run_path.read_text(encoding="utf-8"))
    sidecar = run_directory / run_payload["artifacts"]["postprocess_diagnostics"]
    sidecar_payload = json.loads(sidecar.read_text(encoding="utf-8"))
    sidecar_payload["warnings"].append("Diagnostic file: /Users/alice/private/input.png")
    sidecar.write_text(json.dumps(sidecar_payload, indent=2), encoding="utf-8")
    run_payload["adapter_metrics"]["postprocess_diagnostics_sha256"] = hashlib.sha256(
        sidecar.read_bytes()
    ).hexdigest()
    run_path.write_text(json.dumps(run_payload, indent=2), encoding="utf-8")

    _, bundle = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "redacted-postprocess.zip",
        privacy="strict",
    )
    _, extracted = extract_session_bundle(
        bundle_path=bundle,
        output_directory=tmp_path / "extracted-postprocess",
    )

    audit = audit_benchmark_session(extracted / "session")
    assert audit.errors == []
    extracted_sidecar = next((extracted / "session").rglob("postprocess.json"))
    assert "/Users/alice" not in extracted_sidecar.read_text(encoding="utf-8")


def test_bundle_rejects_declared_size_over_limit(tmp_path: Path) -> None:
    session = _make_session(tmp_path)
    _, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "evidence-limits.zip",
    )
    with pytest.raises(BundleError, match="limit|exceed"):
        verify_session_bundle(
            bundle_path,
            max_total_uncompressed_bytes=64,
        )


def test_bundle_redacts_paths_embedded_in_structured_messages(tmp_path: Path) -> None:
    session = _make_session(tmp_path)
    session_payload = json.loads((session / "session.json").read_text(encoding="utf-8"))
    run_path = session / session_payload["results"][0]["run_directory"] / "run.json"
    run_payload = json.loads(run_path.read_text(encoding="utf-8"))
    run_payload["warnings"].append(
        'File "/Users/alice/project/worker.py", line 260; model: /Users/alice/models/a.safetensors'
    )
    run_path.write_text(json.dumps(run_payload), encoding="utf-8")

    _, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "redacted.zip",
    )
    _, extracted = extract_session_bundle(
        bundle_path=bundle_path,
        output_directory=tmp_path / "redacted",
    )
    extracted_run = json.loads(
        (extracted / "session" / run_path.relative_to(session)).read_text(encoding="utf-8")
    )
    warning = extracted_run["warnings"][-1]
    assert "/Users/alice" not in warning
    assert "redacted://local/worker.py" in warning
    assert "redacted://local/a.safetensors" in warning


def test_bundle_redaction_fails_closed_for_invalid_structured_file(tmp_path: Path) -> None:
    session = _make_session(tmp_path)
    session_payload = json.loads((session / "session.json").read_text(encoding="utf-8"))
    summary_path = session / session_payload["artifacts"]["summary"]
    summary_path.write_text("{private: /Users/alice/secret", encoding="utf-8")

    with pytest.raises(BundleError, match=f"redact.*{summary_path.name}"):
        create_session_bundle(
            session_directory=session,
            output_path=tmp_path / "invalid-structured.zip",
        )


def test_strict_privacy_redacts_and_scans_every_supported_text_format(
    tmp_path: Path,
) -> None:
    session = _make_session(tmp_path)
    fake_secret = "fake-secret-value-123456"
    home_path = str(Path.home() / "private" / "portrait.png")
    temporary_path = str(Path(tempfile.gettempdir()) / "private" / "worker.log")
    run_path = _attach_text_artifacts(
        session,
        {
            "privacy_txt": (
                "artifacts/privacy.txt",
                f"source={home_path}\nGITHUB_TOKEN={fake_secret}\n",
            ),
            "privacy_log": (
                "artifacts/privacy.log",
                f'File "{temporary_path}", line 7; Authorization: Bearer abcdefghijklmnop\n',
            ),
            "privacy_html": (
                "artifacts/privacy.html",
                '<pre>model=/Users/alice/models/a.safetensors; token=html-secret-12345</pre>',
            ),
            "privacy_csv": (
                "artifacts/privacy.csv",
                "path,credential\n/Users/alice/input.png,hf_123456789abcdef\n",
            ),
            "privacy_jsonl": (
                "artifacts/privacy.jsonl",
                json.dumps(
                    {
                        "path": "/Users/alice/request.json",
                        "api_key": "jsonl-secret-12345",
                    }
                )
                + "\n",
            ),
        },
    )
    run_payload = json.loads(run_path.read_text(encoding="utf-8"))
    run_payload["context"]["api_key"] = "json-secret-12345"
    run_path.write_text(json.dumps(run_payload), encoding="utf-8")

    manifest, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "strict.zip",
        privacy="strict",
    )

    assert manifest.schema_version == 3
    assert manifest.privacy_profile == "strict"
    assert manifest.privacy_profile_version == 1
    assert manifest.privacy_summary.scanned_files > 0
    assert manifest.privacy_summary.total_redactions >= 8
    strict_suffixes = {".json", ".jsonl", ".yaml", ".yml", ".txt", ".log", ".html", ".csv"}
    for record in manifest.files:
        if Path(record.path).suffix.lower() in strict_suffixes:
            assert record.privacy.scan_status == "passed"
            assert record.privacy.status in {"redacted", "scanned-clean"}

    _, extracted = extract_session_bundle(
        bundle_path=bundle_path,
        output_directory=tmp_path / "strict-extracted",
    )
    text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in extracted.rglob("*")
        if path.is_file() and path.suffix.lower() in strict_suffixes
    )
    for private_value in (
        str(Path.home()),
        tempfile.gettempdir(),
        "/Users/alice",
        fake_secret,
        "json-secret-12345",
        "jsonl-secret-12345",
        "html-secret-12345",
        "hf_123456789abcdef",
        "abcdefghijklmnop",
    ):
        assert private_value not in text


def test_structured_and_none_profiles_expose_their_limited_scope(tmp_path: Path) -> None:
    session = _make_session(tmp_path)
    run_path = _attach_text_artifacts(
        session,
        {
            "privacy_log": (
                "artifacts/privacy.log",
                "source=/Users/alice/private.png GITHUB_TOKEN=fake-secret-12345\n",
            )
        },
    )
    run_payload = json.loads(run_path.read_text(encoding="utf-8"))
    run_payload["warnings"].append("source=/Users/alice/structured.png")
    run_path.write_text(json.dumps(run_payload), encoding="utf-8")

    structured, structured_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "structured.zip",
        privacy="structured",
    )
    assert structured.privacy_profile == "structured"
    log_record = next(record for record in structured.files if record.path.endswith("privacy.log"))
    assert log_record.privacy.status == "not-scanned"
    with zipfile.ZipFile(structured_path) as archive:
        assert "/Users/alice/private.png" in archive.read(log_record.path).decode()

    none, none_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "none.zip",
        privacy="none",
    )
    assert none.privacy_profile == "none"
    run_record = next(record for record in none.files if record.path.endswith("/run.json"))
    assert run_record.privacy.status == "not-scanned"
    with zipfile.ZipFile(none_path) as archive:
        assert "/Users/alice/structured.png" in archive.read(run_record.path).decode()


def test_strict_privacy_fails_closed_when_a_path_survives_redaction(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _make_session(tmp_path)
    _attach_text_artifacts(
        session,
        {"privacy_log": ("artifacts/privacy.log", "source=/Users/alice/private.png\n")},
    )
    monkeypatch.setattr(
        "raster_upscale.bundles.archive._redact_embedded_paths",
        lambda value, **_kwargs: value,
    )

    with pytest.raises(BundleError, match="privacy scan.*absolute filesystem path"):
        create_session_bundle(
            session_directory=session,
            output_path=tmp_path / "strict-failure.zip",
            privacy="strict",
        )


def test_verify_rescans_strict_bundle_instead_of_trusting_its_receipt(
    tmp_path: Path,
) -> None:
    session = _make_session(tmp_path)
    _attach_text_artifacts(
        session,
        {"privacy_log": ("artifacts/privacy.log", "clean diagnostics\n")},
    )
    _, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "strict.zip",
        privacy="strict",
    )
    forged = tmp_path / "forged-strict.zip"
    with zipfile.ZipFile(bundle_path, "r") as source:
        payloads = {name: source.read(name) for name in source.namelist()}
    manifest = json.loads(payloads["bundle-manifest.json"])
    record = next(item for item in manifest["files"] if item["path"].endswith("privacy.log"))
    forged_payload = b"source=/Users/alice/private.png\n"
    payloads[record["path"]] = forged_payload
    record["size_bytes"] = len(forged_payload)
    record["sha256"] = hashlib.sha256(forged_payload).hexdigest()
    payloads["bundle-manifest.json"] = json.dumps(manifest).encode()
    with zipfile.ZipFile(forged, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, payload in payloads.items():
            archive.writestr(name, payload)

    with pytest.raises(BundleError, match="privacy scan.*absolute filesystem path"):
        verify_session_bundle(forged)


def test_bundle_excludes_undeclared_session_files(tmp_path: Path) -> None:
    session = _make_session(tmp_path)
    (session / "parasite.txt").write_text("not evidence", encoding="utf-8")

    _, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "declared-only.zip",
    )

    with zipfile.ZipFile(bundle_path) as archive:
        assert "session/parasite.txt" not in archive.namelist()


def test_bundle_creation_rejects_declared_source_symlink(tmp_path: Path) -> None:
    session = _make_session(tmp_path)
    session_payload = json.loads((session / "session.json").read_text(encoding="utf-8"))
    summary_path = session / session_payload["artifacts"]["summary"]
    original_path = summary_path.with_name("summary-original.json")
    summary_path.replace(original_path)
    try:
        os.symlink(original_path.name, summary_path)
    except OSError as exc:
        pytest.skip(f"symlinks are unavailable: {exc}")

    with pytest.raises(BundleError, match="symlink"):
        create_session_bundle(
            session_directory=session,
            output_path=tmp_path / "symlinked-source.zip",
        )


def test_bundle_creation_failure_preserves_existing_archive(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _make_session(tmp_path)
    destination = tmp_path / "existing.zip"
    destination.write_bytes(b"existing bundle")

    def fail_publish(_source: Path, _destination: Path) -> None:
        raise OSError("synthetic publication failure")

    monkeypatch.setattr("raster_upscale.bundles.archive.publish_file_atomic", fail_publish)
    with pytest.raises(OSError, match="synthetic publication failure"):
        create_session_bundle(
            session_directory=session,
            output_path=destination,
            overwrite=True,
        )

    assert destination.read_bytes() == b"existing bundle"


def test_bundle_creation_rejects_symlink_destination(tmp_path: Path) -> None:
    session = _make_session(tmp_path)
    actual = tmp_path / "actual.zip"
    actual.write_bytes(b"do not replace")
    destination = tmp_path / "destination.zip"
    try:
        os.symlink(actual.name, destination)
    except OSError as exc:
        pytest.skip(f"symlinks are unavailable: {exc}")

    with pytest.raises(BundleError, match="destination.*symlink"):
        create_session_bundle(
            session_directory=session,
            output_path=destination,
            overwrite=True,
        )

    assert actual.read_bytes() == b"do not replace"


def test_bundle_overwrite_replaces_directory_without_stale_files(tmp_path: Path) -> None:
    session = _make_session(tmp_path)
    _, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "evidence.zip",
    )
    destination = tmp_path / "extracted"
    extract_session_bundle(bundle_path=bundle_path, output_directory=destination)
    stale = destination / "stale.txt"
    stale.write_text("stale", encoding="utf-8")

    extract_session_bundle(
        bundle_path=bundle_path,
        output_directory=destination,
        overwrite=True,
    )

    assert not stale.exists()
    assert (destination / "bundle-manifest.json").is_file()


def test_bundle_extraction_failure_preserves_existing_destination(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _make_session(tmp_path)
    _, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "evidence.zip",
    )
    destination = tmp_path / "extracted"
    destination.mkdir()
    sentinel = destination / "sentinel.txt"
    sentinel.write_text("keep me", encoding="utf-8")

    def fail_extract(*_args: object, **_kwargs: object) -> int:
        raise BundleError("synthetic extraction failure")

    monkeypatch.setattr("raster_upscale.bundles.archive._extract_member_capped", fail_extract)
    with pytest.raises(BundleError, match="synthetic extraction failure"):
        extract_session_bundle(
            bundle_path=bundle_path,
            output_directory=destination,
            overwrite=True,
        )

    assert sentinel.read_text(encoding="utf-8") == "keep me"
    assert not (destination / "bundle-manifest.json").exists()
    assert not destination.with_name(f".{destination.name}.rollback").exists()


def test_bundle_swap_failure_restores_existing_destination(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _make_session(tmp_path)
    _, bundle_path = create_session_bundle(
        session_directory=session,
        output_path=tmp_path / "evidence.zip",
    )
    destination = tmp_path / "extracted"
    destination.mkdir()
    sentinel = destination / "sentinel.txt"
    sentinel.write_text("keep me", encoding="utf-8")
    real_replace = Path.replace

    def fail_staging_swap(path: Path, target: Path) -> Path:
        if path.name == "payload" and Path(target) == destination:
            raise OSError("synthetic swap failure")
        return real_replace(path, target)

    monkeypatch.setattr(Path, "replace", fail_staging_swap)
    with pytest.raises(OSError, match="synthetic swap failure"):
        extract_session_bundle(
            bundle_path=bundle_path,
            output_directory=destination,
            overwrite=True,
        )

    assert sentinel.read_text(encoding="utf-8") == "keep me"
    assert not destination.with_name(f".{destination.name}.rollback").exists()


def test_untrusted_zip_extraction_rejects_escape_without_partial_output(tmp_path: Path) -> None:
    archive_path = tmp_path / "hostile.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("safe/page.png", b"png")
        archive.writestr("../escaped.txt", b"secret")

    destination = tmp_path / "extract"
    with pytest.raises(BundleError, match="Unsafe archive member path"):
        extract_untrusted_zip(archive_path, destination)

    assert not destination.exists()
    assert not (tmp_path / "escaped.txt").exists()


@pytest.mark.parametrize(
    "alias",
    [
        "safe\\nested\\..\\page.png",
        "safe//page.png",
        "safe/./page.png",
    ],
)
def test_untrusted_zip_rejects_noncanonical_member_aliases(
    tmp_path: Path,
    alias: str,
) -> None:
    archive_path = tmp_path / "aliases.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("safe/page.png", b"canonical")
        archive.writestr(alias, b"alias")

    destination = tmp_path / "extract"
    with pytest.raises(BundleError, match="Unsafe archive member path"):
        extract_untrusted_zip(archive_path, destination)

    assert not destination.exists()


def test_untrusted_zip_rejects_cross_platform_case_collisions(tmp_path: Path) -> None:
    archive_path = tmp_path / "case-collision.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("safe/page.png", b"lower")
        archive.writestr("SAFE/PAGE.PNG", b"upper")

    destination = tmp_path / "extract"
    with pytest.raises(BundleError, match="collide across supported filesystems"):
        extract_untrusted_zip(archive_path, destination)

    assert not destination.exists()


@pytest.mark.parametrize("name", ["CON .txt", "COM¹.bin", "LPT².log", "conout$.json"])
def test_untrusted_zip_rejects_windows_reserved_device_names(
    tmp_path: Path,
    name: str,
) -> None:
    archive_path = tmp_path / "reserved-device.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr(f"safe/{name}", b"unsafe on Windows")

    destination = tmp_path / "extract"
    with pytest.raises(BundleError, match="Unsafe archive member path"):
        extract_untrusted_zip(archive_path, destination)

    assert not destination.exists()


def test_untrusted_zip_extraction_rejects_symlink_member(tmp_path: Path) -> None:
    archive_path = tmp_path / "symlink.zip"
    member = zipfile.ZipInfo("link")
    member.create_system = 3
    member.external_attr = (stat.S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr(member, "target")

    destination = tmp_path / "extract"
    with pytest.raises(BundleError, match="not a regular file or directory"):
        extract_untrusted_zip(archive_path, destination)

    assert not destination.exists()
