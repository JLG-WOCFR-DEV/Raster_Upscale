#!/usr/bin/env python3
"""Rank sessions by source-redgradation cycle consistency (auto judge).

Downscales each successful run's output to the LR input size and scores
MAE/SSIM vs the known input. Lower MAE / higher SSIM is better (less LR-conflicting
detail). Multi-kernel MAE std is reported as a simple uncertainty band.
No human votes required.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from raster_upscale.metrics.redgradation import DEFAULT_KERNELS, compute_redgradation_metrics


def _label(session: dict[str, Any]) -> str:
    model = str(session.get("model_id", "unknown"))
    params = session.get("parameters") or {}
    q = params.get("quantize_bits")
    sid = str(session.get("session_id") or "")[-8:]
    base = f"{model}-q{q}" if model.startswith("mflux") and q is not None else model
    return f"{base}@{sid}" if sid else base


def _artifact_path(run_dir: Path, artifacts: dict[str, Any], *keys: str) -> Path | None:
    for key in keys:
        rel = artifacts.get(key)
        if rel:
            path = run_dir / rel
            if path.is_file():
                return path
    return None


def _session_rows(session_dir: Path, *, kernels: tuple[str, ...]) -> list[dict[str, Any]]:
    session = json.loads((session_dir / "session.json").read_text(encoding="utf-8"))
    label = _label(session)
    rows: list[dict[str, Any]] = []
    for result in session.get("results", []):
        if result.get("status") != "succeeded" or not result.get("run_directory"):
            continue
        run_dir = session_dir / result["run_directory"]
        run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        artifacts = run.get("artifacts") or {}
        output = _artifact_path(run_dir, artifacts, "output")
        source = _artifact_path(run_dir, artifacts, "input_normalized", "input")
        reference = _artifact_path(run_dir, artifacts, "reference_normalized", "reference")
        if output is None or source is None:
            rows.append(
                {
                    "label": label,
                    "session_id": session.get("session_id"),
                    "case_id": result.get("case_id"),
                    "family": result.get("family"),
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
                    "label": label,
                    "session_id": session.get("session_id"),
                    "case_id": result.get("case_id"),
                    "family": result.get("family"),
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
                "family": result.get("family"),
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


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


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
                "mean_input_mae": _mean(
                    [float(i["redgrad_input_mae_rgb"]) for i in items]
                ),
                "mean_input_ssim": _mean(
                    [
                        float(i["redgrad_input_ssim"])
                        for i in items
                        if i.get("redgrad_input_ssim") is not None
                    ]
                ),
                "mean_input_mae_std": _mean(
                    [
                        float(i["redgrad_input_mae_std"])
                        for i in items
                        if i.get("redgrad_input_mae_std") is not None
                    ]
                ),
                "mean_ref_mae": _mean(
                    [
                        float(i["redgrad_ref_mae_rgb"])
                        for i in items
                        if i.get("redgrad_ref_mae_rgb") is not None
                    ]
                ),
            }
        )
    # Primary sort: lower mean input MAE better
    ranking.sort(
        key=lambda item: (item["mean_input_mae"] is None, item["mean_input_mae"] or 0.0)
    )

    by_case: dict[str, dict[str, float]] = {}
    for row in usable:
        by_case.setdefault(str(row["case_id"]), {})[row["label"]] = float(
            row["redgrad_input_mae_rgb"]
        )

    labels = sorted({row["label"] for row in usable})
    pairwise = []
    for i, a in enumerate(labels):
        for b in labels[i + 1 :]:
            a_wins = b_wins = ties = 0
            for scores in by_case.values():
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
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "redgradation-rank.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if rows:
        fields = sorted({key for row in rows for key in row})
        with (out / "redgradation-rank.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)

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
    (out / "redgradation-rank.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print((out / "redgradation-rank.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
