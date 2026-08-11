from __future__ import annotations

import json
from pathlib import Path

import pytest

from raster_upscale.metrics.analysis import (
    analyze_profile_rows,
    evaluate_profile_composite,
    numeric_summary,
)
from raster_upscale.metrics.ranking import write_ranking_artifacts
from raster_upscale.metrics.registry import (
    MetricAxis,
    MetricCatalog,
    MetricDirection,
    default_metric_registry,
)


def test_builtin_registry_declares_semantics_and_judge_profiles() -> None:
    registry = default_metric_registry()
    psnr = registry.metric("reference_psnr_db")
    face = registry.profile_for_judge("facenet-cosine")

    assert psnr.axis is MetricAxis.FIDELITY
    assert psnr.direction is MetricDirection.HIGHER
    assert psnr.unit == "dB"
    assert psnr.protocol == "reference-encoded-rgb-v1"
    assert psnr.display_label == "PSNR ↑"
    assert face is not None
    assert face.id == "portrait-identity-v1"
    assert registry.profile_for_judge("unknown") is None
    observed = registry.observed_metadata(["reference_psnr_db", "future_metric"])
    assert observed["definitions"][0]["id"] == "reference_psnr_db"
    assert observed["unregistered"] == ["future_metric"]
    assert observed["evaluators"]["evaluators"][0]["manifest"]["status"] == "exploratory"

    invalid = registry.catalog.model_dump(mode="json")
    for item in invalid["profiles"][0]["metrics"]:
        item["primary"] = False
    with pytest.raises(ValueError, match="exactly one primary"):
        MetricCatalog.model_validate(invalid)


def test_profile_analysis_preserves_axes_ci_strata_and_pareto() -> None:
    registry = default_metric_registry()
    profile = registry.profile("reference-quality-v1")
    rows = [
        {
            "label": "balanced",
            "family": "photo",
            "reference_lpips_alex": 0.10,
            "reference_psnr_db": 30.0,
            "total_seconds": 2.0,
        },
        {
            "label": "balanced",
            "family": "portrait",
            "reference_lpips_alex": 0.12,
            "reference_psnr_db": 29.0,
            "total_seconds": 2.2,
        },
        {
            "label": "fast",
            "family": "photo",
            "reference_lpips_alex": 0.20,
            "reference_psnr_db": 28.0,
            "total_seconds": 1.0,
        },
        {
            "label": "fast",
            "family": "portrait",
            "reference_lpips_alex": 0.22,
            "reference_psnr_db": 27.0,
            "total_seconds": 1.1,
        },
        {
            "label": "dominated",
            "family": "photo",
            "reference_lpips_alex": 0.30,
            "reference_psnr_db": 25.0,
            "total_seconds": 3.0,
        },
        {
            "label": "dominated",
            "family": "portrait",
            "reference_lpips_alex": 0.32,
            "reference_psnr_db": 24.0,
            "total_seconds": 3.2,
        },
    ]

    first = analyze_profile_rows(rows, profile=profile, registry=registry)
    second = analyze_profile_rows(rows, profile=profile, registry=registry)

    assert first == second
    assert first["raw_rows_retained"] is True
    assert set(first["axes"]) == {"fidelity", "perception", "cost"}
    assert (
        first["labels"]["balanced"]["metrics"]["reference_lpips_alex"]["confidence_interval"][
            "method"
        ]
        == "deterministic-percentile-bootstrap"
    )
    assert set(first["strata"]["family"]) == {"photo", "portrait"}
    assert first["pareto"]["front"] == ["balanced", "fast"]
    assert first["pareto"]["dominated_by"]["dominated"] == ["balanced", "fast"]
    assert "reference_dists" in first["pareto"]["inactive_metrics"]

    ocr_profile = registry.profile("ocr-ground-truth-v1")
    ocr = analyze_profile_rows(
        [
            {
                "label": "a",
                "family": "document-text",
                "scale": 4,
                "jpeg": 30,
                "ocr_cer_gt": 0.1,
            }
        ],
        profile=ocr_profile,
        registry=registry,
    )
    assert "family=document-text|scale=4|jpeg=30" in ocr["strata_intersections"]


def test_composite_is_profile_named_and_preserves_components() -> None:
    registry = default_metric_registry()
    profile = registry.profile("portrait-artifact-v1")
    values = {
        "face_art_residual_hf": 15.0,
        "face_art_oversharpen": 1.0,
        "face_art_oversmooth": 0.5,
        "face_art_chroma_mae": 20.0,
        "face_art_edge_mae": 30.0,
        "face_art_clip_delta": 0.05,
    }

    result = evaluate_profile_composite(profile, values)

    assert result["profile_id"] == "portrait-artifact-v1"
    assert result["metric_id"] == "face_art_index"
    assert result["value"] == pytest.approx(1.075)
    assert set(result["components"]) == set(values)
    assert result["components"]["face_art_residual_hf"]["raw"] == 15.0

    with pytest.raises(ValueError, match="does not define a composite"):
        evaluate_profile_composite(registry.profile("reference-quality-v1"), values)


def test_ranking_writer_embeds_registry_profile_and_analysis(tmp_path: Path) -> None:
    rows = [
        {
            "label": "a",
            "family": "photo",
            "reference_lpips_alex": 0.1,
            "reference_psnr_db": 30.0,
            "total_seconds": 2.0,
        },
        {
            "label": "b",
            "family": "photo",
            "reference_lpips_alex": 0.2,
            "reference_psnr_db": 28.0,
            "total_seconds": 3.0,
        },
    ]
    report = {
        "schema_version": 1,
        "judge": "lpips-dists-ssim-psnr",
        "summary": {},
        "rows": rows,
    }

    write_ranking_artifacts(
        tmp_path,
        stem="profiled",
        report=report,
        rows=rows,
        markdown="# Profiled\n",
    )
    written = json.loads((tmp_path / "profiled.json").read_text(encoding="utf-8"))

    assert written["metric_registry"]["profile"]["id"] == "reference-quality-v1"
    assert written["metric_registry"]["evaluators"]["catalog_sha256"]
    assert written["profile_analysis"]["pareto"]["front"] == ["a"]
    assert written["rows"] == rows
    markdown = (tmp_path / "profiled.md").read_text(encoding="utf-8")
    assert "Metric profile and Pareto view" in markdown
    assert "no implicit weighting" in markdown


def test_numeric_summary_rejects_invalid_confidence_level() -> None:
    with pytest.raises(ValueError, match="confidence_level"):
        numeric_summary([1.0], seed_material="fixture", confidence_level=1.0)
