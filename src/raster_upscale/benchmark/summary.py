from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path
from typing import Any

from raster_upscale.benchmark.schema import (
    BenchmarkSessionRecord,
    CaseBenchmarkRecord,
    CaseBenchmarkStatus,
)
from raster_upscale.metrics.analysis import numeric_summary
from raster_upscale.metrics.registry import default_metric_registry
from raster_upscale.storage import write_json_atomic

_REGISTRY = default_metric_registry()
_SUMMARY_PROFILE = _REGISTRY.profile("benchmark-core-v1")
_PRIMARY_METRICS = tuple(
    item.metric_id
    for item in _SUMMARY_PROFILE.metrics
    if item.metric_id != "total_seconds"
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
    observed_metric_ids = sorted(
        {
            key
            for result in session.results
            for key, value in result.quality_metrics.items()
            if isinstance(value, (int, float)) and not isinstance(value, bool)
        }
    )
    return {
        "schema_version": 1,
        "session_id": session.session_id,
        "model_id": session.model_id,
        "corpus_sha256": session.corpus_sha256,
        "reproducibility_status": session.reproducibility_status,
        "provenance": session.provenance.model_dump(mode="json"),
        "runtime": session.runtime.model_dump(mode="json"),
        "model_session": session.model_session,
        "metric_registry": _REGISTRY.profile_metadata(_SUMMARY_PROFILE),
        "observed_metric_registry": _REGISTRY.observed_metadata(observed_metric_ids),
        "raw_results_source": "session.json",
        "overall": _aggregate(session.results, seed_prefix="benchmark:overall"),
        "families": {
            family: _aggregate(
                results,
                seed_prefix=f"benchmark:family:{family}",
            )
            for family, results in sorted(grouped.items())
        },
    }


def _aggregate(
    results: list[CaseBenchmarkRecord],
    *,
    seed_prefix: str,
) -> dict[str, Any]:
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
        "total_seconds": numeric_summary(
            total_times,
            seed_material=f"{seed_prefix}:total_seconds",
        ),
        "metrics": {
            name: numeric_summary(
                [
                    float(result.quality_metrics[name])
                    for result in succeeded
                    if name in result.quality_metrics
                    and isinstance(result.quality_metrics[name], (int, float))
                    and not isinstance(result.quality_metrics[name], bool)
                ],
                seed_material=f"{seed_prefix}:{name}",
            )
            for name in metric_names
        },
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
