from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path
from statistics import fmean, median
from typing import Any

from raster_upscale.benchmark.schema import (
    BenchmarkSessionRecord,
    CaseBenchmarkRecord,
    CaseBenchmarkStatus,
)
from raster_upscale.storage import write_json_atomic

_PRIMARY_METRICS = (
    "reference_psnr_db",
    "reference_mae_rgb",
    "reference_rmse_rgb",
    "reference_edge_mae",
    "reference_alpha_mae",
    "reference_color_bias_magnitude_rgb",
    "reference_luma_mae",
    "reference_chroma_mae",
    "reference_clip_fraction_delta",
    "seam_max_boundary_mean_excess_luma",
    "seam_max_boundary_p95_excess_luma",
    "seam_max_suspicious_fraction",
)


def write_benchmark_exports(
    session_directory: Path,
    session: BenchmarkSessionRecord,
) -> dict[str, str]:
    summary_path = session_directory / "summary.json"
    csv_path = session_directory / "results.csv"
    write_json_atomic(summary_path, _build_summary(session))
    _write_csv(csv_path, session.results)
    return {
        "summary": summary_path.name,
        "results_csv": csv_path.name,
    }


def _build_summary(session: BenchmarkSessionRecord) -> dict[str, Any]:
    grouped: dict[str, list[CaseBenchmarkRecord]] = defaultdict(list)
    for result in session.results:
        grouped[result.family].append(result)
    return {
        "schema_version": 1,
        "session_id": session.session_id,
        "model_id": session.model_id,
        "corpus_sha256": session.corpus_sha256,
        "reproducibility_status": session.reproducibility_status,
        "provenance": session.provenance.model_dump(mode="json"),
        "runtime": session.runtime.model_dump(mode="json"),
        "model_session": session.model_session,
        "overall": _aggregate(session.results),
        "families": {
            family: _aggregate(results)
            for family, results in sorted(grouped.items())
        },
    }


def _aggregate(results: list[CaseBenchmarkRecord]) -> dict[str, Any]:
    succeeded = [
        result for result in results if result.status is CaseBenchmarkStatus.SUCCEEDED
    ]
    failed = len(results) - len(succeeded)
    total_times = [
        float(result.total_seconds)
        for result in succeeded
        if result.total_seconds is not None
    ]
    metric_names = sorted(
        {
            key
            for result in succeeded
            for key, value in result.quality_metrics.items()
            if isinstance(value, (int, float)) and not isinstance(value, bool)
        }
    )
    return {
        "cases": len(results),
        "succeeded": len(succeeded),
        "failed": failed,
        "total_seconds": _numeric_summary(total_times),
        "metrics": {
            name: _numeric_summary(
                [
                    float(result.quality_metrics[name])
                    for result in succeeded
                    if name in result.quality_metrics
                    and isinstance(result.quality_metrics[name], (int, float))
                    and not isinstance(result.quality_metrics[name], bool)
                ]
            )
            for name in metric_names
        },
    }


def _numeric_summary(values: list[float]) -> dict[str, float | int | None]:
    if not values:
        return {"count": 0, "mean": None, "median": None, "min": None, "max": None}
    return {
        "count": len(values),
        "mean": round(fmean(values), 6),
        "median": round(median(values), 6),
        "min": round(min(values), 6),
        "max": round(max(values), 6),
    }


def _write_csv(path: Path, results: list[CaseBenchmarkRecord]) -> None:
    fields = [
        "case_id",
        "family",
        "status",
        "run_id",
        "run_directory",
        "total_seconds",
        *_PRIMARY_METRICS,
        "error",
    ]
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for result in results:
            row: dict[str, Any] = {
                "case_id": result.case_id,
                "family": result.family,
                "status": result.status.value,
                "run_id": result.run_id,
                "run_directory": result.run_directory,
                "total_seconds": result.total_seconds,
                "error": result.error,
            }
            for metric in _PRIMARY_METRICS:
                row[metric] = result.quality_metrics.get(metric)
            writer.writerow(row)
