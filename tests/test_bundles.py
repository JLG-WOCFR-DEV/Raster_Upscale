from __future__ import annotations

import json
import os
import stat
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
    session_payload = json.loads((session / "session.json").read_text(encoding="utf-8"))
    summary_path = session / session_payload["artifacts"]["summary"]
    summary_path.write_text("{private: /Users/alice/secret", encoding="utf-8")

    with pytest.raises(BundleError, match=f"redact.*{summary_path.name}"):
        create_session_bundle(
            session_directory=session,
            output_path=tmp_path / "invalid-structured.zip",
        )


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
