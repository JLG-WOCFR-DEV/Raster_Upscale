"""External commercial session import."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from PIL import Image

from raster_upscale.benchmark.import_session import (
    CommercialChallengeDocument,
    CommercialImportMetadata,
    export_commercial_challenge,
    find_result_for_case,
    import_commercial_challenge,
    import_external_session,
)
from raster_upscale.benchmark.schema import CaseBenchmarkStatus
from raster_upscale.bundles.archive import create_session_bundle, verify_session_bundle
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.corpus.repository import load_corpus, validate_corpus_files


def test_find_result_for_case(tmp_path: Path) -> None:
    (tmp_path / "foo-bar_4x.png").write_bytes(b"x")
    # empty file still "exists"
    assert find_result_for_case(tmp_path, "foo-bar") is not None


def test_import_external_session(tmp_path: Path) -> None:
    smoke, manifest = generate_smoke_corpus(
        tmp_path / "smoke", cases_per_family=1, include_technical=False, overwrite=True
    )
    corpus_path = manifest
    # pick first case
    case = smoke.cases[0]
    results = tmp_path / "results"
    results.mkdir()
    # external "upscale" = just the reference (perfect)
    ref = case.resolve_reference(corpus_path)
    out = results / f"{case.id}.png"
    Image.open(ref).save(out)

    session, session_dir = import_external_session(
        corpus_manifest=corpus_path,
        results_dir=results,
        output_root=tmp_path / "bench",
        label="Fake Topaz",
        application="UnitTest",
        application_version="0.0",
        case_ids=[case.id],
    )
    assert (session_dir / "session.json").is_file()
    assert session.model_id.startswith("external-")
    ok = [r for r in session.results if r.status is CaseBenchmarkStatus.SUCCEEDED]
    assert len(ok) == 1
    assert ok[0].quality_metrics.get("reference_psnr_db") is not None
    run = next((session_dir / str(ok[0].run_directory)).glob("run.json"))
    assert f'"case_id": "{case.id}"' in run.read_text(encoding="utf-8")

    manifest, bundle_path = create_session_bundle(
        session_directory=session_dir,
        output_path=tmp_path / "external-evidence.zip",
    )
    assert verify_session_bundle(bundle_path).bundle_id == manifest.bundle_id


def test_export_commercial_challenge(tmp_path: Path) -> None:
    smoke, manifest = generate_smoke_corpus(
        tmp_path / "smoke", cases_per_family=1, include_technical=False, overwrite=True
    )
    out = tmp_path / "challenge"
    path = export_commercial_challenge(
        corpus_manifest=manifest,
        output_directory=out,
        case_ids=[smoke.cases[0].id],
        overwrite=True,
    )
    assert (path / "inputs").is_dir()
    assert (path / "outputs").is_dir()
    assert (path / "challenge.json").is_file()
    assert (path / "README.md").is_file()
    assert any((path / "inputs").iterdir())
    document = CommercialChallengeDocument.model_validate_json(
        (path / "challenge.json").read_text(encoding="utf-8")
    )
    portable_manifest = path / document.corpus_manifest
    portable_corpus = load_corpus(portable_manifest)

    assert document.schema_version == 2
    assert document.corpus_id == smoke.id
    assert len(document.cases) == 1
    assert document.privacy.local_only is True
    assert document.privacy.user_content_included is False
    assert document.privacy.absolute_paths_included is False
    assert document.comparison_scope.output_quality_only is True
    assert document.comparison_scope.performance_equity_claimed is False
    assert document.comparison_scope.timing_rule == "host-specific"
    assert portable_corpus.cases[0].id == smoke.cases[0].id
    assert validate_corpus_files(portable_manifest, portable_corpus) == []

    serialized = (path / "challenge.json").read_text(encoding="utf-8")
    readme = (path / "README.md").read_text(encoding="utf-8")
    assert str(tmp_path) not in serialized
    assert str(tmp_path) not in readme


def test_export_commercial_challenge_rejects_unknown_cases(tmp_path: Path) -> None:
    _, manifest = generate_smoke_corpus(
        tmp_path / "smoke", cases_per_family=1, include_technical=False, overwrite=True
    )

    try:
        export_commercial_challenge(
            corpus_manifest=manifest,
            output_directory=tmp_path / "challenge",
            case_ids=["missing-case"],
        )
    except ValueError as exc:
        assert "Unknown corpus case ids" in str(exc)
    else:
        raise AssertionError("unknown challenge case should fail")


def test_import_commercial_challenge_writes_a_replay_receipt(tmp_path: Path) -> None:
    smoke, manifest = generate_smoke_corpus(
        tmp_path / "smoke", cases_per_family=1, include_technical=False, overwrite=True
    )
    case = smoke.cases[0]
    challenge = export_commercial_challenge(
        corpus_manifest=manifest,
        output_directory=tmp_path / "challenge",
        case_ids=[case.id],
    )
    shutil.copy2(case.resolve_reference(manifest), challenge / "outputs" / f"{case.id}.png")

    metadata = CommercialImportMetadata(
        application="Topaz Gigapixel",
        application_version="9.0.1",
        model_name="Standard",
        preset="Recover v2 · detail 12",
        execution_mode="local",
        output_color_space="sRGB IEC61966-2.1",
        parameters={"minor_denoise": 4},
    )
    session, session_dir, receipt = import_commercial_challenge(
        challenge_directory=challenge,
        output_root=tmp_path / "benchmarks",
        metadata=metadata,
    )

    assert receipt.challenge_id
    assert receipt.metadata.execution_mode == "local"
    assert receipt.outputs[0].case_id == case.id
    assert receipt.outputs[0].width == case.reference_width
    assert receipt.outputs[0].height == case.reference_height
    assert session.parameters["commercial_preset"] == "Recover v2 · detail 12"
    assert session.model_session["commercial_execution_mode"] == "local"
    receipt_path = session_dir / "commercial-import-v1.json"
    assert receipt_path.is_file()
    serialized = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert serialized["outputs"][0]["sha256"] == receipt.outputs[0].sha256
    assert session.artifacts["commercial_import_receipt"] == receipt_path.name


def test_import_commercial_challenge_rejects_wrong_output_geometry(tmp_path: Path) -> None:
    smoke, manifest = generate_smoke_corpus(
        tmp_path / "smoke", cases_per_family=1, include_technical=False, overwrite=True
    )
    case = smoke.cases[0]
    challenge = export_commercial_challenge(
        corpus_manifest=manifest,
        output_directory=tmp_path / "challenge",
        case_ids=[case.id],
    )
    Image.new("RGB", (17, 19)).save(challenge / "outputs" / f"{case.id}.png")

    metadata = CommercialImportMetadata(
        application="Topaz Gigapixel",
        application_version="9.0.1",
        model_name="Standard",
        preset="Default",
        execution_mode="cloud",
        output_color_space="Display P3",
    )
    try:
        import_commercial_challenge(
            challenge_directory=challenge,
            output_root=tmp_path / "benchmarks",
            metadata=metadata,
        )
    except ValueError as exc:
        assert "geometry mismatch" in str(exc)
    else:
        raise AssertionError("a commercial output with wrong geometry should fail")


def test_import_commercial_challenge_rejects_ambiguous_outputs(tmp_path: Path) -> None:
    smoke, manifest = generate_smoke_corpus(
        tmp_path / "smoke", cases_per_family=1, include_technical=False, overwrite=True
    )
    case = smoke.cases[0]
    challenge = export_commercial_challenge(
        corpus_manifest=manifest,
        output_directory=tmp_path / "challenge",
        case_ids=[case.id],
    )
    reference = case.resolve_reference(manifest)
    shutil.copy2(reference, challenge / "outputs" / f"{case.id}.png")
    shutil.copy2(reference, challenge / "outputs" / f"{case.id}-output.png")
    metadata = CommercialImportMetadata(
        application="Topaz Gigapixel",
        application_version="9.0.1",
        model_name="Standard",
        preset="Default",
        execution_mode="local",
        output_color_space="sRGB",
    )

    try:
        import_commercial_challenge(
            challenge_directory=challenge,
            output_root=tmp_path / "benchmarks",
            metadata=metadata,
        )
    except ValueError as exc:
        assert "ambiguous commercial outputs" in str(exc)
    else:
        raise AssertionError("ambiguous commercial outputs should fail closed")
