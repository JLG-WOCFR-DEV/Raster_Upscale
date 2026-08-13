from __future__ import annotations

import hashlib
import json
import math
import random
from collections import defaultdict
from collections.abc import Iterable
from statistics import fmean, median
from typing import Any

from raster_upscale.metrics.registry import (
    BenchmarkProfile,
    MetricDirection,
    MetricRegistry,
    default_metric_registry,
)


def numeric_summary(
    values: Iterable[float],
    *,
    seed_material: str,
    confidence_level: float = 0.95,
    bootstrap_samples: int = 500,
) -> dict[str, Any]:
    if not 0.0 < confidence_level < 1.0:
        raise ValueError("confidence_level must be between 0 and 1")
    finite = [float(value) for value in values if math.isfinite(float(value))]
    if not finite:
        return {
            "count": 0,
            "mean": None,
            "median": None,
            "min": None,
            "max": None,
            "confidence_interval": None,
        }
    average = fmean(finite)
    if len(finite) == 1:
        interval = {
            "level": confidence_level,
            "method": "single-observation",
            "low": round(average, 6),
            "high": round(average, 6),
            "samples": 1,
        }
    else:
        if bootstrap_samples < 100:
            raise ValueError("bootstrap_samples must be >= 100")
        stable_seed_material = json.dumps(
            {"context": seed_material, "values": sorted(finite)},
            sort_keys=True,
            separators=(",", ":"),
        )
        seed = int.from_bytes(
            hashlib.sha256(stable_seed_material.encode("utf-8")).digest()[:8],
            byteorder="big",
        )
        generator = random.Random(seed)
        size = len(finite)
        means = sorted(
            fmean(finite[generator.randrange(size)] for _ in range(size))
            for _ in range(bootstrap_samples)
        )
        alpha = (1.0 - confidence_level) / 2.0
        interval = {
            "level": confidence_level,
            "method": "deterministic-percentile-bootstrap",
            "low": round(_percentile(means, alpha), 6),
            "high": round(_percentile(means, 1.0 - alpha), 6),
            "samples": bootstrap_samples,
        }
    return {
        "count": len(finite),
        "mean": round(average, 6),
        "median": round(median(finite), 6),
        "min": round(min(finite), 6),
        "max": round(max(finite), 6),
        "confidence_interval": interval,
    }


def evaluate_profile_composite(
    profile: BenchmarkProfile,
    values: dict[str, Any],
) -> dict[str, Any]:
    composite = profile.composite
    if composite is None:
        raise ValueError(f"profile {profile.id!r} does not define a composite")
    components: dict[str, dict[str, float]] = {}
    total = 0.0
    for component in composite.components:
        raw = values.get(component.metric_id)
        if not isinstance(raw, (int, float)) or isinstance(raw, bool):
            raise ValueError(f"profile {profile.id!r} composite is missing {component.metric_id!r}")
        scaled = float(raw) * component.scale + component.offset
        clamped = max(component.clamp_min, scaled)
        if component.clamp_max is not None:
            clamped = min(component.clamp_max, clamped)
        contribution = component.weight * clamped
        total += contribution
        components[component.metric_id] = {
            "raw": round(float(raw), 8),
            "scale": component.scale,
            "offset": component.offset,
            "scaled": round(scaled, 8),
            "clamped": round(clamped, 8),
            "weight": component.weight,
            "contribution": round(contribution, 8),
        }
    return {
        "metric_id": composite.output_metric,
        "value": round(total, 6),
        "profile_id": profile.id,
        "components": components,
    }


def analyze_profile_rows(
    rows: list[dict[str, Any]],
    *,
    profile: BenchmarkProfile,
    registry: MetricRegistry,
) -> dict[str, Any]:
    prepared = [_with_composite(row, profile) for row in rows]
    labels = sorted(
        {
            str(row["label"])
            for row in prepared
            if isinstance(row.get("label"), str) and row["label"]
        }
    )
    by_label = {
        label: _summarize_rows(
            [row for row in prepared if row.get("label") == label],
            profile=profile,
            seed_prefix=f"{profile.id}:overall",
        )
        for label in labels
    }
    strata: dict[str, Any] = {}
    for field in profile.strata:
        values = sorted({str(row[field]) for row in prepared if row.get(field) is not None})
        strata[field] = {
            value: {
                label: _summarize_rows(
                    [
                        row
                        for row in prepared
                        if str(row.get(field)) == value and row.get("label") == label
                    ],
                    profile=profile,
                    seed_prefix=f"{profile.id}:{field}:{value}",
                )
                for label in labels
                if any(
                    str(row.get(field)) == value and row.get("label") == label for row in prepared
                )
            }
            for value in values
        }
    intersections: dict[str, Any] = {}
    if len(profile.strata) > 1:
        keys = sorted(
            {
                tuple((field, str(row[field])) for field in profile.strata)
                for row in prepared
                if all(row.get(field) is not None for field in profile.strata)
            }
        )
        for key in keys:
            title = "|".join(f"{field}={value}" for field, value in key)
            matching = [
                row
                for row in prepared
                if all(str(row.get(field)) == value for field, value in key)
            ]
            intersections[title] = {
                label: _summarize_rows(
                    [row for row in matching if row.get("label") == label],
                    profile=profile,
                    seed_prefix=f"{profile.id}:intersection:{title}",
                )
                for label in labels
                if any(row.get("label") == label for row in matching)
            }
    pareto = _pareto_analysis(by_label, profile=profile, registry=registry)
    axes = {
        axis: [
            item.metric_id
            for item in profile.metrics
            if registry.metric(item.metric_id).axis.value == axis
        ]
        for axis in ("fidelity", "perception", "task", "risk", "cost")
        if any(registry.metric(item.metric_id).axis.value == axis for item in profile.metrics)
    }
    return {
        "profile_id": profile.id,
        "raw_rows_retained": True,
        "raw_row_count": len(rows),
        "confidence": {
            "level": 0.95,
            "method": "deterministic-percentile-bootstrap",
            "samples": 500,
            "status": "descriptive-not-a-human-preference-claim",
        },
        "axes": axes,
        "labels": by_label,
        "strata": strata,
        "strata_intersections": intersections,
        "pareto": pareto,
        "composite": (
            {
                "profile_id": profile.id,
                "output_metric": profile.composite.output_metric,
                "components_preserved": True,
            }
            if profile.composite is not None
            else None
        ),
    }


def attach_profile_analysis(
    report: dict[str, Any],
    rows: list[dict[str, Any]],
    *,
    registry: MetricRegistry | None = None,
) -> dict[str, Any]:
    active_registry = registry or default_metric_registry()
    judge = report.get("judge")
    if not isinstance(judge, str):
        return report
    profile = active_registry.profile_for_judge(judge)
    if profile is None:
        return report
    report["metric_registry"] = active_registry.profile_metadata(profile)
    report["profile_analysis"] = analyze_profile_rows(
        rows,
        profile=profile,
        registry=active_registry,
    )
    return report


def append_profile_markdown(markdown: str, report: dict[str, Any]) -> str:
    analysis = report.get("profile_analysis")
    if not isinstance(analysis, dict):
        return markdown
    pareto = analysis.get("pareto") or {}
    lines = [
        markdown.rstrip("\n"),
        "",
        "## Metric profile and Pareto view",
        "",
        f"Profile: `{analysis['profile_id']}`. Confidence intervals are descriptive "
        "deterministic percentile bootstraps, not human-preference claims.",
        "",
    ]
    front = pareto.get("front") or []
    if front:
        lines.append(
            "Non-dominated configurations (no implicit weighting): "
            + ", ".join(f"`{label}`" for label in front)
            + "."
        )
    else:
        lines.append("No comparable Pareto front is available for the recorded metrics.")
    active = pareto.get("active_metrics") or []
    inactive = pareto.get("inactive_metrics") or []
    lines += [
        "",
        "Active Pareto metrics: "
        + (", ".join(f"`{metric}`" for metric in active) if active else "none")
        + ".",
        "Metrics excluded for incomplete coverage: "
        + (", ".join(f"`{metric}`" for metric in inactive) if inactive else "none")
        + ".",
        "",
    ]
    return "\n".join(lines)


def _with_composite(
    row: dict[str, Any],
    profile: BenchmarkProfile,
) -> dict[str, Any]:
    if profile.composite is None or row.get(profile.composite.output_metric) is not None:
        return row
    try:
        evaluated = evaluate_profile_composite(profile, row)
    except ValueError:
        return row
    return {**row, profile.composite.output_metric: evaluated["value"]}


def _summarize_rows(
    rows: list[dict[str, Any]],
    *,
    profile: BenchmarkProfile,
    seed_prefix: str,
) -> dict[str, Any]:
    metrics: dict[str, Any] = {}
    for item in profile.metrics:
        values = [
            float(row[item.metric_id])
            for row in rows
            if isinstance(row.get(item.metric_id), (int, float))
            and not isinstance(row.get(item.metric_id), bool)
        ]
        metrics[item.metric_id] = {
            **numeric_summary(
                values,
                seed_material=f"{seed_prefix}:{item.metric_id}",
            ),
            "required": item.required,
            "coverage": round(len(values) / len(rows), 6) if rows else 0.0,
        }
    return {"rows": len(rows), "metrics": metrics}


def _pareto_analysis(
    summaries: dict[str, dict[str, Any]],
    *,
    profile: BenchmarkProfile,
    registry: MetricRegistry,
) -> dict[str, Any]:
    pareto_items = [item for item in profile.metrics if item.pareto]
    required = [item.metric_id for item in pareto_items if item.required]
    eligible = {
        label
        for label, summary in summaries.items()
        if all(summary["metrics"][metric_id]["mean"] is not None for metric_id in required)
    }
    active_metrics = [
        item.metric_id
        for item in pareto_items
        if eligible
        and all(
            summaries[label]["metrics"][item.metric_id]["mean"] is not None for label in eligible
        )
    ]
    inactive_metrics = [
        item.metric_id for item in pareto_items if item.metric_id not in active_metrics
    ]
    dominated_by: dict[str, list[str]] = defaultdict(list)
    for candidate in sorted(eligible):
        for challenger in sorted(eligible - {candidate}):
            if _dominates(
                summaries[challenger],
                summaries[candidate],
                metric_ids=active_metrics,
                registry=registry,
            ):
                dominated_by[candidate].append(challenger)
    front = sorted(label for label in eligible if not dominated_by[label])
    excluded = sorted(set(summaries) - eligible)
    return {
        "front": front,
        "dominated_by": dict(sorted(dominated_by.items())),
        "active_metrics": active_metrics,
        "inactive_metrics": inactive_metrics,
        "excluded_labels": excluded,
        "rule": "non-dominated means across complete active metrics; no implicit weighting",
    }


def _dominates(
    challenger: dict[str, Any],
    candidate: dict[str, Any],
    *,
    metric_ids: list[str],
    registry: MetricRegistry,
) -> bool:
    if not metric_ids:
        return False
    at_least_as_good = True
    strictly_better = False
    for metric_id in metric_ids:
        left = float(challenger["metrics"][metric_id]["mean"])
        right = float(candidate["metrics"][metric_id]["mean"])
        direction = registry.metric(metric_id).direction
        if direction is MetricDirection.LOWER:
            at_least_as_good &= left <= right
            strictly_better |= left < right
        elif direction is MetricDirection.HIGHER:
            at_least_as_good &= left >= right
            strictly_better |= left > right
        else:
            target = registry.metric(metric_id).target_value
            assert target is not None
            left_distance = abs(left - target)
            right_distance = abs(right - target)
            at_least_as_good &= left_distance <= right_distance
            strictly_better |= left_distance < right_distance
    return at_least_as_good and strictly_better


def _percentile(values: list[float], quantile: float) -> float:
    if not 0.0 <= quantile <= 1.0:
        raise ValueError("quantile must be between 0 and 1")
    position = (len(values) - 1) * quantile
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return values[lower]
    fraction = position - lower
    return values[lower] * (1.0 - fraction) + values[upper] * fraction
