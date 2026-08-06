#!/usr/bin/env python3
"""Rank completed sessions by LPIPS/DISTS/SSIM/PSNR (automatic non-text judge).

Lower LPIPS/DISTS better; higher SSIM/PSNR better. No human votes required.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


def _label(session: dict[str, Any]) -> str:
    model = str(session.get("model_id", "unknown"))
    params = session.get("parameters") or {}
    q = params.get("quantize_bits")
    sid = str(session.get("session_id") or "")[-8:]
    base = f"{model}-q{q}" if model.startswith("mflux") and q is not None else model
    return f"{base}@{sid}" if sid else base


def _load_rows(session_dir: Path) -> list[dict[str, Any]]:
    session = json.loads((session_dir / "session.json").read_text(encoding="utf-8"))
    label = _label(session)
    rows: list[dict[str, Any]] = []
    for result in session.get("results", []):
        if result.get("status") != "succeeded":
            continue
        qm = result.get("quality_metrics") or {}
        rows.append(
            {
                "session_id": session.get("session_id"),
                "label": label,
                "model_id": session.get("model_id"),
                "case_id": result.get("case_id"),
                "family": result.get("family"),
                "reference_psnr_db": qm.get("reference_psnr_db"),
                "reference_ssim": qm.get("reference_ssim"),
                "reference_lpips_alex": qm.get("reference_lpips_alex"),
                "reference_dists": qm.get("reference_dists"),
                "reference_mae_rgb": qm.get("reference_mae_rgb"),
            }
        )
    return rows


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_label: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_label.setdefault(row["label"], []).append(row)

    ranking = []
    for label, items in by_label.items():

        def col(name: str, rows: list[dict[str, Any]] = items) -> list[float]:
            return [float(item[name]) for item in rows if item.get(name) is not None]

        ranking.append(
            {
                "label": label,
                "n": len(items),
                "mean_lpips": _mean(col("reference_lpips_alex")),
                "mean_dists": _mean(col("reference_dists")),
                "mean_ssim": _mean(col("reference_ssim")),
                "mean_psnr": _mean(col("reference_psnr_db")),
            }
        )
    # Primary sort: mean LPIPS ascending (lower better)
    ranking.sort(key=lambda item: (item["mean_lpips"] is None, item["mean_lpips"] or 0.0))

    labels = sorted({row["label"] for row in rows})
    by_case: dict[str, dict[str, dict[str, float]]] = {}
    for row in rows:
        case = str(row["case_id"])
        by_case.setdefault(case, {})[row["label"]] = {
            "lpips": row.get("reference_lpips_alex"),
            "dists": row.get("reference_dists"),
            "ssim": row.get("reference_ssim"),
            "psnr": row.get("reference_psnr_db"),
        }

    pairwise = []
    for i, a in enumerate(labels):
        for b in labels[i + 1 :]:
            a_wins = b_wins = ties = 0
            for scores in by_case.values():
                if a not in scores or b not in scores:
                    continue
                la, lb = scores[a].get("lpips"), scores[b].get("lpips")
                if la is None or lb is None:
                    continue
                if la < lb:
                    a_wins += 1
                elif lb < la:
                    b_wins += 1
                else:
                    ties += 1
            pairwise.append(
                {
                    "a": a,
                    "b": b,
                    "metric": "lpips",
                    "a_wins": a_wins,
                    "b_wins": b_wins,
                    "ties": ties,
                    "n": a_wins + b_wins + ties,
                }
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
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "lpips-rank.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if rows:
        fields = list(rows[0].keys())
        with (out / "lpips-rank.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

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
    (out / "lpips-rank.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print((out / "lpips-rank.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
