#!/usr/bin/env python3
"""Rank sessions by source-redgradation cycle consistency (auto judge).

Downscales each successful run's output to the LR input size and scores
MAE/SSIM vs the known input. Lower MAE / higher SSIM is better (less LR-conflicting
detail). Multi-kernel MAE std is reported as a simple uncertainty band.
No human votes required.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from raster_upscale.metrics.ranking import (
    RankedRun,
    load_ranked_runs,
    mean_metric,
    pairwise_wins,
    write_ranking_artifacts,
)
from raster_upscale.metrics.redgradation import DEFAULT_KERNELS, compute_redgradation_metrics


def _artifact_path(ranked: RankedRun, *keys: str) -> Path | None:
    for key in keys:
        rel = ranked.run.artifacts.get(key)
        if rel:
            path = ranked.resolve_artifact(rel)
            if path.is_file():
                return path
    return None


def _session_rows(session_dir: Path, *, kernels: tuple[str, ...]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for ranked in load_ranked_runs(session_dir):
        output = _artifact_path(ranked, "output")
        source = _artifact_path(
            ranked,
            "input_normalized",
            "input",
        )
        reference = _artifact_path(
            ranked,
            "reference_normalized",
            "reference",
        )
        if output is None or source is None:
            rows.append(
                {
                    "label": ranked.label,
                    "session_id": ranked.session.session_id,
                    "case_id": ranked.case_id,
                    "family": ranked.family,
                    "total_seconds": ranked.result.total_seconds,
                    "error": "missing output or input artifact",
                }
            )
            continue
        try:
            metrics = compute_redgradation_metrics(
                output,
                source,
                reference_path=reference,
                kernels=kernels,
            )
        except Exception as exc:
            rows.append(
                {
                    "label": ranked.label,
                    "session_id": ranked.session.session_id,
                    "case_id": ranked.case_id,
                    "family": ranked.family,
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
                "redgrad_input_mae_rgb": metrics.get("redgrad_input_mae_rgb"),
                "redgrad_input_ssim": metrics.get("redgrad_input_ssim"),
                "redgrad_input_psnr_db": metrics.get("redgrad_input_psnr_db"),
                "redgrad_input_mae_mean": metrics.get("redgrad_input_mae_mean"),
                "redgrad_input_mae_std": metrics.get("redgrad_input_mae_std"),
                "redgrad_ref_mae_rgb": metrics.get("redgrad_ref_mae_rgb"),
                "redgrad_ref_ssim": metrics.get("redgrad_ref_ssim"),
            }
        )
    return rows


def _aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    usable = [row for row in rows if row.get("redgrad_input_mae_rgb") is not None]
    by_label: dict[str, list[dict[str, Any]]] = {}
    for row in usable:
        by_label.setdefault(row["label"], []).append(row)

    ranking = []
    for label, items in by_label.items():
        ranking.append(
            {
                "label": label,
                "n": len(items),
                "mean_input_mae": mean_metric(items, "redgrad_input_mae_rgb"),
                "mean_input_ssim": mean_metric(items, "redgrad_input_ssim"),
                "mean_input_mae_std": mean_metric(items, "redgrad_input_mae_std"),
                "mean_ref_mae": mean_metric(items, "redgrad_ref_mae_rgb"),
            }
        )
    # Primary sort: lower mean input MAE better
    ranking.sort(key=lambda item: (item["mean_input_mae"] is None, item["mean_input_mae"] or 0.0))

    pairwise = pairwise_wins(
        usable,
        metric="redgrad_input_mae_rgb",
        identity=("case_id",),
        direction="lower",
    )
    return {"ranking": ranking, "pairwise": pairwise}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--kernel",
        action="append",
        default=[],
        help="Redgradation kernel (repeatable). Default: lanczos,bicubic,box",
    )
    args = parser.parse_args()
    kernels = tuple(args.kernel) if args.kernel else DEFAULT_KERNELS

    rows: list[dict[str, Any]] = []
    for path in args.session:
        rows.extend(_session_rows(path.resolve(), kernels=kernels))
    summary = _aggregate(rows)
    report = {
        "schema_version": 1,
        "judge": "source-redgradation",
        "kernels": list(kernels),
        "note": (
            "Source-redgradation cycle judge: downscale HR output to LR input size; "
            "lower input MAE better (less LR-conflicting detail). "
            "Multi-kernel MAE std is a simple degradation-uncertainty band."
        ),
        "summary": summary,
        "rows": rows,
    }
    lines = [
        "# Source-redgradation automatic ranking",
        "",
        report["note"],
        "",
        f"Kernels: `{', '.join(kernels)}`",
        "",
        "## Ranking by mean input MAE (lower better)",
        "",
        "| Rank | Config | n | MAE↓ | SSIM↑ | MAE std | ref MAE↓ |",
        "|-----:|--------|--:|-----:|------:|--------:|---------:|",
    ]
    for index, item in enumerate(summary["ranking"], start=1):

        def fmt(value: float | None, digits: int = 4) -> str:
            return "—" if value is None else f"{value:.{digits}f}"

        lines.append(
            f"| {index} | `{item['label']}` | {item['n']} | "
            f"{fmt(item['mean_input_mae'])} | {fmt(item['mean_input_ssim'])} | "
            f"{fmt(item['mean_input_mae_std'])} | {fmt(item['mean_ref_mae'])} |"
        )
    lines += ["", "## Pairwise input MAE (lower wins)", ""]
    lines.append("| A | B | A wins | B wins | ties | n |")
    lines.append("|---|---|-------:|-------:|-----:|--:|")
    for item in summary["pairwise"]:
        lines.append(
            f"| `{item['a']}` | `{item['b']}` | {item['a_wins']} | {item['b_wins']} | "
            f"{item['ties']} | {item['n']} |"
        )
    markdown = "\n".join(lines) + "\n"
    write_ranking_artifacts(
        args.output,
        stem="redgradation-rank",
        report=report,
        rows=rows,
        markdown=markdown,
    )
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
