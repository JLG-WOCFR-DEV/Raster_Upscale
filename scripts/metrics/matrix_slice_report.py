#!/usr/bin/env python3
"""Slice campaign rank JSON by degradation strata.

Parses matrix ids (``text-ui-document-01-s4-j30``) and distribution ids
(``portrait-01-s4-sevsevere-m1``). Builds head-to-head tables plus worst
decile by scale × severity × family.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from raster_upscale.metrics.registry import MetricDirection, default_metric_registry

_CASE_RE = re.compile(
    r"^(?P<source>.+)-s(?P<scale>\d+)"
    r"(?:-j(?P<jpeg>\d+))?"
    r"(?:-sev(?P<severity>mild|moderate|severe))?"
    r"(?:-m(?P<medoid>\d+))?$"
)
_KNOWN_FAMILIES = (
    "text-ui-document",
    "clean-photo",
    "phone-jpeg",
    "portrait",
    "illustration",
    "archive-grain",
    "oversharpened",
    "ai-cgi",
)


def _family_of(source: str) -> str:
    for family in sorted(_KNOWN_FAMILIES, key=len, reverse=True):
        if source == family or source.startswith(f"{family}-"):
            return family
    if source.startswith("funsd-"):
        return "funsd"
    if source.startswith("xfund-"):
        return "xfund"
    return source


def _parse_case(case_id: str) -> dict[str, Any] | None:
    match = _CASE_RE.match(str(case_id))
    if not match:
        return None
    scale = int(match.group("scale"))
    jpeg_raw = match.group("jpeg")
    severity = match.group("severity")
    medoid_raw = match.group("medoid")
    jpeg = int(jpeg_raw) if jpeg_raw is not None else None
    if jpeg is not None:
        cell = f"s{scale}-j{jpeg}"
    elif severity is not None:
        cell = f"s{scale}-sev{severity}"
    else:
        cell = f"s{scale}"
    source = match.group("source")
    return {
        "source": source,
        "family": _family_of(source),
        "scale": scale,
        "jpeg": jpeg,
        "severity": severity,
        "medoid": int(medoid_raw) if medoid_raw is not None else None,
        "cell": cell,
    }


def _config_family(label: str) -> str:
    base = label.split("@", 1)[0]
    if base.startswith("mflux-seedvr2"):
        return "seedvr2-q8" if "-q8" in base or base.endswith("q8") else "seedvr2"
    if base == "lanczos":
        return "lanczos"
    return base


def _load_rank(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _metric_from_judge(judge: str) -> tuple[str, bool]:
    """Return (metric_key, lower_is_better)."""
    registry = default_metric_registry()
    profile = registry.profile_for_judge(judge)
    if profile is None:
        raise ValueError(f"judge {judge!r} has no registered benchmark profile")
    metric = registry.primary_metric(profile)
    return metric.id, metric.direction is MetricDirection.LOWER


def _row_metric(row: dict[str, Any], key: str) -> float | None:
    value = row.get(key)
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def slice_rank(
    report: dict[str, Any],
    *,
    metric_key: str | None = None,
    lower_is_better: bool | None = None,
    full_view_only: bool = False,
) -> dict[str, Any]:
    judge = str(report.get("judge") or "unknown")
    if metric_key is None:
        metric_key, registered_direction = _metric_from_judge(judge)
        if lower_is_better is None:
            lower_is_better = registered_direction
    elif lower_is_better is None:
        metric = default_metric_registry().metric(metric_key)
        lower_is_better = metric.direction is MetricDirection.LOWER

    rows = list(report.get("rows") or [])
    # cell -> case_id -> engine family -> value
    cells: dict[str, dict[str, dict[str, float]]] = defaultdict(lambda: defaultdict(dict))
    cell_meta: dict[str, dict[str, Any]] = {}
    case_meta: dict[str, dict[str, Any]] = {}
    pair_records: list[dict[str, Any]] = []
    skipped = 0
    for row in rows:
        if full_view_only and str(row.get("view", "full")) != "full":
            # ocr rank uses view=full or roi:*
            continue
        if (
            row.get("ocr_cer") is not None
            and row.get("ocr_reference_chars") is not None
            and int(row["ocr_reference_chars"]) < 8
        ):
            skipped += 1
            continue
        parsed = _parse_case(str(row.get("case_id") or ""))
        if not parsed:
            skipped += 1
            continue
        value = _row_metric(row, metric_key)
        if value is None:
            skipped += 1
            continue
        engine = _config_family(str(row.get("label") or ""))
        key = f"{row['case_id']}|{row.get('view') or 'full'}"
        cells[parsed["cell"]][key][engine] = value
        case_meta[key] = parsed
        cell_meta.setdefault(parsed["cell"], parsed)

    cell_summary = []
    for cell, case_map in sorted(cells.items()):
        seed_wins = lanczos_wins = ties = 0
        n = 0
        seed_vals: list[float] = []
        lanc_vals: list[float] = []
        meta = cell_meta[cell]
        for key, scores in case_map.items():
            if "seedvr2-q8" not in scores or "lanczos" not in scores:
                continue
            seed_v = scores["seedvr2-q8"]
            lanc_v = scores["lanczos"]
            seed_vals.append(seed_v)
            lanc_vals.append(lanc_v)
            n += 1
            parsed_case = case_meta[key]
            pair_records.append(
                {
                    "scale": parsed_case["scale"],
                    "jpeg": parsed_case["jpeg"],
                    "severity": parsed_case["severity"],
                    "family": parsed_case["family"],
                    "seedvr2-q8": seed_v,
                    "lanczos": lanc_v,
                }
            )
            if lower_is_better:
                if seed_v < lanc_v:
                    seed_wins += 1
                elif lanc_v < seed_v:
                    lanczos_wins += 1
                else:
                    ties += 1
            else:
                if seed_v > lanc_v:
                    seed_wins += 1
                elif lanc_v > seed_v:
                    lanczos_wins += 1
                else:
                    ties += 1
        if n == 0:
            continue
        if seed_wins > lanczos_wins:
            verdict = "seedvr2-q8"
        elif lanczos_wins > seed_wins:
            verdict = "lanczos"
        else:
            verdict = "tie"
        cell_summary.append(
            {
                "cell": cell,
                "scale": meta["scale"],
                "jpeg": meta["jpeg"],
                "severity": meta["severity"],
                "seed_wins": seed_wins,
                "lanczos_wins": lanczos_wins,
                "ties": ties,
                "n": n,
                "mean_seed": sum(seed_vals) / len(seed_vals),
                "mean_lanczos": sum(lanc_vals) / len(lanc_vals),
                "verdict": verdict,
            }
        )

    def rollup(key: str) -> list[dict[str, Any]]:
        buckets: dict[Any, dict[str, int]] = defaultdict(
            lambda: {"seed_wins": 0, "lanczos_wins": 0, "ties": 0, "n": 0}
        )
        for item in cell_summary:
            value = item.get(key)
            if value is None:
                continue
            bucket = buckets[value]
            bucket["seed_wins"] += item["seed_wins"]
            bucket["lanczos_wins"] += item["lanczos_wins"]
            bucket["ties"] += item["ties"]
            bucket["n"] += item["n"]
        out = []
        for value, counts in sorted(buckets.items(), key=lambda pair: str(pair[0])):
            if counts["seed_wins"] > counts["lanczos_wins"]:
                verdict = "seedvr2-q8"
            elif counts["lanczos_wins"] > counts["seed_wins"]:
                verdict = "lanczos"
            else:
                verdict = "tie"
            out.append({"group": value, **counts, "verdict": verdict})
        return out

    def rollup_pairs(key: str) -> list[dict[str, Any]]:
        buckets: dict[Any, dict[str, int]] = defaultdict(
            lambda: {"seed_wins": 0, "lanczos_wins": 0, "ties": 0, "n": 0}
        )
        for item in pair_records:
            value = item.get(key)
            if value is None:
                continue
            bucket = buckets[value]
            bucket["n"] += 1
            seed_v = float(item["seedvr2-q8"])
            lanc_v = float(item["lanczos"])
            if lower_is_better:
                seed_better = seed_v < lanc_v
                lanc_better = lanc_v < seed_v
            else:
                seed_better = seed_v > lanc_v
                lanc_better = lanc_v > seed_v
            if seed_better:
                bucket["seed_wins"] += 1
            elif lanc_better:
                bucket["lanczos_wins"] += 1
            else:
                bucket["ties"] += 1
        out = []
        for value, counts in sorted(buckets.items(), key=lambda pair: str(pair[0])):
            if counts["seed_wins"] > counts["lanczos_wins"]:
                verdict = "seedvr2-q8"
            elif counts["lanczos_wins"] > counts["seed_wins"]:
                verdict = "lanczos"
            else:
                verdict = "tie"
            out.append({"group": value, **counts, "verdict": verdict})
        return out

    return {
        "schema_version": 2,
        "kind": "matrix-slice",
        "judge": judge,
        "metric_key": metric_key,
        "lower_is_better": lower_is_better,
        "skipped_rows": skipped,
        "cells": cell_summary,
        "by_scale": rollup("scale"),
        "by_jpeg": rollup("jpeg"),
        "by_severity": rollup("severity"),
        "by_family": rollup_pairs("family"),
        "worst_decile": _worst_decile(pair_records, lower_is_better=bool(lower_is_better)),
    }


def _tail_stats(values: list[float], *, lower_is_better: bool) -> dict[str, float | int]:
    if not values:
        return {"n": 0, "mean": 0.0}
    ordered = sorted(values, reverse=lower_is_better)
    count = max(1, math.ceil(len(values) * 0.1))
    tail = ordered[:count]
    return {"n": len(tail), "mean": sum(tail) / len(tail)}


def _worst_decile(
    records: list[dict[str, Any]],
    *,
    lower_is_better: bool,
) -> dict[str, Any]:
    engines = ("seedvr2-q8", "lanczos")
    overall = {
        engine: _tail_stats(
            [float(item[engine]) for item in records],
            lower_is_better=lower_is_better,
        )
        for engine in engines
    }
    strata: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for item in records:
        key = (item["scale"], item["severity"], item["family"])
        strata[key].append(item)
    by_stratum = []
    for (scale, severity, family), group in sorted(strata.items(), key=lambda pair: str(pair[0])):
        entry: dict[str, Any] = {
            "scale": scale,
            "severity": severity,
            "family": family,
            "n_total": len(group),
        }
        for engine in engines:
            entry[engine] = _tail_stats(
                [float(row[engine]) for row in group],
                lower_is_better=lower_is_better,
            )
        by_stratum.append(entry)
    return {"overall": overall, "by_stratum": by_stratum}


def _render_group_table(title: str, rows: list[dict[str, Any]], header: str) -> list[str]:
    if not rows:
        return []
    lines = ["", f"### {title}", "", header]
    for item in rows:
        lines.append(
            f"| {item['group']} | {item['seed_wins']} | {item['lanczos_wins']} | "
            f"{item['ties']} | {item['n']} | **{item['verdict']}** |"
        )
    return lines


def _render_md(slices: list[dict[str, Any]]) -> str:
    lines = [
        "# Degradation matrix slice report",
        "",
        "Head-to-head SeedVR2 q8 vs Lanczos by scale × JPEG or scale × severity.",
        "Strata are not merged into a single score. Worst decile is the worst 10% of paired cases.",
        "",
    ]
    for block in slices:
        lines += [
            f"## Judge `{block['judge']}` · metric `{block['metric_key']}`",
            "",
            f"Direction: **{'lower better' if block['lower_is_better'] else 'higher better'}**.",
            "",
            "### By cell",
            "",
            "| Cell | scale | JPEG | severity | Seed wins | Lanczos wins | ties | n | mean Seed | mean Lanczos | Verdict |",
            "|------|------:|-----:|----------|----------:|-------------:|-----:|--:|----------:|-------------:|---------|",
        ]
        for item in block["cells"]:
            jpeg = "—" if item.get("jpeg") is None else str(item["jpeg"])
            severity = item.get("severity") or "—"
            lines.append(
                f"| `{item['cell']}` | {item['scale']} | {jpeg} | {severity} | "
                f"{item['seed_wins']} | {item['lanczos_wins']} | {item['ties']} | {item['n']} | "
                f"{item['mean_seed']:.4f} | {item['mean_lanczos']:.4f} | **{item['verdict']}** |"
            )
        group_header = "| group | Seed | Lanczos | ties | n | Verdict |"
        group_rule = "|------:|-----:|--------:|-----:|--:|---------|"
        # header already includes alignment row in _render_group_table via passed header
        lines += _render_group_table(
            "By scale",
            block.get("by_scale") or [],
            f"{group_header}\n{group_rule}",
        )
        lines += _render_group_table(
            "By JPEG quality",
            block.get("by_jpeg") or [],
            f"{group_header}\n{group_rule}",
        )
        lines += _render_group_table(
            "By severity",
            block.get("by_severity") or [],
            f"{group_header}\n{group_rule}",
        )
        lines += _render_group_table(
            "By family",
            block.get("by_family") or [],
            f"{group_header}\n{group_rule}",
        )
        worst = block.get("worst_decile") or {}
        overall = worst.get("overall") or {}
        if overall:
            lines += [
                "",
                "### Worst decile (overall)",
                "",
                "| Engine | n | mean |",
                "|--------|--:|-----:|",
            ]
            for engine, stats in overall.items():
                lines.append(f"| `{engine}` | {stats['n']} | {stats['mean']:.4f} |")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rank",
        type=Path,
        action="append",
        required=True,
        help="Rank JSON path (ocr-rank.json, lpips-rank.json, …); repeatable",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--full-view-only",
        action="store_true",
        help="For OCR ranks, only use full-frame views (ignore ROI rows)",
    )
    args = parser.parse_args()

    slices = []
    for path in args.rank:
        report = _load_rank(path.resolve())
        slices.append(
            slice_rank(report, full_view_only=args.full_view_only)
            | {"source": str(path.resolve())}
        )

    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    payload = {"schema_version": 2, "slices": slices}
    (out / "matrix-slice.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    md = _render_md(slices)
    (out / "matrix-slice.md").write_text(md, encoding="utf-8")

    # flat CSV of cells
    flat: list[dict[str, Any]] = []
    for block in slices:
        for item in block["cells"]:
            flat.append(
                {
                    "judge": block["judge"],
                    "metric_key": block["metric_key"],
                    **item,
                }
            )
    if flat:
        fields = list(flat[0].keys())
        with (out / "matrix-slice.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(flat)

    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
