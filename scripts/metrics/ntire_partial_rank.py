#!/usr/bin/env python3
"""Score the NTIRE 2026 perceptual *partial* profile on existing rank rows.

Research only. Omits CLIP-IQA, MANIQA, MUSIQ, and NIQE. Never a product score.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from raster_upscale.metrics.analysis import evaluate_profile_composite
from raster_upscale.metrics.registry import default_metric_registry
from raster_upscale.storage import write_json_atomic, write_text_atomic


def score_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    registry = default_metric_registry()
    profile = registry.profile("ntire-2026-perceptual-partial-v1")
    if not profile.research_only:
        raise ValueError("NTIRE partial profile must be marked research_only")
    scored: list[dict[str, Any]] = []
    skipped = 0
    by_label: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        try:
            result = evaluate_profile_composite(profile, row)
        except ValueError:
            skipped += 1
            continue
        item = {
            "label": row.get("label"),
            "case_id": row.get("case_id"),
            "family": row.get("family"),
            "ntire_2026_perceptual_partial": result["value"],
            "components": result["components"],
        }
        scored.append(item)
        if item["label"]:
            by_label[str(item["label"])].append(float(result["value"]))
    ranking = [
        {
            "label": label,
            "n": len(values),
            "mean": sum(values) / len(values),
        }
        for label, values in sorted(by_label.items())
    ]
    ranking.sort(key=lambda item: item["mean"], reverse=True)
    return {
        "schema_version": 1,
        "kind": "ntire-2026-perceptual-partial",
        "research_only": True,
        "product_use": False,
        "profile_id": profile.id,
        "omitted_components": list(profile.omitted_components),
        "skipped_rows": skipped,
        "ranking": ranking,
        "rows": scored,
        "limitations": [
            "Partial formula: 0.5*(1-LPIPS)+0.5*(1-DISTS).",
            "CLIP-IQA, MANIQA, MUSIQ, and NIQE are omitted, not guessed.",
            "Not a product score, not a judge CLI default, not S4/G4.",
        ],
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# NTIRE 2026 perceptual (partial, research only)",
        "",
        "Not a product score. Omitted terms are listed, not approximated.",
        "",
        f"Profile: `{report['profile_id']}`.",
        "",
        "## Omitted",
        "",
    ]
    for item in report.get("omitted_components") or []:
        lines.append(f"- {item}")
    lines += [
        "",
        "## Ranking (higher better)",
        "",
        "| Rank | Config | n | mean partial |",
        "|-----:|--------|--:|-------------:|",
    ]
    for index, item in enumerate(report.get("ranking") or [], start=1):
        lines.append(
            f"| {index} | `{item['label']}` | {item['n']} | {item['mean']:.4f} |"
        )
    lines += ["", "## Limitations", ""]
    for note in report.get("limitations") or []:
        lines.append(f"- {note}")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rank",
        type=Path,
        required=True,
        help="Existing LPIPS/DISTS rank JSON (rows must include reference_lpips_alex and reference_dists).",
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    payload = json.loads(args.rank.read_text(encoding="utf-8"))
    report = score_rows(list(payload.get("rows") or []))
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    write_json_atomic(out / "ntire-partial.json", report)
    write_text_atomic(out / "ntire-partial.md", render_markdown(report))
    print((out / "ntire-partial.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
