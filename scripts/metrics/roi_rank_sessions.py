#!/usr/bin/env python3
"""Rank sessions using ROI crop metrics (portrait/face-oriented automatic judge).

Uses existing roi_*_output / roi_*_reference artifacts when present. Computes
SSIM always and optional LPIPS/DISTS when available. No human votes required.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from raster_upscale.metrics.reference import compute_reference_metrics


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
    include_lpips: bool,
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
                metrics = compute_reference_metrics(
                    out_path,
                    ref_path,
                    include_lpips=include_lpips,
                )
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

    def mean(items: list[dict[str, Any]], key: str) -> float | None:
        values = [float(item[key]) for item in items if item.get(key) is not None]
        return sum(values) / len(values) if values else None

    ranking = []
    for label, items in by_label.items():
        ranking.append(
            {
                "label": label,
                "n": len(items),
                "mean_lpips": mean(items, "reference_lpips_alex"),
                "mean_dists": mean(items, "reference_dists"),
                "mean_ssim": mean(items, "reference_ssim"),
                "mean_psnr": mean(items, "reference_psnr_db"),
            }
        )
    ranking.sort(key=lambda item: (item["mean_lpips"] is None, item["mean_lpips"] or 0.0))

    # Pairwise LPIPS on shared (case, roi)
    shared: dict[tuple[str, str], dict[str, float]] = {}
    for row in usable:
        if row.get("reference_lpips_alex") is None:
            continue
        key = (str(row["case_id"]), str(row["roi_id"]))
        shared.setdefault(key, {})[row["label"]] = float(row["reference_lpips_alex"])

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
        rows.extend(
            _session_rows(path.resolve(), families=families, include_lpips=args.lpips)
        )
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
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "roi-rank.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if rows:
        fields = sorted({key for row in rows for key in row})
        with (out / "roi-rank.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)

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
    (out / "roi-rank.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print((out / "roi-rank.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
