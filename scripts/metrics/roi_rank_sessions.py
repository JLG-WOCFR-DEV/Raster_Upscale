#!/usr/bin/env python3
"""Rank sessions using ROI crop metrics (portrait/face-oriented automatic judge).

Uses existing roi_*_output / roi_*_reference artifacts when present. Computes
SSIM always and optional LPIPS/DISTS when available. No human votes required.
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
from raster_upscale.metrics.reference import compute_reference_metrics


def _session_rows(
    session_dir: Path,
    *,
    families: set[str] | None,
    include_lpips: bool,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for ranked in load_ranked_runs(session_dir, families=families):
        artifacts = ranked.run.artifacts
        outputs = {
            key[len("roi_") : -len("_output")]: rel
            for key, rel in artifacts.items()
            if key.startswith("roi_") and key.endswith("_output")
        }
        for roi_id, rel_out in sorted(outputs.items()):
            rel_ref = artifacts.get(f"roi_{roi_id}_reference")
            if not rel_ref:
                continue
            out_path = ranked.resolve_artifact(rel_out)
            ref_path = ranked.resolve_artifact(rel_ref)
            if not out_path.is_file() or not ref_path.is_file():
                continue
            try:
                metrics = compute_reference_metrics(
                    out_path,
                    ref_path,
                    include_lpips=include_lpips,
                )
            except Exception as exc:
                rows.append(
                    {
                        "label": ranked.label,
                        "session_id": ranked.session.session_id,
                        "case_id": ranked.case_id,
                        "family": ranked.family,
                        "total_seconds": ranked.result.total_seconds,
                        "roi_id": roi_id,
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )
                continue
            rows.append(
                {
                    "label": ranked.label,
                    "session_id": ranked.session.session_id,
                    "model_id": ranked.session.model_id,
                    "case_id": ranked.case_id,
                    "family": ranked.family,
                    "total_seconds": ranked.result.total_seconds,
                    "roi_id": roi_id,
                    "reference_psnr_db": metrics.get("reference_psnr_db"),
                    "reference_ssim": metrics.get("reference_ssim"),
                    "reference_lpips_alex": metrics.get("reference_lpips_alex"),
                    "reference_dists": metrics.get("reference_dists"),
                    "reference_mae_rgb": metrics.get("reference_mae_rgb"),
                }
            )
    return rows


def _aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    usable = [
        row
        for row in rows
        if row.get("reference_lpips_alex") is not None or row.get("reference_ssim") is not None
    ]
    by_label: dict[str, list[dict[str, Any]]] = {}
    for row in usable:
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
    ranking.sort(key=lambda item: (item["mean_lpips"] is None, item["mean_lpips"] or 0.0))

    pairwise = pairwise_wins(
        usable,
        metric="reference_lpips_alex",
        identity=("case_id", "roi_id"),
        direction="lower",
    )
    return {"ranking": ranking, "pairwise_lpips": pairwise}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--family",
        action="append",
        default=[],
        help="Restrict to family id (repeatable). Default: portrait only.",
    )
    parser.add_argument(
        "--lpips",
        action="store_true",
        help="Compute LPIPS/DISTS on ROI crops (slower; needs .[metrics])",
    )
    args = parser.parse_args()
    families = set(args.family) if args.family else {"portrait"}

    rows: list[dict[str, Any]] = []
    for path in args.session:
        rows.extend(_session_rows(path.resolve(), families=families, include_lpips=args.lpips))
    summary = _aggregate(rows)
    report = {
        "schema_version": 1,
        "judge": "roi-lpips-ssim",
        "families": sorted(families),
        "note": (
            "ROI automatic judge on stored crops. Lower LPIPS better. "
            "Portrait ROIs are a face-proxy without a dedicated face-ID model."
        ),
        "summary": summary,
        "rows": rows,
    }
    lines = [
        f"# ROI automatic ranking · families={','.join(sorted(families))}",
        "",
        report["note"],
        "",
        "## Ranking by mean ROI LPIPS (lower better)",
        "",
        "| Rank | Config | n ROI | LPIPS↓ | DISTS↓ | SSIM↑ | PSNR↑ |",
        "|-----:|--------|------:|-------:|-------:|------:|------:|",
    ]
    for index, item in enumerate(summary["ranking"], start=1):

        def fmt(value: float | None, digits: int = 4) -> str:
            return "—" if value is None else f"{value:.{digits}f}"

        lines.append(
            f"| {index} | `{item['label']}` | {item['n']} | {fmt(item['mean_lpips'])} | "
            f"{fmt(item['mean_dists'])} | {fmt(item['mean_ssim'])} | {fmt(item['mean_psnr'], 2)} |"
        )
    lines += ["", "## Pairwise ROI LPIPS", ""]
    lines.append("| A | B | A wins | B wins | ties | n |")
    lines.append("|---|---|-------:|-------:|-----:|--:|")
    for item in summary["pairwise_lpips"]:
        lines.append(
            f"| `{item['a']}` | `{item['b']}` | {item['a_wins']} | {item['b_wins']} | "
            f"{item['ties']} | {item['n']} |"
        )
    markdown = "\n".join(lines) + "\n"
    write_ranking_artifacts(
        args.output,
        stem="roi-rank",
        report=report,
        rows=rows,
        markdown=markdown,
    )
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
