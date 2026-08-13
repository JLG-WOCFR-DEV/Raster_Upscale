from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from raster_upscale.hallucination.chart import CELL_PX, write_glyph_chart
from raster_upscale.hallucination.evaluate import (
    evaluate_glyph_hallucination,
    summarize_glyph_seed_study,
)
from raster_upscale.hallucination.schema import (
    GlyphHallucinationEvaluation,
    GlyphHallucinationSeedStudy,
)
from raster_upscale.image.io import inspect_image
from raster_upscale.runs.orchestrator import RunOrchestrator


def test_glyph_charts_are_hash_stable(tmp_path: Path) -> None:
    first = write_glyph_chart(tmp_path / "a")
    second = write_glyph_chart(tmp_path / "b")
    assert first.path.read_bytes() == second.path.read_bytes()
    assert first.mask_path.read_bytes() == second.mask_path.read_bytes()
    assert inspect_image(first.path).sha256 == inspect_image(second.path).sha256
    assert {box.character for box in first.glyphs} == set("0123456789")


def test_metric_separates_addition_from_deletion(tmp_path: Path) -> None:
    chart = write_glyph_chart(tmp_path / "chart")
    scale = 2
    source = np.asarray(Image.open(chart.path).convert("L"))
    nearest = np.kron(source, np.ones((scale, scale), dtype=np.uint8))
    added = nearest.copy()
    added[4:10, 4:10] = 255
    deleted = nearest.copy()
    cy = chart.glyphs[0].y * scale
    cx = (chart.glyphs[0].x + CELL_PX) * scale
    deleted[cy : cy + CELL_PX * scale, cx : cx + CELL_PX * scale] = 0

    added_path = tmp_path / "added.png"
    deleted_path = tmp_path / "deleted.png"
    Image.fromarray(added, mode="L").convert("RGB").save(added_path)
    Image.fromarray(deleted, mode="L").convert("RGB").save(deleted_path)

    added_report = evaluate_glyph_hallucination(added_path, chart, scale=scale)
    deleted_report = evaluate_glyph_hallucination(deleted_path, chart, scale=scale)
    clean = evaluate_glyph_hallucination(_write_rgb(tmp_path / "clean.png", nearest), chart, scale=scale)

    assert clean.far_field_addition_fraction == 0
    assert clean.stroke_deletion_fraction == 0
    assert clean.counter_fill_fraction == 0
    assert added_report.far_field_addition_fraction > 0
    assert added_report.stroke_deletion_fraction == 0
    assert deleted_report.stroke_deletion_fraction > 0
    assert deleted_report.far_field_addition_fraction == 0

    filled = nearest.copy()
    zero = next(box for box in chart.glyphs if box.character == "0")
    cy = (zero.y + zero.height // 2) * scale
    cx = (zero.x + zero.width // 2) * scale
    filled[cy - 2 : cy + 2, cx - 2 : cx + 2] = 255
    filled_report = evaluate_glyph_hallucination(
        _write_rgb(tmp_path / "filled.png", filled),
        chart,
        scale=scale,
    )
    assert filled_report.counter_fill_fraction is not None
    assert filled_report.counter_fill_fraction > 0
    assert filled_report.far_field_addition_fraction == 0


def test_lanczos_does_not_invent_far_field_ink(tmp_path: Path) -> None:
    chart = write_glyph_chart(tmp_path / "chart")
    record, run_directory = RunOrchestrator().run(
        model_id="lanczos",
        source_path=chart.path,
        output_root=tmp_path / "runs",
        scale=2.0,
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=0,
        parameters={},
        generate_report=False,
    )
    assert record.output is not None
    report = evaluate_glyph_hallucination(
        run_directory / record.artifacts["output"],
        chart,
        scale=2,
    )
    assert report.far_field_addition_fraction == 0
    assert report.stroke_deletion_fraction == 0
    assert report.counter_fill_fraction == 0
    assert report.qualification_status == "exploratory"
    assert report.schema_version == 2


def test_legacy_glyph_evaluation_migrates_without_inventing_counter_fill() -> None:
    payload = {
        "schema_version": 1,
        "created_at": "2026-08-13T00:00:00Z",
        "scale": 2,
        "ink_threshold": 32,
        "margin_px": 3,
        "far_field_addition_fraction": 0.0,
        "stroke_deletion_fraction": 0.0,
        "near_field_addition_fraction": 0.1,
        "glyphs": [
            {
                "glyph_id": "digit-0",
                "character": "0",
                "x": 0,
                "y": 0,
                "width": 8,
                "height": 8,
                "stroke_deletion_fraction": 0.0,
                "near_field_addition_fraction": 0.0,
            }
        ],
        "limitations": ["v1"],
    }
    record = GlyphHallucinationEvaluation.model_validate(payload)
    assert record.schema_version == 2
    assert record.counter_fill_fraction is None
    assert record.protocol == "glyph-addition-deletion-v1"


def test_seed_study_records_positive_rate_without_ranking(tmp_path: Path) -> None:
    chart = write_glyph_chart(tmp_path / "chart")
    source = np.asarray(Image.open(chart.path).convert("L"))
    nearest = np.kron(source, np.ones((2, 2), dtype=np.uint8))
    clean_path = _write_rgb(tmp_path / "s0.png", nearest)
    added = nearest.copy()
    added[4:10, 4:10] = 255
    added_path = _write_rgb(tmp_path / "s1.png", added)
    clean = evaluate_glyph_hallucination(clean_path, chart, scale=2)
    added_report = evaluate_glyph_hallucination(added_path, chart, scale=2)
    clean_json = tmp_path / "s0.json"
    added_json = tmp_path / "s1.json"
    clean_json.write_text(clean.model_dump_json(), encoding="utf-8")
    added_json.write_text(added_report.model_dump_json(), encoding="utf-8")
    study = summarize_glyph_seed_study(
        [(0, clean_json, clean), (1, added_json, added_report)],
        engine="fixture",
        scale=2,
    )
    assert study.far_field_positive_rate == 0.5
    assert study.far_field_max == added_report.far_field_addition_fraction
    assert "winner" not in study.model_dump(mode="json")


def test_future_glyph_evaluation_version_fails_closed() -> None:
    with pytest.raises(ValueError, match="newer than supported"):
        GlyphHallucinationEvaluation.model_validate({"schema_version": 999})
    with pytest.raises(ValueError, match="newer than supported"):
        GlyphHallucinationSeedStudy.model_validate({"schema_version": 999})


def _write_rgb(path: Path, luma: np.ndarray) -> Path:
    Image.fromarray(luma, mode="L").convert("RGB").save(path)
    return path
