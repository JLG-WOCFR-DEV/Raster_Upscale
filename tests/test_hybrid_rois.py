from __future__ import annotations

from pathlib import Path

from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.corpus.hybrid_rois import (
    REQUIRED_ROLE_IDS,
    load_hybrid_roi_catalog,
    s6_glyph_rois,
    s6_line_rois,
    word_roi_from_entities,
)
from raster_upscale.hallucination.chart import write_glyph_chart
from raster_upscale.hallucination.lines import write_line_chart


def test_a05_catalog_names_required_rois_without_a_ranking() -> None:
    catalog = load_hybrid_roi_catalog()
    assert catalog.recommendation_status == "not-evaluated"
    assert catalog.candidates_added == []
    assert set(catalog.splits) == {"synthetic", "real"}
    assert catalog.scales == [2, 4]
    assert catalog.jpeg.funsd_xfund == [50]
    assert {role.id for role in catalog.roles} == set(REQUIRED_ROLE_IDS)
    assert "ranking" not in type(catalog).model_fields
    assert "score" not in type(catalog).model_fields
    assert "recommend" not in type(catalog).model_fields


def test_smoke_portrait_and_illustration_carry_named_hybrid_rois(tmp_path: Path) -> None:
    manifest, _ = generate_smoke_corpus(
        tmp_path / "corpus",
        seed=1234,
        cases_per_family=1,
        include_technical=False,
    )
    portrait = next(case for case in manifest.cases if case.family == "portrait")
    illustration = next(case for case in manifest.cases if case.family == "illustration")
    assert {roi.id for roi in portrait.rois} >= {"detail-a", "lashes", "hair-part", "skin-control"}
    assert {roi.id for roi in illustration.rois} >= {"detail-a", "logo-flat"}
    for case in (portrait, illustration):
        for roi in case.rois:
            assert roi.x + roi.width <= case.reference_width
            assert roi.y + roi.height <= case.reference_height


def test_s6_chart_rois_cover_counterpunch_digit_and_axis_line(tmp_path: Path) -> None:
    glyphs = s6_glyph_rois(write_glyph_chart(tmp_path / "glyphs"))
    lines = s6_line_rois(write_line_chart(tmp_path / "lines"))
    assert "glyph-s6-8" in {roi.id for roi in glyphs}
    assert "line-s6-horizontal" in {roi.id for roi in lines}


def test_word_roi_picks_the_first_real_alphanumeric_box() -> None:
    roi = word_roi_from_entities(
        [
            {"text": "###", "box": [0, 0, 40, 20]},
            {
                "text": "header",
                "box": [0, 0, 900, 20],
                "words": [{"text": "Total", "box": [24, 40, 88, 60]}],
            },
        ],
        image_width=400,
        image_height=500,
        roi_id="word-funsd",
        label="Mot réel FUNSD",
    )
    assert roi is not None
    assert roi.id == "word-funsd"
    assert (roi.x, roi.y, roi.width, roi.height) == (24, 40, 64, 20)
