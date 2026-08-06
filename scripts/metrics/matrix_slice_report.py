#!/usr/bin/env python3
"""Slice campaign rank JSON by degradation matrix cells (scale × JPEG).

Parses case ids like ``text-ui-document-01-s4-j30`` and builds per-cell
head-to-head tables for OCR / LPIPS / redgradation / face-artifact ranks.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

_CASE_RE = re.compile(r"^(?P<source>.+)-s(?P<scale>\d+)-j(?P<jpeg>\d+)$")


def _parse_case(case_id: str) -> dict[str, Any] | None:
    match = _CASE_RE.match(str(case_id))
    if not match:
        return None
    return {
        "source": match.group("source"),
        "scale": int(match.group("scale")),
        "jpeg": int(match.group("jpeg")),
        "cell": f"s{match.group('scale')}-j{match.group('jpeg')}",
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
    j = judge.lower()
    if "ocr" in j or "cer" in j:
        return "ocr_cer", True
    if "lpips" in j:
        return "reference_lpips_alex", True
    if "redgrad" in j:
        return "redgrad_input_mae_rgb", True
    if "face" in j and "artifact" in j:
        return "face_art_index", True
    if "cosine" in j:
        return "face_cosine_similarity", False
    return "ocr_cer", True


def _row_metric(row: dict[str, Any], key: str) -> float | None:
    value = row.get(key)
    if value is None:
        # fall backs used by different rank files
        for alt in (
            "ocr_cer",
            "reference_lpips_alex",
            "redgrad_input_mae_rgb",
            "face_art_index",
            "face_cosine_similarity",
        ):
            if row.get(alt) is not None and key == alt:
                return float(row[alt])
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
    if metric_key is None or lower_is_better is None:
        metric_key, lower_is_better = _metric_from_judge(judge)

    rows = list(report.get("rows") or [])
    # cell -> case_id -> family -> value
    cells: dict[str, dict[str, dict[str, float]]] = defaultdict(lambda: defaultdict(dict))
    skipped = 0
    for row in rows:
        if full_view_only and row.get("view") not in (None, "full"):
            # ocr rank uses view=full or roi:*
            if str(row.get("view", "full")) != "full":
                continue
        if row.get("ocr_cer") is not None and row.get("ocr_reference_chars") is not None:
            if int(row["ocr_reference_chars"]) < 8:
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
        family = _config_family(str(row.get("label") or ""))
        key = (str(row["case_id"]), str(row.get("view") or "full"))
        cells[parsed["cell"]][f"{key[0]}|{key[1]}"][family] = value

    cell_summary = []
    for cell, case_map in sorted(cells.items()):
        seed_wins = lanczos_wins = ties = 0
        n = 0
        seed_vals: list[float] = []
        lanc_vals: list[float] = []
        for scores in case_map.values():
            if "seedvr2-q8" not in scores or "lanczos" not in scores:
                continue
            seed_v = scores["seedvr2-q8"]
            lanc_v = scores["lanczos"]
            seed_vals.append(seed_v)
            lanc_vals.append(lanc_v)
            n += 1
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
        scale = int(cell.split("-")[0][1:])
        jpeg = int(cell.split("-")[1][1:])
        if seed_wins > lanczos_wins:
            verdict = "seedvr2-q8"
        elif lanczos_wins > seed_wins:
            verdict = "lanczos"
        else:
            verdict = "tie"
        cell_summary.append(
            {
                "cell": cell,
                "scale": scale,
                "jpeg": jpeg,
                "seed_wins": seed_wins,
                "lanczos_wins": lanczos_wins,
                "ties": ties,
                "n": n,
                "mean_seed": sum(seed_vals) / len(seed_vals),
                "mean_lanczos": sum(lanc_vals) / len(lanc_vals),
                "verdict": verdict,
            }
        )

    # scale-only and jpeg-only rollups
    def rollup(key: str) -> list[dict[str, Any]]:
        buckets: dict[Any, dict[str, int]] = defaultdict(
            lambda: {"seed_wins": 0, "lanczos_wins": 0, "ties": 0, "n": 0}
        )
        for item in cell_summary:
            b = buckets[item[key]]
            b["seed_wins"] += item["seed_wins"]
            b["lanczos_wins"] += item["lanczos_wins"]
            b["ties"] += item["ties"]
            b["n"] += item["n"]
        out = []
        for value, counts in sorted(buckets.items()):
            if counts["seed_wins"] > counts["lanczos_wins"]:
                verdict = "seedvr2-q8"
            elif counts["lanczos_wins"] > counts["seed_wins"]:
                verdict = "lanczos"
            else:
                verdict = "tie"
            out.append({"group": value, **counts, "verdict": verdict})
        return out

    return {
        "schema_version": 1,
        "kind": "matrix-slice",
        "judge": judge,
        "metric_key": metric_key,
        "lower_is_better": lower_is_better,
        "skipped_rows": skipped,
        "cells": cell_summary,
        "by_scale": rollup("scale"),
        "by_jpeg": rollup("jpeg"),
    }


def _render_md(slices: list[dict[str, Any]]) -> str:
    lines = [
        "# Degradation matrix slice report",
        "",
        "Head-to-head SeedVR2 q8 vs Lanczos by scale × JPEG cell.",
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
            "| Cell | scale | JPEG | Seed wins | Lanczos wins | ties | n | mean Seed | mean Lanczos | Verdict |",
            "|------|------:|-----:|----------:|-------------:|-----:|--:|----------:|-------------:|---------|",
        ]
        for item in block["cells"]:
            lines.append(
                f"| `{item['cell']}` | {item['scale']} | {item['jpeg']} | "
                f"{item['seed_wins']} | {item['lanczos_wins']} | {item['ties']} | {item['n']} | "
                f"{item['mean_seed']:.4f} | {item['mean_lanczos']:.4f} | **{item['verdict']}** |"
            )
        lines += [
            "",
            "### By scale",
            "",
            "| scale | Seed | Lanczos | ties | n | Verdict |",
            "|------:|-----:|--------:|-----:|--:|---------|",
        ]
        for item in block["by_scale"]:
            lines.append(
                f"| {item['group']} | {item['seed_wins']} | {item['lanczos_wins']} | "
                f"{item['ties']} | {item['n']} | **{item['verdict']}** |"
            )
        lines += [
            "",
            "### By JPEG quality",
            "",
            "| JPEG | Seed | Lanczos | ties | n | Verdict |",
            "|-----:|-----:|--------:|-----:|--:|---------|",
        ]
        for item in block["by_jpeg"]:
            lines.append(
                f"| {item['group']} | {item['seed_wins']} | {item['lanczos_wins']} | "
                f"{item['ties']} | {item['n']} | **{item['verdict']}** |"
            )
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
    payload = {"schema_version": 1, "slices": slices}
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
