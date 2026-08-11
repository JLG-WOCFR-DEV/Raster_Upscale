#!/usr/bin/env python3
"""Rank sessions by portrait ROI face-artifact proxies (automatic judge).

Uses structural high-pass residual, oversharpen/oversmooth, chroma, and clip
signals on stored roi_* crops. Lower face_art_index is better. No neural face
model and no human votes required.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from raster_upscale.metrics.face_artifacts import compute_face_artifact_metrics
from raster_upscale.metrics.ranking import (
    load_ranked_runs,
    mean_metric,
    pairwise_wins,
    write_ranking_artifacts,
)


def _session_rows(
    session_dir: Path,
    *,
    families: set[str] | None,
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
                metrics = compute_face_artifact_metrics(out_path, ref_path)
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
                    **metrics,
                }
            )
    return rows


def _aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    usable = [row for row in rows if row.get("face_art_index") is not None]
    by_label: dict[str, list[dict[str, Any]]] = {}
    for row in usable:
        by_label.setdefault(row["label"], []).append(row)

    ranking = []
    for label, items in by_label.items():
        ranking.append(
            {
                "label": label,
                "n": len(items),
                "mean_index": mean_metric(items, "face_art_index"),
                "mean_residual_hf": mean_metric(items, "face_art_residual_hf"),
                "mean_oversharpen": mean_metric(items, "face_art_oversharpen"),
                "mean_oversmooth": mean_metric(items, "face_art_oversmooth"),
                "mean_chroma_mae": mean_metric(items, "face_art_chroma_mae"),
            }
        )
    ranking.sort(key=lambda item: (item["mean_index"] is None, item["mean_index"] or 0.0))

    pairwise = pairwise_wins(
        usable,
        metric="face_art_index",
        identity=("case_id", "roi_id"),
        direction="lower",
    )
    return {"ranking": ranking, "pairwise": pairwise}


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
    args = parser.parse_args()
    families = set(args.family) if args.family else {"portrait"}

    rows: list[dict[str, Any]] = []
    for path in args.session:
        rows.extend(_session_rows(path.resolve(), families=families))
    summary = _aggregate(rows)
    report = {
        "schema_version": 1,
        "judge": "face-artifact-index",
        "families": sorted(families),
        "note": (
            "Portrait ROI face-artifact structural proxy (no neural face model). "
            "Lower face_art_index better. Combines high-pass residual, "
            "oversharpen/oversmooth, chroma residual, edge MAE, clip excess."
        ),
        "summary": summary,
        "rows": rows,
    }
    lines = [
        f"# Face-artifact ranking · families={','.join(sorted(families))}",
        "",
        report["note"],
        "",
        "## Ranking by mean face_art_index (lower better)",
        "",
        "| Rank | Config | n ROI | index↓ | residual HF↓ | oversharp↓ | oversmooth↓ | chroma↓ |",
        "|-----:|--------|------:|-------:|-------------:|-----------:|------------:|--------:|",
    ]
    for index, item in enumerate(summary["ranking"], start=1):

        def fmt(value: float | None, digits: int = 4) -> str:
            return "—" if value is None else f"{value:.{digits}f}"

        lines.append(
            f"| {index} | `{item['label']}` | {item['n']} | "
            f"{fmt(item['mean_index'])} | {fmt(item['mean_residual_hf'])} | "
            f"{fmt(item['mean_oversharpen'])} | {fmt(item['mean_oversmooth'])} | "
            f"{fmt(item['mean_chroma_mae'])} |"
        )
    lines += ["", "## Pairwise face_art_index (lower wins)", ""]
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
        stem="face-artifact-rank",
        report=report,
        rows=rows,
        markdown=markdown,
    )
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
