#!/usr/bin/env python3
"""Rank completed sessions by LPIPS/DISTS/SSIM/PSNR (automatic non-text judge).

Lower LPIPS/DISTS better; higher SSIM/PSNR better. No human votes required.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from raster_upscale.metrics.ranking import (
    load_ranked_runs,
    mean_metric,
    pairwise_wins,
    write_ranking_artifacts,
)


def _load_rows(session_dir: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for ranked in load_ranked_runs(session_dir):
        quality = ranked.run.quality_metrics
        rows.append(
            {
                "session_id": ranked.session.session_id,
                "label": ranked.label,
                "model_id": ranked.session.model_id,
                "case_id": ranked.case_id,
                "family": ranked.family,
                "total_seconds": ranked.result.total_seconds,
                "reference_psnr_db": quality.get("reference_psnr_db"),
                "reference_ssim": quality.get("reference_ssim"),
                "reference_lpips_alex": quality.get("reference_lpips_alex"),
                "reference_dists": quality.get("reference_dists"),
                "reference_mae_rgb": quality.get("reference_mae_rgb"),
            }
        )
    return rows


def _aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_label: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_label.setdefault(row["label"], []).append(row)

    ranking = []
    for label, items in by_label.items():
        ranking.append(
            {
                "label": label,
                "n": len(items),
                "mean_lpips": mean_metric(items, "reference_lpips_alex"),
                "mean_dists": mean_metric(items, "reference_dists"),
                "mean_ssim": mean_metric(items, "reference_ssim"),
                "mean_psnr": mean_metric(items, "reference_psnr_db"),
            }
        )
    # Primary sort: mean LPIPS ascending (lower better)
    ranking.sort(key=lambda item: (item["mean_lpips"] is None, item["mean_lpips"] or 0.0))

    pairwise = pairwise_wins(
        rows,
        metric="reference_lpips_alex",
        identity=("case_id",),
        direction="lower",
        include_empty=True,
        labels=sorted({str(row["label"]) for row in rows}),
        metric_label="lpips",
    )
    return {"ranking": ranking, "pairwise_lpips": pairwise}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    rows: list[dict[str, Any]] = []
    for path in args.session:
        rows.extend(_load_rows(path.resolve()))
    summary = _aggregate(rows)
    report = {
        "schema_version": 1,
        "judge": "lpips-dists-ssim-psnr",
        "note": (
            "Automatic non-text judge. Lower LPIPS/DISTS better; higher SSIM/PSNR better. "
            "Pairwise table uses LPIPS only."
        ),
        "summary": summary,
        "rows": rows,
    }
    lines = [
        "# Automatic ranking · LPIPS / DISTS / SSIM / PSNR",
        "",
        report["note"],
        "",
        "## Ranking by mean LPIPS (lower is better)",
        "",
        "| Rank | Config | n | LPIPS↓ | DISTS↓ | SSIM↑ | PSNR↑ |",
        "|-----:|--------|--:|-------:|-------:|------:|------:|",
    ]
    for index, item in enumerate(summary["ranking"], start=1):

        def fmt(value: float | None, digits: int = 4) -> str:
            return "—" if value is None else f"{value:.{digits}f}"

        lines.append(
            f"| {index} | `{item['label']}` | {item['n']} | {fmt(item['mean_lpips'])} | "
            f"{fmt(item['mean_dists'])} | {fmt(item['mean_ssim'])} | {fmt(item['mean_psnr'], 2)} |"
        )
    lines += ["", "## Pairwise LPIPS wins (shared cases)", ""]
    lines.append("| A | B | A wins | B wins | ties | n |")
    lines.append("|---|---|-------:|-------:|-----:|--:|")
    for item in summary["pairwise_lpips"]:
        if item["n"] == 0:
            continue
        lines.append(
            f"| `{item['a']}` | `{item['b']}` | {item['a_wins']} | {item['b_wins']} | "
            f"{item['ties']} | {item['n']} |"
        )
    markdown = "\n".join(lines) + "\n"
    write_ranking_artifacts(
        args.output,
        stem="lpips-rank",
        report=report,
        rows=rows,
        markdown=markdown,
        fieldnames=list(rows[0]) if rows else None,
    )
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
