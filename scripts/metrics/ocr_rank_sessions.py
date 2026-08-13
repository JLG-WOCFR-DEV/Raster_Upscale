#!/usr/bin/env python3
"""Rank completed benchmark sessions by PaddleOCR CER/WER (automatic judge).

Does not require human votes. Lower CER/WER is better. Also reports full-frame
OCR metrics and optional ROI OCR when roi_*_output / roi_*_reference artifacts exist.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from raster_upscale.metrics.ocr import (
    compute_ocr_consistency_metrics,
    metric_prefix_for_backend,
    resolve_ocr_engine,
)
from raster_upscale.metrics.ranking import (
    load_ranked_runs,
    pairwise_wins,
    write_ranking_artifacts,
)


def _case_rows_from_session(
    session_dir: Path,
    *,
    engine: Any,
    include_rois: bool,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    prefix = metric_prefix_for_backend(getattr(engine, "backend", "paddleocr"))
    for ranked in load_ranked_runs(session_dir):
        quality = ranked.run.quality_metrics
        row: dict[str, Any] = {
            "session_id": ranked.session.session_id,
            "label": ranked.label,
            "model_id": ranked.session.model_id,
            "case_id": ranked.case_id,
            "family": ranked.family,
            "total_seconds": ranked.result.total_seconds,
            "view": "full",
            "ocr_engine": prefix,
            "ocr_cer": quality.get(f"{prefix}_cer"),
            "ocr_wer": quality.get(f"{prefix}_wer"),
            "ocr_reference_chars": quality.get(f"{prefix}_reference_chars"),
            "ocr_output_chars": quality.get(f"{prefix}_output_chars"),
            "reference_psnr_db": quality.get("reference_psnr_db"),
            "reference_lpips_alex": quality.get("reference_lpips_alex"),
        }
        # Refresh full-frame OCR if missing.
        artifacts = ranked.run.artifacts
        needs_ocr = (
            row["ocr_cer"] is None and "output" in artifacts and "reference_normalized" in artifacts
        )
        if needs_ocr:
            try:
                metrics = compute_ocr_consistency_metrics(
                    ranked.resolve_artifact(artifacts["output"]),
                    ranked.resolve_artifact(artifacts["reference_normalized"]),
                    engine=engine,
                )
                row["ocr_cer"] = metrics[f"{prefix}_cer"]
                row["ocr_wer"] = metrics[f"{prefix}_wer"]
                row["ocr_reference_chars"] = metrics[f"{prefix}_reference_chars"]
                row["ocr_output_chars"] = metrics[f"{prefix}_output_chars"]
            except Exception as exc:
                row["ocr_error"] = f"{type(exc).__name__}: {exc}"
        rows.append(row)

        if not include_rois:
            continue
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
            out_path = ranked.resolve_artifact(rel_out)
            ref_path = ranked.resolve_artifact(rel_ref)
            if not out_path.is_file() or not ref_path.is_file():
                continue
            try:
                metrics = compute_ocr_consistency_metrics(out_path, ref_path, engine=engine)
                rows.append(
                    {
                        "session_id": ranked.session.session_id,
                        "label": ranked.label,
                        "model_id": ranked.session.model_id,
                        "case_id": ranked.case_id,
                        "family": ranked.family,
                        "total_seconds": ranked.result.total_seconds,
                        "view": f"roi:{roi_id}",
                        "ocr_engine": prefix,
                        "ocr_cer": metrics[f"{prefix}_cer"],
                        "ocr_wer": metrics[f"{prefix}_wer"],
                        "ocr_reference_chars": metrics[f"{prefix}_reference_chars"],
                        "ocr_output_chars": metrics[f"{prefix}_output_chars"],
                        "reference_psnr_db": None,
                        "reference_lpips_alex": None,
                    }
                )
            except Exception as exc:
                rows.append(
                    {
                        "session_id": ranked.session.session_id,
                        "label": ranked.label,
                        "model_id": ranked.session.model_id,
                        "case_id": ranked.case_id,
                        "family": ranked.family,
                        "total_seconds": ranked.result.total_seconds,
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

    pairwise_rows = [
        row
        for row in rows
        if row.get("ocr_reference_chars") is None or int(row["ocr_reference_chars"]) >= 8
    ]
    pairwise = pairwise_wins(
        pairwise_rows,
        metric="ocr_cer",
        identity=("case_id", "view"),
        direction="lower",
        include_empty=True,
        labels=sorted({str(row["label"]) for row in rows}),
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
    parser.add_argument(
        "--engine",
        choices=("paddle", "doctr"),
        default="paddle",
        help="OCR engine (default paddle). Use doctr only in the isolated OCR2 env.",
    )
    args = parser.parse_args()

    engine = resolve_ocr_engine(args.engine)
    rows: list[dict[str, Any]] = []
    for session_path in args.session:
        rows.extend(
            _case_rows_from_session(
                session_path.resolve(),
                engine=engine,
                include_rois=args.rois,
            )
        )

    summary = _aggregate(rows)
    report = {
        "schema_version": 1,
        "judge": f"{args.engine}-cer",
        "engine": args.engine,
        "note": (
            f"Automatic OCR judge ({args.engine}): lower CER/WER is better. "
            "Cases with <8 reference OCR characters are excluded from aggregates. "
            "Not a human preference study."
        ),
        "summary": summary,
        "rows": rows,
    }

    lines = [
        f"# OCR automatic ranking ({args.engine} CER)",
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
    markdown = "\n".join(lines) + "\n"
    write_ranking_artifacts(
        args.output,
        stem="ocr-rank",
        report=report,
        rows=rows,
        markdown=markdown,
    )
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
