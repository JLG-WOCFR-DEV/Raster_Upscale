from __future__ import annotations

import json
from pathlib import Path

from raster_upscale.metrics.seam_charts import (
    output_tile_boundaries,
    seam_calibration_specs,
    write_seam_chart,
    write_seam_charts,
)
from raster_upscale.metrics.seam_study import (
    SeamCalibrationStudy,
    run_seam_calibration_study,
)
from raster_upscale.metrics.seams import compute_seam_metrics
from raster_upscale.tiling.grid import plan_context_tiles


def test_absent_and_crossing_edge_are_silent_on_reference_residual(tmp_path: Path) -> None:
    charts = {chart.spec.case_id: chart for chart in write_seam_charts(tmp_path)}
    for case_id in ("cal-absent-v", "cal-crossing-edge-v"):
        metrics, _ = compute_seam_metrics(
            charts[case_id].output_path,
            vertical_boundaries=charts[case_id].vertical_boundaries,
            reference_path=charts[case_id].reference_path,
        )
        assert metrics["seam_max_boundary_mean_excess_luma"] == 0
        assert metrics["seam_max_suspicious_fraction"] == 0


def test_injected_amplitude_increases_calibration_response(tmp_path: Path) -> None:
    study = run_seam_calibration_study(tmp_path)
    response = {
        int(amplitude): excess
        for amplitude, excess in study.calibration_injected_mean_excess_by_amplitude.items()
    }
    assert response[6] < response[12] < response[24]
    assert response[6] > 0


def test_declared_boundary_miss_reduces_injected_excess(tmp_path: Path) -> None:
    charts = {chart.spec.case_id: chart for chart in write_seam_charts(tmp_path)}
    on_boundary = charts["cal-injected-a12-o0"]
    offset = charts["cal-injected-a12-op3"]
    on_metrics, _ = compute_seam_metrics(
        on_boundary.output_path,
        vertical_boundaries=on_boundary.vertical_boundaries,
        reference_path=on_boundary.reference_path,
    )
    off_metrics, _ = compute_seam_metrics(
        offset.output_path,
        vertical_boundaries=offset.vertical_boundaries,
        reference_path=offset.reference_path,
    )
    assert (
        off_metrics["seam_max_boundary_mean_excess_luma"]
        < on_metrics["seam_max_boundary_mean_excess_luma"]
    )


def test_scale_and_tile_size_change_declared_boundaries() -> None:
    x2 = output_tile_boundaries(
        source_width=64,
        source_height=32,
        tile_size=32,
        overlap=8,
        scale=2,
    )
    x4 = output_tile_boundaries(
        source_width=64,
        source_height=32,
        tile_size=32,
        overlap=8,
        scale=4,
    )
    finer = output_tile_boundaries(
        source_width=64,
        source_height=32,
        tile_size=16,
        overlap=4,
        scale=2,
    )
    assert x2[0]
    assert tuple(value * 2 for value in x2[0]) == x4[0]
    assert finer[0] != x2[0]

    overlap_8 = plan_context_tiles(64, 32, tile_size=32, overlap=8)
    overlap_4 = plan_context_tiles(64, 32, tile_size=32, overlap=4)
    assert {tile.core_left for tile in overlap_8} == {tile.core_left for tile in overlap_4}
    assert any(
        left.source_read_box() != right.source_read_box()
        for left, right in zip(overlap_8, overlap_4, strict=True)
    )


def test_study_keeps_holdout_out_of_threshold_selection(tmp_path: Path) -> None:
    run_seam_calibration_study(tmp_path)
    payload = json.loads((tmp_path / "seam-calibration-study.json").read_text(encoding="utf-8"))
    loaded = SeamCalibrationStudy.model_validate(payload)
    assert loaded.holdout_used_for_threshold is False
    assert loaded.selected_threshold is None
    assert loaded.decision_status == "not-a-gate"
    assert loaded.deterministic_claim == "not-claimed"
    assert "status" not in payload or payload.get("qualification_status") == "exploratory"
    assert all(
        key not in payload
        for key in ("pass", "fail", "passed", "failed", "badge")
    )
    holdout_ids = {item.case_id for item in loaded.cases if item.split == "holdout"}
    assert holdout_ids == set(loaded.holdout_case_ids)
    assert holdout_ids.isdisjoint(loaded.calibration_case_ids)
    assert all(item.bit_exact_replay for item in loaded.cases)


def test_external_observation_cannot_become_a_threshold_source(tmp_path: Path) -> None:
    from raster_upscale.metrics.seam_study import observe_external_seams

    charts = {chart.spec.case_id: chart for chart in write_seam_charts(tmp_path)}
    chart = charts["hold-injected-a16-o0"]
    observation = observe_external_seams(
        output_path=chart.output_path,
        reference_path=chart.reference_path,
        vertical_boundaries=chart.vertical_boundaries,
        source_label="holdout-replay-as-external",
    )
    assert observation["used_for_threshold"] is False
    assert observation["role"] == "external-observation"
    assert observation["metrics"]["seam_max_boundary_mean_excess_luma"] > 0


def test_write_seam_chart_is_hash_stable(tmp_path: Path) -> None:
    first = write_seam_charts(tmp_path / "a")
    second = write_seam_charts(tmp_path / "b")
    assert [chart.output_sha256 for chart in first] == [chart.output_sha256 for chart in second]
    assert [chart.reference_sha256 for chart in first] == [
        chart.reference_sha256 for chart in second
    ]


def test_single_chart_sidecar_records_protocol(tmp_path: Path) -> None:
    chart = write_seam_chart(tmp_path, seam_calibration_specs()[0])
    sidecar = json.loads(chart.sidecar_path.read_text(encoding="utf-8"))
    assert sidecar["protocol"] == "seam-calibration-v1"
    assert sidecar["split"] == "calibration"
