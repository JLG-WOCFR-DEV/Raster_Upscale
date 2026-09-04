from __future__ import annotations

import hashlib
import json
import os
import shutil
import zipfile
from pathlib import Path

import pytest
from PIL import Image

import raster_upscale.benchmark.import_session as commercial
from raster_upscale.benchmark.runner import BenchmarkRunner
from raster_upscale.bundles.archive import (
    BundleError,
    audit_benchmark_session,
    create_session_bundle,
    extract_session_bundle,
    verify_session_bundle,
)
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.evaluation.builder import EvaluationBuilder, validate_evaluation_directory
from raster_upscale.image.io import sha256_file
from raster_upscale.runs.importer import ExternalResultImporter


@pytest.fixture
def challenge(tmp_path: Path) -> Path:
    corpus, manifest = generate_smoke_corpus(
        tmp_path / "corpus", cases_per_family=1, include_technical=False
    )
    cases = corpus.cases[:2]
    root = commercial.export_commercial_challenge(
        corpus_manifest=manifest,
        output_directory=tmp_path / "challenge",
        case_ids=[case.id for case in cases],
    )
    # Preserve a real encoded format, not only a normalized PNG.
    for case in cases:
        with Image.open(case.resolve_reference(manifest)) as image:
            image.convert("RGB").save(root / "outputs" / f"{case.id}.jpg", quality=93)
    return root


def metadata(**changes: object) -> commercial.CommercialImportMetadata:
    return commercial.CommercialImportMetadata.model_validate(
        {
            "application": "Test application",
            "application_version": "fixture-1",
            "model_name": "Fixture model",
            "preset": "Fixture settings",
            "execution_mode": "local",
            "output_color_space": "sRGB (declared)",
            **changes,
        }
    )


def test_import_remains_replayable_after_move_and_privacy_bundle(
    tmp_path: Path,
    challenge: Path,
) -> None:
    challenge_file = challenge / "challenge.json"
    # A clean manifest's byte hash must survive the privacy export, including its formatting.
    challenge_file.write_text(json.dumps(json.loads(challenge_file.read_text())) + "\n")
    session, directory, receipt = commercial.import_commercial_challenge(
        challenge_directory=challenge,
        output_root=tmp_path / "imports",
        metadata=metadata(),
    )
    assert (directory / session.corpus_manifest).is_file()
    assert all(result.total_seconds is None for result in session.results)
    assert (
        json.loads((directory / "summary.json").read_text())["overall"]["total_seconds"]["count"]
        == 0
    )
    for output in receipt.outputs:
        frozen = directory / "challenge/outputs" / output.output_file
        assert sha256_file(frozen) == output.sha256
        assert frozen.read_bytes() == (challenge / "outputs" / output.output_file).read_bytes()
    for path in directory.rglob("*.json"):
        assert ".commercial-import-" not in path.read_text()
    if os.name == "posix":
        assert directory.stat().st_mode & 0o777 == 0o700
        assert all(path.stat().st_mode & 0o077 == 0 for path in directory.rglob("*"))

    # Discard the caller's originals and move the session before creating evidence.
    shutil.rmtree(challenge)
    moved = tmp_path / "moved-session"
    directory.rename(moved)
    assert audit_benchmark_session(moved).errors == []
    bundle_manifest, bundle = create_session_bundle(
        session_directory=moved,
        output_path=tmp_path / "evidence.zip",
    )
    assert verify_session_bundle(bundle).bundle_id == bundle_manifest.bundle_id
    _, extracted = extract_session_bundle(
        bundle_path=bundle,
        output_directory=tmp_path / "extracted",
    )
    replay_source = extracted / "session/challenge"
    assert sha256_file(replay_source / "challenge.json") == receipt.challenge_sha256
    _, replay, replay_receipt = commercial.import_commercial_challenge(
        challenge_directory=replay_source,
        output_root=tmp_path / "replay",
        metadata=metadata(),
    )
    assert replay_receipt == receipt
    assert audit_benchmark_session(replay).errors == []

    # The frozen corpus can also produce a real local comparator and a valid blinded package.
    _, lanczos = BenchmarkRunner().run(
        corpus_manifest=replay_source / "protocol/corpus.json",
        model_id="lanczos",
        output_root=tmp_path / "lanczos",
        device="cpu",
        dtype="uint8",
        seed=7,
        parameters={},
    )
    evaluation, evaluation_root = EvaluationBuilder().create(
        session_directories=[replay, lanczos],
        output_directory=tmp_path / "blind",
        random_seed=7,
        locale="fr",
        include_rois=False,
    )
    assert len(evaluation.items) == 2
    assert validate_evaluation_directory(evaluation_root) == []


def test_import_uses_frozen_bytes_when_original_changes(
    tmp_path: Path,
    challenge: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_import = ExternalResultImporter.import_result

    def mutate_original(self: ExternalResultImporter, **kwargs):
        source = challenge / "outputs" / kwargs["result_path"].name
        source.write_bytes(b"changed by the external application after freezing")
        return original_import(self, **kwargs)

    monkeypatch.setattr(ExternalResultImporter, "import_result", mutate_original)
    session, directory, receipt = commercial.import_commercial_challenge(
        challenge_directory=challenge,
        output_root=tmp_path / "imports",
        metadata=metadata(),
    )
    for result, output in zip(session.results, receipt.outputs, strict=True):
        run = json.loads((directory / str(result.run_directory) / "run.json").read_text())
        assert run["adapter_metrics"]["external_result_source_sha256"] == output.sha256
        assert sha256_file(directory / "challenge/outputs" / output.output_file) == output.sha256
    assert audit_benchmark_session(directory).errors == []


def test_import_rejects_bytes_changed_while_freezing(
    tmp_path: Path,
    challenge: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    copy = commercial.copy_verified_artifact

    def changing_copy(root: Path, relative: str, *args, **kwargs):
        if relative.startswith("outputs/"):
            (root / relative).write_bytes(b"changed before copy")
        return copy(root, relative, *args, **kwargs)

    monkeypatch.setattr(commercial, "copy_verified_artifact", changing_copy)
    with pytest.raises(ValueError, match="changed during import"):
        commercial.import_commercial_challenge(
            challenge_directory=challenge,
            output_root=tmp_path / "imports",
            metadata=metadata(),
        )
    assert list((tmp_path / "imports").iterdir()) == []


def test_import_does_not_publish_a_partial_session_on_second_run_failure(
    tmp_path: Path,
    challenge: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_import = ExternalResultImporter.import_result
    calls = 0

    def fail_second(self: ExternalResultImporter, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("fixture: storage failure on second image")
        return original_import(self, **kwargs)

    monkeypatch.setattr(ExternalResultImporter, "import_result", fail_second)
    with pytest.raises(OSError, match="storage failure"):
        commercial.import_commercial_challenge(
            challenge_directory=challenge,
            output_root=tmp_path / "imports",
            metadata=metadata(),
        )
    assert calls == 2
    assert list((tmp_path / "imports").iterdir()) == []
    assert len(list((challenge / "outputs").glob("*.jpg"))) == 2


@pytest.mark.parametrize("part", ["outputs", "protocol", "inputs"])
def test_import_rejects_linked_directories(
    tmp_path: Path,
    challenge: Path,
    part: str,
) -> None:
    external = tmp_path / f"linked-{part}"
    (challenge / part).rename(external)
    (challenge / part).symlink_to(external, target_is_directory=True)
    with pytest.raises(ValueError, match="symbolic link"):
        commercial.import_commercial_challenge(
            challenge_directory=challenge,
            output_root=tmp_path / "imports",
            metadata=metadata(),
        )
    assert not (tmp_path / "imports").exists()


def test_import_rejects_forged_challenge_identity(tmp_path: Path, challenge: Path) -> None:
    document = json.loads((challenge / "challenge.json").read_text())
    document["challenge_id"] = "0" * 64
    (challenge / "challenge.json").write_text(json.dumps(document))
    with pytest.raises(ValueError, match="identity does not match"):
        commercial.import_commercial_challenge(
            challenge_directory=challenge,
            output_root=tmp_path / "imports",
            metadata=metadata(),
        )
    assert not (tmp_path / "imports").exists()


def test_unsupported_16_bit_output_is_rejected_before_session_creation(
    tmp_path: Path,
    challenge: Path,
) -> None:
    source = next((challenge / "outputs").glob("*.jpg"))
    with Image.open(source) as image:
        size = image.size
    source.unlink()
    Image.new("I;16", size, 16384).save(source.with_suffix(".png"))
    with pytest.raises(ValueError, match="16-bit source pixels"):
        commercial.import_commercial_challenge(
            challenge_directory=challenge,
            output_root=tmp_path / "imports",
            metadata=metadata(),
        )
    assert not (tmp_path / "imports").exists()


def test_snapshot_tampering_is_rejected_locally_and_in_a_rehashed_zip(
    tmp_path: Path,
    challenge: Path,
) -> None:
    _, directory, receipt = commercial.import_commercial_challenge(
        challenge_directory=challenge,
        output_root=tmp_path / "imports",
        metadata=metadata(),
    )
    _, bundle = create_session_bundle(
        session_directory=directory,
        output_path=tmp_path / "valid.zip",
    )
    relative = f"challenge/outputs/{receipt.outputs[0].output_file}"
    corrupted = b"bytes changed after import"
    (directory / relative).write_bytes(corrupted)
    assert any(
        "commercial snapshot SHA-256 mismatch" in e
        for e in audit_benchmark_session(directory).errors
    )
    with zipfile.ZipFile(bundle) as archive:
        payloads = {name: archive.read(name) for name in archive.namelist()}
    member = f"session/{relative}"
    payloads[member] = corrupted
    manifest = json.loads(payloads["bundle-manifest.json"])
    file = next(item for item in manifest["files"] if item["path"] == member)
    file["size_bytes"] = len(corrupted)
    file["sha256"] = hashlib.sha256(corrupted).hexdigest()
    payloads["bundle-manifest.json"] = json.dumps(manifest).encode()
    forged = tmp_path / "rehashed.zip"
    with zipfile.ZipFile(forged, "w") as archive:
        for name, content in payloads.items():
            archive.writestr(name, content)
    with pytest.raises(BundleError, match="commercial snapshot SHA-256 mismatch"):
        verify_session_bundle(forged)


@pytest.mark.parametrize("name", ["commercial_execution_mode", "application", "model_name"])
def test_commercial_parameters_cannot_override_provenance(name: str) -> None:
    with pytest.raises(ValueError, match="reserved"):
        metadata(parameters={name: "spoofed"})


@pytest.mark.parametrize("target", ["receipt", "session", "run"])
def test_snapshot_rejects_inconsistent_application_identity(
    tmp_path: Path,
    challenge: Path,
    target: str,
) -> None:
    session, directory, _ = commercial.import_commercial_challenge(
        challenge_directory=challenge,
        output_root=tmp_path / "imports",
        metadata=metadata(),
    )
    if target == "receipt":
        path = directory / "commercial-import-v1.json"
        document = json.loads(path.read_text())
        document["metadata"]["application"] = "Different application"
    elif target == "session":
        path = directory / "session.json"
        document = json.loads(path.read_text())
        document["parameters"]["application"] = "Different application"
    else:
        path = directory / str(session.results[0].run_directory) / "run.json"
        document = json.loads(path.read_text())
        document["context"]["external_application"] = "Different application"
    path.write_text(json.dumps(document))
    assert any(
        "Invalid commercial snapshot" in e for e in audit_benchmark_session(directory).errors
    )
