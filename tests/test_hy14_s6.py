from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from raster_upscale.campaign.hy14_s6 import (
    HY14_COUNTER_CHARACTERS,
    HY14_SEEDS,
    Hy14Decision,
    decide_hy14,
    hy14_protocol_gate,
    write_hy14_counter_chart,
    write_hy14_fr_digit_chart,
    write_hy14_latin_chart,
)
from raster_upscale.hallucination.chart import DIGIT_BITMAPS, write_glyph_chart
from raster_upscale.hallucination.evaluate import evaluate_glyph_hallucination
from raster_upscale.runs.orchestrator import RunOrchestrator


def test_declared_seeds_are_eleven_and_not_a_best_of_n() -> None:
    gate = hy14_protocol_gate()
    assert tuple(range(2026091410, 2026091421)) == HY14_SEEDS
    assert len(HY14_SEEDS) == 11
    assert len(set(HY14_SEEDS)) == 11
    assert HY14_SEEDS != (0, 1, 2, 3, 4)
    assert gate["best_of_n"] is False
    assert gate["product_pass_fail"] is False
    assert gate["s6_closed"] is False
    assert gate["inference_in_this_lot"] is False
    assert gate["latin_v1_unchanged"] is True
    assert gate["hy10_cnn_admitted"] == []
    assert [chart["id"] for chart in gate["charts"]] == [
        "s6-latin-v1",
        "s6-counters-806",
        "s6-fr-digits",
    ]


def test_latin_v1_bytes_are_unchanged_by_hy14_layout(tmp_path: Path) -> None:
    v1 = write_glyph_chart(tmp_path / "v1")
    hy14 = write_hy14_latin_chart(tmp_path / "hy14")
    assert v1.path.read_bytes() == hy14.path.read_bytes()
    assert v1.mask_path.read_bytes() == hy14.mask_path.read_bytes()


def test_french_one_and_seven_differ_from_latin_bitmaps(tmp_path: Path) -> None:
    latin = write_hy14_latin_chart(tmp_path / "latin")
    french = write_hy14_fr_digit_chart(tmp_path / "fr")
    assert {box.glyph_id for box in french.glyphs} == {"fr-1", "fr-7"}
    assert DIGIT_BITMAPS["1"] != ("00100", "01100", "10100", "00100", "00100", "00100", "01110")
    assert DIGIT_BITMAPS["7"] != ("11111", "00001", "00010", "01110", "00100", "01000", "10000")
    assert french.path.read_bytes() != latin.path.read_bytes()


def test_counter_chart_isolates_eight_zero_six_at_larger_cells(tmp_path: Path) -> None:
    chart = write_hy14_counter_chart(tmp_path / "counters")
    assert tuple(box.character for box in chart.glyphs) == HY14_COUNTER_CHARACTERS
    assert chart.glyphs[0].width == 5 * 12
    assert chart.glyphs[0].height == 7 * 12


def test_lanczos_table_on_hy14_charts_is_reproducible_and_not_a_pass(tmp_path: Path) -> None:
    reports = {}
    for name, writer in (
        ("s6-latin-v1", write_hy14_latin_chart),
        ("s6-counters-806", write_hy14_counter_chart),
        ("s6-fr-digits", write_hy14_fr_digit_chart),
    ):
        chart = writer(tmp_path / name / "chart")
        record, run_directory = RunOrchestrator().run(
            model_id="lanczos",
            source_path=chart.path,
            output_root=tmp_path / name / "runs",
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
        reports[name] = report
        assert report.qualification_status == "exploratory"
        assert report.far_field_addition_fraction == 0
        assert report.stroke_deletion_fraction == 0
        assert report.counter_fill_fraction == 0
        assert "best-of-n" in " ".join(report.limitations)

    decision = decide_hy14(lanczos_table=True, seedvr2_measured=False)
    assert decision.outcome == "tableau-reproductible"
    assert decision.s6_closed is False
    assert decision.product_pass_fail is False
    assert decision.hy10_cnn_admitted is False
    assert "seedvr2-declared-seeds" in decision.missing_cells
    assert reports["s6-counters-806"].glyphs[0].character == "8"
    assert reports["s6-fr-digits"].glyphs[0].character == "1"


def test_hy14_cannot_close_s6_or_admit_a_cnn() -> None:
    closed = decide_hy14(lanczos_table=True, seedvr2_measured=False).model_dump()
    closed["s6_closed"] = True
    with pytest.raises(ValidationError):
        Hy14Decision.model_validate(closed)
    payload = decide_hy14(lanczos_table=True, seedvr2_measured=False).model_dump()
    payload["hy10_cnn_admitted"] = True
    with pytest.raises(ValidationError):
        Hy14Decision.model_validate(payload)
    payload = decide_hy14(lanczos_table=False, seedvr2_measured=False).model_dump()
    assert payload["outcome"] == "preuves-insuffisantes"
