#!/usr/bin/env python3
"""Rank completed benchmark sessions by PaddleOCR CER/WER (automatic judge).

Does not require human votes. Lower CER/WER is better. Also reports full-frame
OCR metrics and optional ROI OCR when roi_*_output / roi_*_reference artifacts exist.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from raster_upscale.metrics.ocr import (
    compute_ocr_consistency_metrics,
    get_default_ocr_engine,
)


def _session_label(session: dict[str, Any]) -> str:
    model = session.get("model_id", "unknown")
    params = session.get("parameters") or {}
    q = params.get("quantize_bits")
    sid = str(session.get("session_id") or "")[-8:]
    base = f"{model}-q{q}" if model.startswith("mflux") and q is not None else str(model)
    return f"{base}@{sid}" if sid else base


def _load_session(path: Path) -> tuple[dict[str, Any], Path]:
    session = json.loads((path / "session.json").read_text(encoding="utf-8"))
    return session, path


def _case_rows_from_session(
    session: dict[str, Any],
    session_dir: Path,
    *,
    engine: Any,
    include_rois: bool,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    label = _session_label(session)
    for result in session.get("results", []):
        if result.get("status") != "succeeded" or not result.get("run_directory"):
            continue
        run_dir = session_dir / result["run_directory"]
        run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        qm = run.get("quality_metrics") or {}
        family = (run.get("context") or {}).get("family")
        case_id = result.get("case_id")
        row: dict[str, Any] = {
            "session_id": session.get("session_id"),
            "label": label,
            "model_id": session.get("model_id"),
            "case_id": case_id,
            "family": family,
            "view": "full",
            "ocr_cer": qm.get("ocr_cer"),
            "ocr_wer": qm.get("ocr_wer"),
            "ocr_reference_chars": qm.get("ocr_reference_chars"),
            "ocr_output_chars": qm.get("ocr_output_chars"),
            "reference_psnr_db": qm.get("reference_psnr_db"),
            "reference_lpips_alex": qm.get("reference_lpips_alex"),
        }
        # Refresh full-frame OCR if missing.
        artifacts = run.get("artifacts", {})
        needs_ocr = (
            row["ocr_cer"] is None
            and "output" in artifacts
            and "reference_normalized" in artifacts
        )
        if needs_ocr:
            try:
                metrics = compute_ocr_consistency_metrics(
                    run_dir / run["artifacts"]["output"],
                    run_dir / run["artifacts"]["reference_normalized"],
                    engine=engine,
                )
                row["ocr_cer"] = metrics["ocr_cer"]
                row["ocr_wer"] = metrics["ocr_wer"]
                row["ocr_reference_chars"] = metrics["ocr_reference_chars"]
                row["ocr_output_chars"] = metrics["ocr_output_chars"]
            except Exception as exc:
                row["ocr_error"] = f"{type(exc).__name__}: {exc}"
        rows.append(row)

        if not include_rois:
            continue
        artifacts = run.get("artifacts") or {}
        # Pair roi_<id>_output with roi_<id>_reference
        outputs = {
            key[len("roi_") : -len("_output")]: path
            for key, path in artifacts.items()
            if key.startswith("roi_") and key.endswith("_output")
        }
        for roi_id, rel_out in outputs.items():
            rel_ref = artifacts.get(f"roi_{roi_id}_reference")
            if not rel_ref:
                continue
            out_path = run_dir / rel_out
            ref_path = run_dir / rel_ref
            if not out_path.is_file() or not ref_path.is_file():
                continue
            try:
                metrics = compute_ocr_consistency_metrics(out_path, ref_path, engine=engine)
                rows.append(
                    {
                        "session_id": session.get("session_id"),
                        "label": label,
                        "model_id": session.get("model_id"),
                        "case_id": case_id,
                        "family": family,
                        "view": f"roi:{roi_id}",
                        "ocr_cer": metrics["ocr_cer"],
                        "ocr_wer": metrics["ocr_wer"],
                        "ocr_reference_chars": metrics["ocr_reference_chars"],
                        "ocr_output_chars": metrics["ocr_output_chars"],
                        "reference_psnr_db": None,
                        "reference_lpips_alex": None,
                    }
                )
            except Exception as exc:
                rows.append(
                    {
                        "session_id": session.get("session_id"),
                        "label": label,
                        "model_id": session.get("model_id"),
                        "case_id": case_id,
                        "family": family,
                        "view": f"roi:{roi_id}",
                        "ocr_cer": None,
                        "ocr_wer": None,
                        "ocr_error": f"{type(exc).__name__}: {exc}",
                    }
                )
    return rows


def _aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_label: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if row.get("ocr_cer") is None:
            continue
        # Ignore empty-reference cases (CER undefined/noisy: 0 chars or forced 1.0 with empty ref)
        ref_chars = row.get("ocr_reference_chars")
        if ref_chars is not None and int(ref_chars) < 8:
            continue
        by_label.setdefault(row["label"], []).append(row)

    ranking = []
    for label, items in by_label.items():
        cers = [float(item["ocr_cer"]) for item in items]
        wers = [float(item["ocr_wer"]) for item in items if item.get("ocr_wer") is not None]
        ranking.append(
            {
                "label": label,
                "n": len(items),
                "mean_cer": sum(cers) / len(cers),
                "mean_wer": (sum(wers) / len(wers)) if wers else None,
                "median_cer": sorted(cers)[len(cers) // 2],
            }
        )
    ranking.sort(key=lambda item: item["mean_cer"])

    # Pairwise on shared case+view
    shared: dict[tuple[str, str], dict[str, float]] = {}
    for row in rows:
        if row.get("ocr_cer") is None:
            continue
        if row.get("ocr_reference_chars") is not None and int(row["ocr_reference_chars"]) < 8:
            continue
        key = (str(row["case_id"]), str(row["view"]))
        shared.setdefault(key, {})[row["label"]] = float(row["ocr_cer"])

    labels = sorted({row["label"] for row in rows})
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
            pairwise.append(
                {
                    "a": a,
                    "b": b,
                    "a_wins": a_wins,
                    "b_wins": b_wins,
                    "ties": ties,
                    "n": a_wins + b_wins + ties,
                }
            )
    return {"ranking": ranking, "pairwise": pairwise}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--session",
        type=Path,
        action="append",
        required=True,
        help="Benchmark session directory (repeatable)",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rois", action="store_true", help="Also score ROI crops")
    args = parser.parse_args()

    engine = get_default_ocr_engine()
    rows: list[dict[str, Any]] = []
    for session_path in args.session:
        session, directory = _load_session(session_path.resolve())
        rows.extend(
            _case_rows_from_session(
                session,
                directory,
                engine=engine,
                include_rois=args.rois,
            )
        )

    summary = _aggregate(rows)
    report = {
        "schema_version": 1,
        "judge": "paddleocr-cer",
        "note": (
            "Automatic OCR judge: lower CER/WER is better. "
            "Cases with <8 reference OCR characters are excluded from aggregates. "
            "Not a human preference study."
        ),
        "summary": summary,
        "rows": rows,
    }

    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "ocr-rank.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    if rows:
        fields = sorted({key for row in rows for key in row})
        with (out / "ocr-rank.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)

    lines = [
        "# OCR automatic ranking (PaddleOCR CER)",
        "",
        report["note"],
        "",
        "## Ranking (mean CER, lower is better)",
        "",
        "| Rank | Config | n | mean CER | median CER | mean WER |",
        "|-----:|--------|--:|---------:|-----------:|---------:|",
    ]
    for index, item in enumerate(summary["ranking"], start=1):
        wer = item["mean_wer"]
        wer_s = "—" if wer is None else f"{wer:.4f}"
        lines.append(
            f"| {index} | `{item['label']}` | {item['n']} | {item['mean_cer']:.4f} | "
            f"{item['median_cer']:.4f} | {wer_s} |"
        )
    lines += ["", "## Pairwise wins (lower CER on shared case+view)", ""]
    lines.append("| A | B | A wins | B wins | ties | n |")
    lines.append("|---|---|-------:|-------:|-----:|--:|")
    for item in summary["pairwise"]:
        lines.append(
            f"| `{item['a']}` | `{item['b']}` | {item['a_wins']} | {item['b_wins']} | "
            f"{item['ties']} | {item['n']} |"
        )
    lines += ["", "## Per-case full-frame CER", ""]
    lines.append("| Case | Family | Config | CER | WER |")
    lines.append("|------|--------|--------|----:|----:|")
    full_rows = [
        row for row in rows if row.get("view") == "full" and row.get("ocr_cer") is not None
    ]
    full_rows.sort(key=lambda row: (str(row.get("case_id")), str(row.get("label"))))
    for row in full_rows:
        ref_chars = row.get("ocr_reference_chars")
        if ref_chars is not None and int(ref_chars) < 8:
            continue
        lines.append(
            f"| {row['case_id']} | {row.get('family')} | `{row['label']}` | "
            f"{row['ocr_cer']:.4f} | {row.get('ocr_wer', 0):.4f} |"
        )
    (out / "ocr-rank.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print((out / "ocr-rank.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
