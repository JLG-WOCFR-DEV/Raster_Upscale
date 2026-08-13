#!/usr/bin/env python3
"""Rank sessions using FUNSD (or similar) annotation text as OCR ground truth.

Unlike ocr_rank_sessions (OCR-vs-OCR of reference image), this compares the
upscaled output transcription to the human/dataset annotation string stored
beside the corpus (source-annotations/*.json).

Expects case ids like ``funsd-{page}-s{scale}-j{quality}`` and annotation files
named ``{page}.json`` under ``--annotations`` (default: corpus/scanned-forms-v1/source-annotations).
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from raster_upscale.corpus.synthetic_document_gt import (
    parse_synthetic_document_case,
    synthetic_document_fields,
    synthetic_document_text,
)
from raster_upscale.metrics.ocr import (
    compute_ocr_consistency_metrics,
    metric_prefix_for_backend,
    parse_form_fields,
    resolve_ocr_engine,
)
from raster_upscale.metrics.ranking import (
    load_ranked_runs,
    mean_metric,
    pairwise_wins,
    write_ranking_artifacts,
)

_CASE_RE = re.compile(r"^(?:funsd|xfund-fr)-(?P<page>.+)-s(?P<scale>\d+)-j(?P<jpeg>\d+)$")


def _annotation_text(path: Path) -> str:
    data = json.loads(path.read_text(encoding="utf-8"))
    parts: list[str] = []
    for entity in data.get("form") or []:
        text = str(entity.get("text") or "").strip()
        if text:
            parts.append(text)
    return " ".join(parts)


def _page_from_case(case_id: str) -> str | None:
    match = _CASE_RE.match(case_id)
    if not match:
        return None
    return match.group("page")


def _metric_row(
    *,
    label: str,
    ranked: Any,
    case_id: str,
    page: str,
    ann_path: Path,
    prefix: str,
    metrics: dict[str, Any],
    scale: int | None,
    jpeg: int | None,
    severity: str | None,
    model_id: str | None = None,
) -> dict[str, Any]:
    return {
        "label": label,
        "session_id": ranked.session.session_id,
        "model_id": model_id or ranked.session.model_id,
        "case_id": case_id,
        "family": ranked.family,
        "total_seconds": ranked.result.total_seconds,
        "page": page,
        "scale": scale,
        "jpeg": jpeg,
        "severity": severity,
        "annotation_file": ann_path.name,
        "ocr_engine": prefix,
        "ocr_cer_gt": metrics.get(f"{prefix}_cer"),
        "ocr_wer_gt": metrics.get(f"{prefix}_wer"),
        "ocr_digit_cer": metrics.get(f"{prefix}_digit_cer"),
        "ocr_field_exact_rate": metrics.get(f"{prefix}_field_exact_rate"),
        "ocr_field_exact_n": metrics.get(f"{prefix}_field_exact_n"),
        "ocr_field_protocol": metrics.get(f"{prefix}_field_protocol"),
        "ocr_reference_chars": metrics.get(f"{prefix}_reference_chars"),
        "ocr_output_chars": metrics.get(f"{prefix}_output_chars"),
        "ocr_reference_source": metrics.get(f"{prefix}_reference_source"),
    }


def _session_rows(
    session_dir: Path,
    *,
    annotations_dir: Path,
    engine: Any,
    score_input: bool,
    scored_inputs: set[str],
    allow_synthetic: bool,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for ranked in load_ranked_runs(session_dir):
        case_id = ranked.case_id
        synth = parse_synthetic_document_case(case_id) if allow_synthetic else None
        if synth is not None:
            variant = int(synth["variant"])
            fields = synthetic_document_fields(variant)
            gt = synthetic_document_text(variant)
            page = f"text-ui-document-{variant:02d}"
            ann_path = Path(f"synthetic://text-ui-document-{variant:02d}")
            scale = int(synth["scale"])
            jpeg = synth["jpeg"] if isinstance(synth["jpeg"], int) else None
            severity = str(synth["severity"] or "") or None
        else:
            page = _page_from_case(case_id)
            if not page:
                continue
            candidates = [
                annotations_dir / f"{page}.json",
                annotations_dir / f"{page.replace('-', '_')}.json",
                annotations_dir / f"{page.replace('_', '-')}.json",
            ]
            ann_path = next((p for p in candidates if p.is_file()), None)
            if ann_path is None:
                flat = re.sub(r"[^a-z0-9]", "", page.lower())
                for path in annotations_dir.glob("*.json"):
                    if re.sub(r"[^a-z0-9]", "", path.stem.lower()) == flat:
                        ann_path = path
                        break
            if ann_path is None:
                rows.append(
                    {
                        "label": ranked.label,
                        "case_id": case_id,
                        "error": f"missing annotation for page={page}",
                    }
                )
                continue
            payload = json.loads(ann_path.read_text(encoding="utf-8"))
            fields = parse_form_fields(payload)
            gt = _annotation_text(ann_path)
            parsed = _CASE_RE.match(case_id)
            scale = int(parsed.group("scale")) if parsed else None
            jpeg = int(parsed.group("jpeg")) if parsed else None
            severity = None
        if len(gt) < 8:
            continue
        out_rel = ranked.run.artifacts.get("output")
        if not out_rel:
            continue
        out_path = ranked.resolve_artifact(out_rel)
        if not out_path.is_file():
            continue
        prefix = metric_prefix_for_backend(getattr(engine, "backend", "paddleocr"))
        try:
            metrics = compute_ocr_consistency_metrics(
                out_path,
                out_path,
                engine=engine,
                ground_truth=gt,
                fields=fields,
            )
        except Exception as exc:
            rows.append(
                {
                    "label": ranked.label,
                    "case_id": case_id,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            continue
        rows.append(
            _metric_row(
                label=ranked.label,
                ranked=ranked,
                case_id=case_id,
                page=page,
                ann_path=ann_path,
                prefix=prefix,
                metrics=metrics,
                scale=scale,
                jpeg=jpeg,
                severity=severity,
            )
        )
        if score_input and case_id not in scored_inputs:
            input_rel = ranked.run.artifacts.get("input_normalized") or ranked.run.artifacts.get(
                "input"
            )
            if input_rel:
                input_path = ranked.resolve_artifact(str(input_rel))
                if input_path.is_file():
                    try:
                        lr_metrics = compute_ocr_consistency_metrics(
                            input_path,
                            input_path,
                            engine=engine,
                            ground_truth=gt,
                            fields=fields,
                        )
                    except Exception as exc:
                        rows.append(
                            {
                                "label": "native-lr@input",
                                "case_id": case_id,
                                "error": f"{type(exc).__name__}: {exc}",
                            }
                        )
                    else:
                        rows.append(
                            _metric_row(
                                label="native-lr@input",
                                ranked=ranked,
                                case_id=case_id,
                                page=page,
                                ann_path=ann_path,
                                prefix=prefix,
                                metrics=lr_metrics,
                                scale=scale,
                                jpeg=jpeg,
                                severity=severity,
                                model_id="native-lr",
                            )
                        )
                        scored_inputs.add(case_id)
    return rows


def _aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    usable = [r for r in rows if r.get("ocr_cer_gt") is not None]
    by_label: dict[str, list[dict[str, Any]]] = {}
    for row in usable:
        by_label.setdefault(row["label"], []).append(row)
    ranking = []
    for label, items in by_label.items():
        ranking.append(
            {
                "label": label,
                "n": len(items),
                "mean_cer": mean_metric(items, "ocr_cer_gt"),
                "mean_wer": mean_metric(items, "ocr_wer_gt"),
                "mean_digit_cer": mean_metric(items, "ocr_digit_cer"),
                "mean_field_exact": mean_metric(items, "ocr_field_exact_rate"),
            }
        )
    ranking.sort(key=lambda item: (item["mean_cer"] is None, item["mean_cer"] or 0.0))

    labels = sorted({str(row["label"]) for row in usable})
    pairwise = pairwise_wins(
        usable,
        metric="ocr_cer_gt",
        identity=("case_id",),
        direction="lower",
    )

    scale_h2h = []
    scales = sorted({int(row["scale"]) for row in usable if row.get("scale") is not None})
    for scale in scales:
        for item in pairwise_wins(
            [row for row in usable if row.get("scale") == scale],
            metric="ocr_cer_gt",
            identity=("case_id",),
            direction="lower",
            labels=labels,
        ):
            scale_h2h.append({"scale": scale, **item})

    return {"ranking": ranking, "pairwise": pairwise, "pairwise_by_scale": scale_h2h}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--annotations",
        type=Path,
        default=Path("corpus/scanned-forms-v1/source-annotations"),
    )
    parser.add_argument(
        "--engine",
        choices=("paddle", "doctr"),
        default="paddle",
        help="OCR engine (default paddle). Use doctr only in the isolated OCR2 env.",
    )
    parser.add_argument(
        "--score-input",
        action="store_true",
        help="Also OCR the LR input as a native-lr baseline (once per case).",
    )
    parser.add_argument("--lang", default="en", help="OCR language (en or fr).")
    parser.add_argument(
        "--synthetic-text-ui",
        action="store_true",
        help="Score synthetic text-ui-document-* cases against frozen renderer GT.",
    )
    args = parser.parse_args()
    annotations = args.annotations.resolve()
    if not args.synthetic_text_ui and not annotations.is_dir():
        raise SystemExit(f"Annotations directory not found: {annotations}")

    engine = resolve_ocr_engine(args.engine, lang=args.lang)
    rows: list[dict[str, Any]] = []
    scored_inputs: set[str] = set()
    for path in args.session:
        rows.extend(
            _session_rows(
                path.resolve(),
                annotations_dir=annotations,
                engine=engine,
                score_input=args.score_input,
                scored_inputs=scored_inputs,
                allow_synthetic=args.synthetic_text_ui,
            )
        )
    summary = _aggregate(rows)
    report = {
        "schema_version": 1,
        "judge": f"annotation-ocr-cer-{args.engine}",
        "engine": args.engine,
        "note": (
            f"OCR ({args.engine}) of upscaled output vs dataset annotation ground-truth text "
            "(FUNSD/XFUND form entities — not OCR-of-reference). Lower CER better."
        ),
        "annotations": str(annotations),
        "summary": summary,
        "rows": rows,
    }
    lines = [
        "# Annotation OCR ranking (dataset ground truth)",
        "",
        report["note"],
        "",
        f"Annotations: `{annotations}`",
        "",
        "## Ranking by mean CER vs annotation (lower better)",
        "",
        "| Rank | Config | n | mean CER | mean digit CER | mean field exact |",
        "|-----:|--------|--:|---------:|---------------:|-----------------:|",
    ]
    for index, item in enumerate(summary["ranking"], start=1):

        def fmt(value: float | None) -> str:
            return "—" if value is None else f"{value:.4f}"

        lines.append(
            f"| {index} | `{item['label']}` | {item['n']} | "
            f"{fmt(item['mean_cer'])} | {fmt(item.get('mean_digit_cer'))} | "
            f"{fmt(item.get('mean_field_exact'))} |"
        )
    lines += ["", "## Pairwise (lower CER wins)", ""]
    lines.append("| A | B | A wins | B wins | ties | n |")
    lines.append("|---|---|-------:|-------:|-----:|--:|")
    for item in summary["pairwise"]:
        lines.append(
            f"| `{item['a']}` | `{item['b']}` | {item['a_wins']} | {item['b_wins']} | "
            f"{item['ties']} | {item['n']} |"
        )
    lines += ["", "## Pairwise by scale", ""]
    lines.append("| scale | A | B | A wins | B wins | ties | n |")
    lines.append("|------:|---|---|-------:|-------:|-----:|--:|")
    for item in summary["pairwise_by_scale"]:
        lines.append(
            f"| {item['scale']} | `{item['a']}` | `{item['b']}` | {item['a_wins']} | "
            f"{item['b_wins']} | {item['ties']} | {item['n']} |"
        )
    markdown = "\n".join(lines) + "\n"
    write_ranking_artifacts(
        args.output,
        stem="annotation-ocr-rank",
        report=report,
        rows=rows,
        markdown=markdown,
    )
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
