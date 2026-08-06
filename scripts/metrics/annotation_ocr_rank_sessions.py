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
import csv
import json
import re
from pathlib import Path
from typing import Any

from raster_upscale.metrics.ocr import compute_ocr_consistency_metrics, get_default_ocr_engine

_CASE_RE = re.compile(
    r"^(?:funsd|xfund-fr)-(?P<page>.+)-s(?P<scale>\d+)-j(?P<jpeg>\d+)$"
)


def _label(session: dict[str, Any]) -> str:
    model = str(session.get("model_id", "unknown"))
    params = session.get("parameters") or {}
    q = params.get("quantize_bits")
    sid = str(session.get("session_id") or "")[-8:]
    base = f"{model}-q{q}" if model.startswith("mflux") and q is not None else model
    return f"{base}@{sid}" if sid else base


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


def _session_rows(
    session_dir: Path,
    *,
    annotations_dir: Path,
    engine: Any,
) -> list[dict[str, Any]]:
    session = json.loads((session_dir / "session.json").read_text(encoding="utf-8"))
    label = _label(session)
    rows: list[dict[str, Any]] = []
    for result in session.get("results", []):
        if result.get("status") != "succeeded" or not result.get("run_directory"):
            continue
        case_id = str(result.get("case_id") or "")
        page = _page_from_case(case_id)
        if not page:
            continue
        # FUNSD files use original stem with possible underscores; try variants
        candidates = [
            annotations_dir / f"{page}.json",
            annotations_dir / f"{page.replace('-', '_')}.json",
            annotations_dir / f"{page.replace('_', '-')}.json",
        ]
        # also match inventory-style zero-padded ids
        ann_path = next((p for p in candidates if p.is_file()), None)
        if ann_path is None:
            # fuzzy: any annotation whose stem equals page ignoring separators
            flat = re.sub(r"[^a-z0-9]", "", page.lower())
            for path in annotations_dir.glob("*.json"):
                if re.sub(r"[^a-z0-9]", "", path.stem.lower()) == flat:
                    ann_path = path
                    break
        if ann_path is None:
            rows.append(
                {
                    "label": label,
                    "case_id": case_id,
                    "error": f"missing annotation for page={page}",
                }
            )
            continue
        gt = _annotation_text(ann_path)
        if len(gt) < 8:
            continue
        run_dir = session_dir / result["run_directory"]
        run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        out_rel = (run.get("artifacts") or {}).get("output")
        if not out_rel:
            continue
        out_path = run_dir / out_rel
        if not out_path.is_file():
            continue
        try:
            metrics = compute_ocr_consistency_metrics(
                out_path,
                out_path,  # unused when ground_truth set
                engine=engine,
                ground_truth=gt,
            )
        except Exception as exc:
            rows.append(
                {
                    "label": label,
                    "case_id": case_id,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            continue
        parsed = _CASE_RE.match(case_id)
        rows.append(
            {
                "label": label,
                "session_id": session.get("session_id"),
                "model_id": session.get("model_id"),
                "case_id": case_id,
                "family": result.get("family"),
                "page": page,
                "scale": int(parsed.group("scale")) if parsed else None,
                "jpeg": int(parsed.group("jpeg")) if parsed else None,
                "annotation_file": ann_path.name,
                "ocr_cer_gt": metrics.get("ocr_cer"),
                "ocr_wer_gt": metrics.get("ocr_wer"),
                "ocr_reference_chars": metrics.get("ocr_reference_chars"),
                "ocr_output_chars": metrics.get("ocr_output_chars"),
                "ocr_reference_source": metrics.get("ocr_reference_source"),
            }
        )
    return rows


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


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
                "mean_cer": _mean([float(i["ocr_cer_gt"]) for i in items]),
                "mean_wer": _mean(
                    [float(i["ocr_wer_gt"]) for i in items if i.get("ocr_wer_gt") is not None]
                ),
            }
        )
    ranking.sort(key=lambda item: (item["mean_cer"] is None, item["mean_cer"] or 0.0))

    by_case: dict[str, dict[str, float]] = {}
    for row in usable:
        by_case.setdefault(str(row["case_id"]), {})[row["label"]] = float(row["ocr_cer_gt"])
    labels = sorted({r["label"] for r in usable})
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
                    {"a": a, "b": b, "a_wins": a_wins, "b_wins": b_wins, "ties": ties, "n": n}
                )

    scale_buckets: dict[int, dict[str, dict[str, float]]] = {}
    for row in usable:
        if row.get("scale") is None:
            continue
        scale_buckets.setdefault(int(row["scale"]), {}).setdefault(
            str(row["case_id"]), {}
        )[row["label"]] = float(row["ocr_cer_gt"])
    scale_h2h = []
    for scale, cases in sorted(scale_buckets.items()):
        for i, a in enumerate(labels):
            for b in labels[i + 1 :]:
                a_wins = b_wins = ties = 0
                for scores in cases.values():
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
                    scale_h2h.append(
                        {
                            "scale": scale,
                            "a": a,
                            "b": b,
                            "a_wins": a_wins,
                            "b_wins": b_wins,
                            "ties": ties,
                            "n": n,
                        }
                    )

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
    args = parser.parse_args()
    annotations = args.annotations.resolve()
    if not annotations.is_dir():
        raise SystemExit(f"Annotations directory not found: {annotations}")

    engine = get_default_ocr_engine()
    rows: list[dict[str, Any]] = []
    for path in args.session:
        rows.extend(_session_rows(path.resolve(), annotations_dir=annotations, engine=engine))
    summary = _aggregate(rows)
    report = {
        "schema_version": 1,
        "judge": "annotation-ocr-cer",
        "note": (
            "OCR of upscaled output vs dataset annotation ground-truth text "
            "(FUNSD/XFUND form entities — not OCR-of-reference). Lower CER better."
        ),
        "annotations": str(annotations),
        "summary": summary,
        "rows": rows,
    }
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "annotation-ocr-rank.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if rows:
        fields = sorted({k for row in rows for k in row})
        with (out / "annotation-ocr-rank.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)

    lines = [
        "# Annotation OCR ranking (dataset ground truth)",
        "",
        report["note"],
        "",
        f"Annotations: `{annotations}`",
        "",
        "## Ranking by mean CER vs annotation (lower better)",
        "",
        "| Rank | Config | n | mean CER | mean WER |",
        "|-----:|--------|--:|---------:|---------:|",
    ]
    for index, item in enumerate(summary["ranking"], start=1):

        def fmt(value: float | None) -> str:
            return "—" if value is None else f"{value:.4f}"

        lines.append(
            f"| {index} | `{item['label']}` | {item['n']} | "
            f"{fmt(item['mean_cer'])} | {fmt(item['mean_wer'])} |"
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
    (out / "annotation-ocr-rank.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print((out / "annotation-ocr-rank.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
