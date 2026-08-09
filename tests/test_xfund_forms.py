from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image

from raster_upscale.corpus.xfund_forms import generate_xfund_fr_corpus


def _write_annotations(path: Path, documents: list[dict]) -> Path:
    path.write_text(json.dumps({"documents": documents}), encoding="utf-8")
    return path


def test_generate_xfund_fr_corpus_builds_cases_annotations_and_provenance(
    tmp_path: Path,
) -> None:
    images = tmp_path / "images"
    nested = images / "nested"
    nested.mkdir(parents=True)
    Image.new("RGB", (96, 72), (220, 210, 190)).save(nested / "page.jpg")
    annotations = _write_annotations(
        tmp_path / "fr.val.json",
        [
            {
                "id": "form-01",
                "img": {"fname": "nested/page.jpg"},
                "document": [{"text": "Nom"}, {"text": " Jérôme "}, {"text": ""}],
            },
            {
                "id": "missing-page",
                "img": {"fname": "missing.jpg"},
                "document": [{"text": "ignored"}],
            },
        ],
    )
    output = tmp_path / "corpus"

    manifest, manifest_path, provenance = generate_xfund_fr_corpus(
        output,
        images_dir=images,
        annotations_json=annotations,
        limit=2,
        scales=(2,),
        jpeg_qualities=(50, 70),
        seed=10,
    )

    assert manifest_path == output / "corpus.json"
    assert len(manifest.cases) == 2
    assert [case.seed for case in manifest.cases] == [10, 113]
    assert provenance["pages_selected"] == 2
    assert provenance["cases"] == 2
    assert provenance["inventory"][0]["annotation_text_preview"] == "Nom Jérôme"
    assert (output / "source-annotations" / "form-01.json").is_file()
    assert (output / "index.html").is_file()
    assert (output / "PROVENANCE.json").is_file()
    assert (output / "LICENSE_NOTE.txt").is_file()
    for case in manifest.cases:
        assert case.resolve_reference(manifest_path).is_file()
        assert case.resolve_input(manifest_path).is_file()
        assert all(roi.x + roi.width <= case.reference_width for roi in case.rois)
        assert all(roi.y + roi.height <= case.reference_height for roi in case.rois)

    with pytest.raises(FileExistsError, match="use --overwrite"):
        generate_xfund_fr_corpus(
            output,
            images_dir=images,
            annotations_json=annotations,
            scales=(2,),
            jpeg_qualities=(50,),
        )


def test_generate_xfund_fr_corpus_caps_large_pages_and_overwrites(tmp_path: Path) -> None:
    images = tmp_path / "images"
    images.mkdir()
    Image.new("RGB", (1701, 120), (100, 110, 120)).save(images / "wide.png")
    annotations = _write_annotations(
        tmp_path / "fr.val.json",
        [{"id": "wide", "img": {"fname": "wide.png"}, "document": []}],
    )
    output = tmp_path / "corpus"
    output.mkdir()
    (output / "stale.txt").write_text("stale", encoding="utf-8")

    manifest, _, _ = generate_xfund_fr_corpus(
        output,
        images_dir=images,
        annotations_json=annotations,
        limit=1,
        scales=(2,),
        jpeg_qualities=(50,),
        overwrite=True,
    )

    assert max(manifest.cases[0].reference_width, manifest.cases[0].reference_height) == 1600
    assert not (output / "stale.txt").exists()


def test_generate_xfund_fr_corpus_rejects_empty_or_unmapped_documents(
    tmp_path: Path,
) -> None:
    images = tmp_path / "images"
    images.mkdir()
    empty = _write_annotations(tmp_path / "empty.json", [])
    with pytest.raises(ValueError, match="No documents"):
        generate_xfund_fr_corpus(
            tmp_path / "empty-output",
            images_dir=images,
            annotations_json=empty,
        )

    missing = _write_annotations(
        tmp_path / "missing.json",
        [{"id": "missing", "img": {"fname": "missing.png"}, "document": []}],
    )
    with pytest.raises(RuntimeError, match="No XFUND cases"):
        generate_xfund_fr_corpus(
            tmp_path / "missing-output",
            images_dir=images,
            annotations_json=missing,
        )
