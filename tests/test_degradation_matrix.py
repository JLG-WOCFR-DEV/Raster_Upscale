"""Degradation matrix corpus generator."""

from __future__ import annotations

from pathlib import Path

from raster_upscale.corpus.degradation_matrix import generate_degradation_matrix_corpus
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.corpus.repository import load_corpus, validate_corpus_files


def test_generate_degradation_matrix(tmp_path: Path) -> None:
    smoke_dir = tmp_path / "smoke"
    generate_smoke_corpus(smoke_dir, cases_per_family=2, include_technical=False, overwrite=True)
    source = smoke_dir / "corpus.json"
    out = tmp_path / "matrix"
    manifest, path = generate_degradation_matrix_corpus(
        out,
        source_corpus=source,
        source_case_ids=("text-ui-document-01", "portrait-01"),
        scales=(2, 4),
        jpeg_qualities=(50, 70),
        overwrite=True,
    )
    assert path.is_file()
    # 2 sources × 2 scales × 2 jpeg = 8
    assert len(manifest.cases) == 8
    assert all(c.id.count("-s") == 1 for c in manifest.cases)
    errors = validate_corpus_files(path, load_corpus(path))
    assert errors == []
    # scale-2 inputs larger than scale-4
    s2 = next(c for c in manifest.cases if "-s2-" in c.id)
    s4 = next(c for c in manifest.cases if c.id.startswith(s2.id.split("-s")[0]) and "-s4-" in c.id)
    assert s2.input_width > s4.input_width
    assert s2.expected_scale == 2.0
    assert s4.expected_scale == 4.0
