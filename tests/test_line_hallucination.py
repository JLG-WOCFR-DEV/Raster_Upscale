from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from raster_upscale.hallucination.evaluate import evaluate_line_hallucination
from raster_upscale.hallucination.lines import write_line_chart
from raster_upscale.hallucination.schema import LineHallucinationEvaluation
from raster_upscale.image.io import inspect_image
from raster_upscale.runs.orchestrator import RunOrchestrator


def test_line_charts_are_hash_stable(tmp_path: Path) -> None:
    first = write_line_chart(tmp_path / "a")
    second = write_line_chart(tmp_path / "b")
    assert first.path.read_bytes() == second.path.read_bytes()
    assert first.mask_path.read_bytes() == second.mask_path.read_bytes()
    assert inspect_image(first.path).sha256 == inspect_image(second.path).sha256
    assert {line.line_id for line in first.lines} == {"horizontal", "vertical", "diagonal"}


def test_metric_separates_far_field_break_and_corridor(tmp_path: Path) -> None:
    chart = write_line_chart(tmp_path / "chart")
    scale = 2
    source = np.asarray(Image.open(chart.path).convert("L"))
    nearest = np.kron(source, np.ones((scale, scale), dtype=np.uint8))

    clean = evaluate_line_hallucination(
        _write_rgb(tmp_path / "clean.png", nearest),
        chart,
        scale=scale,
    )
    assert clean.far_field_addition_fraction == 0
    assert clean.stroke_break_fraction == 0
    assert clean.corridor_addition_fraction == 0
    assert clean.stroke_bead_fraction == 0
    assert clean.junction_halo_fraction == 0
    assert all(line.stroke_break_fraction == 0 for line in clean.lines)

    added = nearest.copy()
    added[4:10, 4:10] = 255
    added_report = evaluate_line_hallucination(
        _write_rgb(tmp_path / "added.png", added),
        chart,
        scale=scale,
    )
    assert added_report.far_field_addition_fraction > 0
    assert added_report.stroke_break_fraction == 0

    broken = nearest.copy()
    horizontal = next(line for line in chart.lines if line.line_id == "horizontal")
    mid_x = (horizontal.x0 + horizontal.x1) // 2
    broken[
        horizontal.y0 * scale : (horizontal.y0 + 1) * scale,
        (mid_x - 4) * scale : (mid_x + 4) * scale,
    ] = 0
    broken_report = evaluate_line_hallucination(
        _write_rgb(tmp_path / "broken.png", broken),
        chart,
        scale=scale,
    )
    assert broken_report.stroke_break_fraction > 0
    assert broken_report.far_field_addition_fraction == 0
    by_id = {line.line_id: line for line in broken_report.lines}
    assert by_id["horizontal"].stroke_break_fraction > 0
    assert by_id["vertical"].stroke_break_fraction == 0

    beside = nearest.copy()
    beside[horizontal.y0 * scale + 3, mid_x * scale] = 255
    beside_report = evaluate_line_hallucination(
        _write_rgb(tmp_path / "beside.png", beside),
        chart,
        scale=scale,
    )
    assert beside_report.corridor_addition_fraction > 0
    assert beside_report.far_field_addition_fraction == 0
    assert beside_report.stroke_break_fraction == 0

    beaded = nearest.copy()
    dip_x0 = horizontal.x1 - 24
    dip_x1 = horizontal.x1 - 8
    beaded[
        horizontal.y0 * scale : (horizontal.y0 + 1) * scale,
        dip_x0 * scale : dip_x1 * scale,
    ] = 80
    beaded_report = evaluate_line_hallucination(
        _write_rgb(tmp_path / "beaded.png", beaded),
        chart,
        scale=scale,
    )
    assert beaded_report.stroke_bead_fraction is not None
    assert beaded_report.stroke_bead_fraction > 0
    assert beaded_report.stroke_break_fraction == 0
    by_id = {line.line_id: line for line in beaded_report.lines}
    assert by_id["horizontal"].stroke_bead_fraction is not None
    assert by_id["horizontal"].stroke_bead_fraction > 0
    assert by_id["vertical"].stroke_bead_fraction == 0

    vertical = next(line for line in chart.lines if line.line_id == "vertical")
    halo = nearest.copy()
    center_y = horizontal.y0 * scale + scale // 2
    center_x = vertical.x0 * scale + scale // 2
    rows, cols = np.ogrid[: halo.shape[0], : halo.shape[1]]
    disk = (rows - center_y) ** 2 + (cols - center_x) ** 2 <= 6**2
    halo[disk] = np.maximum(halo[disk], 80)
    halo_report = evaluate_line_hallucination(
        _write_rgb(tmp_path / "halo.png", halo),
        chart,
        scale=scale,
    )
    assert halo_report.junction_halo_fraction is not None
    assert halo_report.junction_halo_fraction > 0
    assert halo_report.far_field_addition_fraction == 0
    assert halo_report.stroke_break_fraction == 0


def test_lanczos_does_not_break_or_invent_far_field_ink(tmp_path: Path) -> None:
    chart = write_line_chart(tmp_path / "chart")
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
    report = evaluate_line_hallucination(
        run_directory / record.artifacts["output"],
        chart,
        scale=2,
    )
    assert report.far_field_addition_fraction == 0
    assert report.stroke_break_fraction == 0
    assert report.stroke_bead_fraction == 0
    assert report.qualification_status == "exploratory"
    assert report.schema_version == 2
    assert report.protocol == "line-addition-break-v2"
    assert report.corridor_addition_fraction > 0


def test_legacy_line_evaluation_migrates_without_inventing_beads() -> None:
    payload = {
        "schema_version": 1,
        "created_at": "2026-08-13T00:00:00Z",
        "scale": 2,
        "ink_threshold": 32,
        "margin_px": 3,
        "far_field_addition_fraction": 0.0,
        "stroke_break_fraction": 0.0,
        "corridor_addition_fraction": 0.1,
        "lines": [
            {
                "line_id": "horizontal",
                "kind": "axis",
                "stroke_break_fraction": 0.0,
                "corridor_addition_fraction": 0.1,
            }
        ],
        "limitations": ["v1"],
    }
    record = LineHallucinationEvaluation.model_validate(payload)
    assert record.schema_version == 2
    assert record.stroke_bead_fraction is None
    assert record.junction_halo_fraction is None
    assert record.protocol == "line-addition-break-v1"


def test_future_line_evaluation_version_fails_closed() -> None:
    with pytest.raises(ValueError, match="newer than supported"):
        LineHallucinationEvaluation.model_validate({"schema_version": 999})


def _write_rgb(path: Path, luma: np.ndarray) -> Path:
    Image.fromarray(luma, mode="L").convert("RGB").save(path)
    return path
