#!/usr/bin/env python3
"""Rank sessions by FaceNet embedding identity on portrait ROIs (optional judge).

Higher cosine similarity to the known-reference crop is better. Requires
``pip install -e '.[face]'`` (facenet-pytorch). Uses whole ROI crops — no
MTCNN — so synthetic smoke portraits still score. Not a biometric system.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from raster_upscale.metrics.face import FaceMetricError, compute_face_identity_metrics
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
                metrics = compute_face_identity_metrics(out_path, ref_path)
            except Exception as exc:
                rows.append(
                    {
                        "label": ranked.label,
                        "session_id": ranked.session.session_id,
                        "model_id": ranked.session.model_id,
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
    usable = [row for row in rows if row.get("face_cosine_similarity") is not None]
    by_label: dict[str, list[dict[str, Any]]] = {}
    for row in usable:
        by_label.setdefault(row["label"], []).append(row)

    ranking = []
    for label, items in by_label.items():
        ranking.append(
            {
                "label": label,
                "n": len(items),
                "mean_cosine": mean_metric(items, "face_cosine_similarity"),
                "mean_l2": mean_metric(items, "face_l2_distance"),
            }
        )
    # Higher cosine better
    ranking.sort(key=lambda item: (item["mean_cosine"] is None, -(item["mean_cosine"] or 0.0)))

    pairwise = pairwise_wins(
        usable,
        metric="face_cosine_similarity",
        identity=("case_id", "roi_id"),
        direction="higher",
    )
    return {"ranking": ranking, "pairwise_cosine": pairwise}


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

    try:
        # Fail fast if optional deps missing
        from raster_upscale.metrics.face import _load_resnet  # noqa: F401

        _load_resnet()
    except FaceMetricError as exc:
        raise SystemExit(str(exc)) from exc

    rows: list[dict[str, Any]] = []
    for path in args.session:
        rows.extend(_session_rows(path.resolve(), families=families))
    summary = _aggregate(rows)
    report = {
        "schema_version": 1,
        "judge": "facenet-cosine",
        "families": sorted(families),
        "note": (
            "FaceNet (VGGFace2) cosine similarity on portrait ROI crops vs known reference. "
            "Higher cosine better. Whole-crop embedding (no detector). "
            "Not biometric verification — lab identity proxy only."
        ),
        "summary": summary,
        "rows": rows,
    }
    lines = [
        f"# Face identity ranking · families={','.join(sorted(families))}",
        "",
        report["note"],
        "",
        "## Ranking by mean cosine similarity (higher better)",
        "",
        "| Rank | Config | n ROI | cosine↑ | L2↓ |",
        "|-----:|--------|------:|--------:|----:|",
    ]
    for index, item in enumerate(summary["ranking"], start=1):

        def fmt(value: float | None, digits: int = 4) -> str:
            return "—" if value is None else f"{value:.{digits}f}"

        lines.append(
            f"| {index} | `{item['label']}` | {item['n']} | "
            f"{fmt(item['mean_cosine'])} | {fmt(item['mean_l2'])} |"
        )
    lines += ["", "## Pairwise cosine (higher wins)", ""]
    lines.append("| A | B | A wins | B wins | ties | n |")
    lines.append("|---|---|-------:|-------:|-----:|--:|")
    for item in summary["pairwise_cosine"]:
        lines.append(
            f"| `{item['a']}` | `{item['b']}` | {item['a_wins']} | {item['b_wins']} | "
            f"{item['ties']} | {item['n']} |"
        )
    markdown = "\n".join(lines) + "\n"
    write_ranking_artifacts(
        args.output,
        stem="face-rank",
        report=report,
        rows=rows,
        markdown=markdown,
    )
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
