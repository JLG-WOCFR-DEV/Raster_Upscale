from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image, ImageCms, ImageDraw

from raster_upscale.postprocess.diagnostics import load_postprocess_diagnostics
from raster_upscale.postprocess.schema import (
    DiagnosticAvailability,
    DiagnosticCategory,
    PostprocessDiagnosticRecord,
)
from raster_upscale.runs.orchestrator import RunOrchestrator


def _source(path: Path) -> None:
    image = Image.new("RGBA", (64, 48), (0, 32, 255, 180))
    draw = ImageDraw.Draw(image)
    draw.rectangle((8, 8, 40, 35), fill=(210, 40, 60, 255))
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    image.save(path, icc_profile=profile)


def test_run_records_reference_free_diagnostics_without_verdict(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    _source(source)
    record, run_directory = RunOrchestrator().run(
        model_id="lanczos",
        source_path=source,
        output_root=tmp_path / "runs",
        scale=2,
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=4,
        parameters={},
    )

    diagnostics = load_postprocess_diagnostics(run_directory, record)
    assert diagnostics is not None
    assert diagnostics.scope == "reference-free"
    assert diagnostics.input_sha256 == record.input["normalized"]["sha256"]
    assert diagnostics.output_sha256 == record.output["sha256"]
    assert diagnostics.metric_values["redgrad_input_mae_rgb"] >= 0
    assert record.quality_metrics["redgrad_input_mae_rgb"] >= 0
    assert {signal.category for signal in diagnostics.signals} == set(DiagnosticCategory)

    by_id = {signal.signal_id: signal for signal in diagnostics.signals}
    assert by_id["geometry_dimensions"].evidence["width_delta"] == 0
    assert by_id["alpha_preservation"].value is True
    assert by_id["icc_preservation"].value is True
    assert by_id["clipping_total_delta_from_input"].calibration.value == "uncalibrated"
    assert by_id["source_seam_analysis"].availability is DiagnosticAvailability.NOT_APPLICABLE

    payload = diagnostics.model_dump(mode="json")
    serialized = json.dumps(payload)
    for forbidden in ('"verdict"', '"passed"', '"failed"', '"overall_score"'):
        assert forbidden not in serialized
    report = (run_directory / record.artifacts["report"]).read_text(encoding="utf-8")
    assert "Reference-free post-processing observations" in report
    assert "no pass/fail badge" in report
    assert "Encoded-RGB clipping" in report


def test_postprocess_loader_rejects_tampering(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    _source(source)
    record, run_directory = RunOrchestrator().run(
        model_id="lanczos",
        source_path=source,
        output_root=tmp_path / "runs",
        scale=2,
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=4,
        parameters={},
        generate_report=False,
    )
    path = run_directory / record.artifacts["postprocess_diagnostics"]
    path.write_bytes(path.read_bytes() + b"tampered")

    with pytest.raises(ValueError, match="SHA-256 differs"):
        load_postprocess_diagnostics(run_directory, record)


def test_diagnostic_schema_rejects_verdict_evidence(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    _source(source)
    record, run_directory = RunOrchestrator().run(
        model_id="lanczos",
        source_path=source,
        output_root=tmp_path / "runs",
        scale=2,
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=4,
        parameters={},
        generate_report=False,
    )
    diagnostics = load_postprocess_diagnostics(run_directory, record)
    assert diagnostics is not None
    payload = diagnostics.model_dump(mode="json")
    payload["signals"][0]["evidence"]["verdict"] = "good"

    with pytest.raises(ValueError, match="implicit verdict"):
        PostprocessDiagnosticRecord.model_validate(payload)
