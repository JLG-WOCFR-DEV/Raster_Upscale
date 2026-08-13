"""Assemble a stratified document gate. No global product score is emitted."""

from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

_CASE_RE = re.compile(
    r"^(?P<source>.+)-s(?P<scale>\d+)"
    r"(?:-j(?P<jpeg>\d+))?"
    r"(?:-sev(?P<severity>mild|moderate|severe))?"
    r"(?:-m(?P<medoid>\d+))?$"
)


class DocumentGateError(ValueError):
    """Raised when a document-gate request would collapse strata."""


def parse_document_case(case_id: str) -> dict[str, Any] | None:
    match = _CASE_RE.match(str(case_id))
    if not match:
        return None
    jpeg_raw = match.group("jpeg")
    return {
        "source": match.group("source"),
        "scale": int(match.group("scale")),
        "jpeg": int(jpeg_raw) if jpeg_raw is not None else None,
        "severity": match.group("severity"),
        "kind": "synthetic" if match.group("severity") else "real",
    }


def _engine_family(label: str) -> str:
    base = str(label).split("@", 1)[0]
    if base.startswith("mflux-seedvr2"):
        return "seedvr2-q8"
    if base == "lanczos":
        return "lanczos"
    if base in {"identity", "native-lr", "restore-1x"}:
        return "native-lr"
    return base


def _load_rank(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _tail_mean(values: list[float], *, lower_is_better: bool) -> dict[str, float | int]:
    if not values:
        return {"n": 0, "mean": 0.0}
    ordered = sorted(values, reverse=lower_is_better)
    count = max(1, math.ceil(len(values) * 0.1))
    tail = ordered[:count]
    return {"n": len(tail), "mean": sum(tail) / len(tail)}


def build_document_gate(
    sources: list[dict[str, Any]],
    *,
    metric_key: str = "ocr_cer_gt",
    lower_is_better: bool = True,
) -> dict[str, Any]:
    """Build per-stratum H2H tables. Refuses a single overall winner."""
    if not sources:
        raise DocumentGateError("document gate requires at least one rank source")

    # stratum -> case -> engine -> value
    buckets: dict[tuple[Any, ...], dict[str, dict[str, float]]] = defaultdict(
        lambda: defaultdict(dict)
    )
    skipped = 0
    for source in sources:
        language = str(source["language"])
        ocr = str(source["ocr"])
        kind = str(source.get("kind") or "real")
        report = source.get("report") or _load_rank(Path(source["path"]))
        for row in report.get("rows") or []:
            if row.get("error"):
                skipped += 1
                continue
            parsed = parse_document_case(str(row.get("case_id") or ""))
            if not parsed:
                skipped += 1
                continue
            value = row.get(metric_key)
            if value is None:
                skipped += 1
                continue
            engine = _engine_family(str(row.get("label") or ""))
            severity = parsed["severity"] or (f"jpeg{parsed['jpeg']}" if parsed["jpeg"] else "unspecified")
            key = (
                language,
                ocr,
                parsed["kind"] if kind == "auto" else kind,
                parsed["scale"],
                severity,
            )
            buckets[key][str(row["case_id"])][engine] = float(value)

    strata: list[dict[str, Any]] = []
    for key, cases in sorted(buckets.items(), key=lambda item: str(item[0])):
        language, ocr, kind, scale, severity = key
        seed_wins = lanczos_wins = ties = 0
        seed_vals: list[float] = []
        lanc_vals: list[float] = []
        for scores in cases.values():
            if "seedvr2-q8" not in scores or "lanczos" not in scores:
                continue
            seed_v = scores["seedvr2-q8"]
            lanc_v = scores["lanczos"]
            seed_vals.append(seed_v)
            lanc_vals.append(lanc_v)
            if lower_is_better:
                seed_better = seed_v < lanc_v
                lanc_better = lanc_v < seed_v
            else:
                seed_better = seed_v > lanc_v
                lanc_better = lanc_v > seed_v
            if seed_better:
                seed_wins += 1
            elif lanc_better:
                lanczos_wins += 1
            else:
                ties += 1
        if seed_wins + lanczos_wins + ties == 0:
            continue
        if seed_wins > lanczos_wins:
            verdict = "seedvr2-q8"
        elif lanczos_wins > seed_wins:
            verdict = "lanczos"
        else:
            verdict = "tie"
        strata.append(
            {
                "language": language,
                "ocr": ocr,
                "kind": kind,
                "scale": scale,
                "severity": severity,
                "seed_wins": seed_wins,
                "lanczos_wins": lanczos_wins,
                "ties": ties,
                "n": seed_wins + lanczos_wins + ties,
                "mean_seed": sum(seed_vals) / len(seed_vals),
                "mean_lanczos": sum(lanc_vals) / len(lanc_vals),
                "verdict": verdict,
                "worst_decile": {
                    "seedvr2-q8": _tail_mean(seed_vals, lower_is_better=lower_is_better),
                    "lanczos": _tail_mean(lanc_vals, lower_is_better=lower_is_better),
                },
            }
        )

    agreement = _ocr_agreement(strata)
    return {
        "schema_version": 1,
        "kind": "document-gate",
        "metric_key": metric_key,
        "lower_is_better": lower_is_better,
        "skipped_rows": skipped,
        "global_aggregate_forbidden": True,
        "strata": strata,
        "ocr_agreement": agreement,
        "limitations": [
            "Claims are valid only inside a named stratum.",
            "No overall winner is defined or permitted.",
            "Native LR (no upscale) is absent until scored explicitly.",
            "Synthetic R10 severities appear only when those ranks are supplied.",
            "Exploratory / uncalibrated OCR. Not a product badge.",
        ],
    }


def _ocr_agreement(strata: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_cell: dict[tuple[Any, ...], dict[str, str]] = defaultdict(dict)
    for item in strata:
        cell = (item["language"], item["kind"], item["scale"], item["severity"])
        by_cell[cell][item["ocr"]] = item["verdict"]
    rows = []
    for cell, verdicts in sorted(by_cell.items(), key=lambda item: str(item[0])):
        if len(verdicts) < 2:
            continue
        values = list(verdicts.values())
        rows.append(
            {
                "language": cell[0],
                "kind": cell[1],
                "scale": cell[2],
                "severity": cell[3],
                "verdicts": verdicts,
                "agree": len(set(values)) == 1,
            }
        )
    return rows


def render_document_gate_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Document gate v1",
        "",
        "Strata are language × OCR × real/synthetic × scale × severity.",
        "**No global aggregate.** A single winner would be a protocol violation.",
        "",
        f"Metric: `{report['metric_key']}` "
        f"({'lower better' if report['lower_is_better'] else 'higher better'}).",
        "",
        "## Strata",
        "",
        "| lang | OCR | kind | scale | severity | Seed | Lanczos | ties | n | verdict |",
        "|------|-----|------|------:|----------|-----:|--------:|-----:|--:|---------|",
    ]
    for item in report.get("strata") or []:
        lines.append(
            f"| {item['language']} | `{item['ocr']}` | {item['kind']} | {item['scale']} | "
            f"{item['severity']} | {item['seed_wins']} | {item['lanczos_wins']} | "
            f"{item['ties']} | {item['n']} | **{item['verdict']}** |"
        )
    lines += ["", "## OCR agreement (same cell, different engine)", ""]
    agreement = report.get("ocr_agreement") or []
    if not agreement:
        lines.append("Not enough overlapping OCR engines to compare.")
    else:
        lines += [
            "| lang | kind | scale | severity | agree |",
            "|------|------|------:|----------|-------|",
        ]
        for item in agreement:
            lines.append(
                f"| {item['language']} | {item['kind']} | {item['scale']} | "
                f"{item['severity']} | {'yes' if item['agree'] else 'no'} |"
            )
    lines += ["", "## Limitations", ""]
    for note in report.get("limitations") or []:
        lines.append(f"- {note}")
    lines.append("")
    return "\n".join(lines)
