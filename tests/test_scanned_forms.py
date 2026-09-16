"""FUNSD scanned-forms corpus import (offline fixture)."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw

from raster_upscale.corpus.repository import load_corpus, validate_corpus_files
from raster_upscale.corpus.scanned_forms import generate_scanned_forms_corpus


def _fake_funsd(root: Path, n: int = 3) -> Path:
    images = root / "dataset" / "training_data" / "images"
    anns = root / "dataset" / "training_data" / "annotations"
    images.mkdir(parents=True)
    anns.mkdir(parents=True)
    for i in range(n):
        stem = f"page{i:04d}"
        im = Image.new("RGB", (400, 500), (245, 245, 245))
        draw = ImageDraw.Draw(im)
        draw.text((20, 30), f"FORM {i} Invoice total 12.50 EUR", fill=(0, 0, 0))
        draw.rectangle((20, 80, 350, 200), outline=(0, 0, 0))
        im.save(images / f"{stem}.png")
        (anns / f"{stem}.json").write_text(
            json.dumps(
                {
                    "form": [
                        {
                            "box": [20, 30, 300, 50],
                            "text": f"FORM {i}",
                            "label": "header",
                            "words": [],
                            "linking": [],
                            "id": 0,
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
    return root


def test_generate_scanned_forms(tmp_path: Path) -> None:
    funsd = _fake_funsd(tmp_path / "funsd")
    out = tmp_path / "corpus"
    manifest, path, provenance = generate_scanned_forms_corpus(
        out,
        funsd_root=funsd,
        limit=2,
        scales=(2, 4),
        jpeg_qualities=(50,),
        overwrite=True,
    )
    # 2 pages × 2 scales × 1 jpeg
    assert len(manifest.cases) == 4
    assert (out / "PROVENANCE.json").is_file()
    assert (out / "LICENSE_NOTE.txt").is_file()
    assert provenance["pages_selected"] == 2
    errors = validate_corpus_files(path, load_corpus(path))
    assert errors == []
    assert all(c.id.startswith("funsd-") for c in manifest.cases)
    assert all(
        any(roi.id == "word-funsd" for roi in case.rois) for case in manifest.cases
    )
