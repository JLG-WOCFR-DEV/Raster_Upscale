from __future__ import annotations

import json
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
    (session / "unparseable.json").write_text("{private: /Users/alice/secret", encoding="utf-8")

    with pytest.raises(BundleError, match="redact.*unparseable.json"):
        create_session_bundle(
            session_directory=session,
            output_path=tmp_path / "invalid-structured.zip",
        )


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
