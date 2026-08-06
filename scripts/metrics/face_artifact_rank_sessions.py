#!/usr/bin/env python3
"""Rank sessions by portrait ROI face-artifact proxies (automatic judge).

Uses structural high-pass residual, oversharpen/oversmooth, chroma, and clip
signals on stored roi_* crops. Lower face_art_index is better. No neural face
model and no human votes required.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from raster_upscale.metrics.face_artifacts import compute_face_artifact_metrics


def _label(session: dict[str, Any]) -> str:
    model = str(session.get("model_id", "unknown"))
    params = session.get("parameters") or {}
    q = params.get("quantize_bits")
    sid = str(session.get("session_id") or "")[-8:]
    base = f"{model}-q{q}" if model.startswith("mflux") and q is not None else model
    return f"{base}@{sid}" if sid else base


def _session_rows(
    session_dir: Path,
    *,
    families: set[str] | None,
) -> list[dict[str, Any]]:
    session = json.loads((session_dir / "session.json").read_text(encoding="utf-8"))
    label = _label(session)
    rows: list[dict[str, Any]] = []
    for result in session.get("results", []):
        if result.get("status") != "succeeded" or not result.get("run_directory"):
            continue
        family = str(result.get("family") or "")
        if families is not None and family not in families:
            continue
        run_dir = session_dir / result["run_directory"]
        run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        artifacts = run.get("artifacts") or {}
        outputs = {
            key[len("roi_") : -len("_output")]: rel
            for key, rel in artifacts.items()
            if key.startswith("roi_") and key.endswith("_output")
        }
        for roi_id, rel_out in sorted(outputs.items()):
            rel_ref = artifacts.get(f"roi_{roi_id}_reference")
            if not rel_ref:
                continue
            out_path = run_dir / rel_out
            ref_path = run_dir / rel_ref
            if not out_path.is_file() or not ref_path.is_file():
                continue
            try:
                metrics = compute_face_artifact_metrics(out_path, ref_path)
            except Exception as exc:
                rows.append(
                    {
                        "label": label,
                        "session_id": session.get("session_id"),
                        "case_id": result.get("case_id"),
                        "family": family,
                        "roi_id": roi_id,
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )
                continue
            rows.append(
                {
                    "label": label,
                    "session_id": session.get("session_id"),
                    "model_id": session.get("model_id"),
                    "case_id": result.get("case_id"),
                    "family": family,
                    "roi_id": roi_id,
                    **metrics,
                }
            )
    return rows


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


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
                "mean_index": _mean([float(i["face_art_index"]) for i in items]),
                "mean_residual_hf": _mean(
                    [float(i["face_art_residual_hf"]) for i in items]
                ),
                "mean_oversharpen": _mean(
                    [float(i["face_art_oversharpen"]) for i in items]
                ),
                "mean_oversmooth": _mean(
                    [float(i["face_art_oversmooth"]) for i in items]
                ),
                "mean_chroma_mae": _mean(
                    [float(i["face_art_chroma_mae"]) for i in items]
                ),
            }
        )
    ranking.sort(
        key=lambda item: (item["mean_index"] is None, item["mean_index"] or 0.0)
    )

    shared: dict[tuple[str, str], dict[str, float]] = {}
    for row in usable:
        key = (str(row["case_id"]), str(row["roi_id"]))
        shared.setdefault(key, {})[row["label"]] = float(row["face_art_index"])

    labels = sorted({row["label"] for row in usable})
    pairwise = []
    for i, a in enumerate(labels):
        for b in labels[i + 1 :]:
            a_wins = b_wins = ties = 0
            for scores in shared.values():
                if a not in scores or b not in scores:
                    continue
                if scores[a] < scores[b]:
                    a_wins += 1
                elif scores[b] < scores[a]:
                    b_wins += 1
                else:
                    ties += 1
            n = a_wins + b_wins + ties
            if n:
                pairwise.append(
                    {
                        "a": a,
                        "b": b,
                        "a_wins": a_wins,
                        "b_wins": b_wins,
                        "ties": ties,
                        "n": n,
                    }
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
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "face-artifact-rank.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if rows:
        fields = sorted({key for row in rows for key in row})
        with (out / "face-artifact-rank.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)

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
    (out / "face-artifact-rank.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print((out / "face-artifact-rank.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
