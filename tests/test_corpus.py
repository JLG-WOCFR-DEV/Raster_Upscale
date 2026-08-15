import json
from pathlib import Path

import pytest

from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.corpus.repository import load_corpus, validate_corpus_files
from raster_upscale.corpus.schema import CorpusPathError
from raster_upscale.image.io import prepare_input


def test_smoke_corpus_is_deterministic_and_valid(tmp_path: Path) -> None:
    first, first_path = generate_smoke_corpus(
        tmp_path / "first",
        seed=1234,
        cases_per_family=1,
    )
    second, _ = generate_smoke_corpus(
        tmp_path / "second",
        seed=1234,
        cases_per_family=1,
    )

    assert len(first.cases) == 12
    assert [case.reference_sha256 for case in first.cases] == [
        case.reference_sha256 for case in second.cases
    ]
    assert [case.input_sha256 for case in first.cases] == [
        case.input_sha256 for case in second.cases
    ]
    assert validate_corpus_files(first_path, load_corpus(first_path)) == []
    assert (first_path.parent / "index.html").is_file()


def test_orientation_sentinel_normalises_to_expected_geometry(tmp_path: Path) -> None:
    manifest, manifest_path = generate_smoke_corpus(
        tmp_path / "corpus",
        seed=99,
        cases_per_family=1,
    )
    case = next(item for item in manifest.cases if item.id == "technical-orientation")
    assert (case.input_width, case.input_height) == (120, 160)

    prepared = prepare_input(case.resolve_input(manifest_path), tmp_path / "normalised.png")
    assert prepared.metadata.orientation_applied is True
    assert (prepared.metadata.width, prepared.metadata.height) == (160, 120)


def test_corpus_rejects_paths_escaping_root(tmp_path: Path) -> None:
    _, manifest_path = generate_smoke_corpus(
        tmp_path / "corpus",
        seed=11,
        cases_per_family=1,
        include_technical=False,
    )
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    payload["cases"][0]["input_path"] = "../secret.png"
    (tmp_path / "secret.png").write_bytes(b"not a corpus file")
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")
    manifest = load_corpus(manifest_path)

    with pytest.raises(CorpusPathError, match="relative|escapes|corpus root"):
        manifest.cases[0].resolve_input(manifest_path)

    errors = validate_corpus_files(manifest_path, manifest)
    assert any("input" in error and ("relative" in error or "escapes" in error) for error in errors)


def test_corpus_rejects_absolute_artifact_paths(tmp_path: Path) -> None:
    _, manifest_path = generate_smoke_corpus(
        tmp_path / "corpus-abs",
        seed=12,
        cases_per_family=1,
        include_technical=False,
    )
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    absolute = str((tmp_path / "outside.png").resolve())
    payload["cases"][0]["reference_path"] = absolute
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")
    manifest = load_corpus(manifest_path)

    with pytest.raises(CorpusPathError):
        manifest.cases[0].resolve_reference(manifest_path)


def test_corpus_reads_legacy_windows_artifact_paths_portably(tmp_path: Path) -> None:
    _, manifest_path = generate_smoke_corpus(
        tmp_path / "corpus-windows-paths",
        seed=13,
        cases_per_family=1,
        include_technical=False,
    )
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_input = manifest_path.parent / payload["cases"][0]["input_path"]
    expected_reference = manifest_path.parent / payload["cases"][0]["reference_path"]
    payload["cases"][0]["input_path"] = payload["cases"][0]["input_path"].replace(
        "/", "\\"
    )
    payload["cases"][0]["reference_path"] = payload["cases"][0][
        "reference_path"
    ].replace("/", "\\")
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")

    manifest = load_corpus(manifest_path)

    assert "\\" not in manifest.cases[0].input_path
    assert "\\" not in manifest.cases[0].reference_path
    assert manifest.cases[0].resolve_input(manifest_path) == expected_input.resolve()
    assert manifest.cases[0].resolve_reference(manifest_path) == expected_reference.resolve()
