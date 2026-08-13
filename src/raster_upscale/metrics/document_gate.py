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


def _mean(values: list[float] | None) -> float | None:
    if not values:
        return None
    return sum(values) / len(values)


def _better(left: float, right: float, *, lower_is_better: bool) -> int:
    if left == right:
        return 0
    if lower_is_better:
        return 1 if left < right else -1
    return 1 if left > right else -1


def _duel(
    cases: dict[str, dict[str, float]],
    engine_a: str,
    engine_b: str,
    *,
    lower_is_better: bool,
) -> dict[str, Any]:
    a_wins = b_wins = ties = 0
    for scores in cases.values():
        if engine_a not in scores or engine_b not in scores:
            continue
        cmp = _better(scores[engine_a], scores[engine_b], lower_is_better=lower_is_better)
        if cmp > 0:
            a_wins += 1
        elif cmp < 0:
            b_wins += 1
        else:
            ties += 1
    n = a_wins + b_wins + ties
    if n == 0:
        verdict = "missing"
    elif a_wins > b_wins:
        verdict = engine_a
    elif b_wins > a_wins:
        verdict = engine_b
    else:
        verdict = "tie"
    return {
        "a": engine_a,
        "b": engine_b,
        "a_wins": a_wins,
        "b_wins": b_wins,
        "ties": ties,
        "n": n,
        "verdict": verdict,
    }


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
        duel = _duel(cases, "seedvr2-q8", "lanczos", lower_is_better=lower_is_better)
        if duel["n"] == 0:
            continue
        native_lanczos = _duel(cases, "lanczos", "native-lr", lower_is_better=lower_is_better)
        native_seed = _duel(cases, "seedvr2-q8", "native-lr", lower_is_better=lower_is_better)
        values_by_engine: dict[str, list[float]] = defaultdict(list)
        for scores in cases.values():
            for engine, value in scores.items():
                values_by_engine[engine].append(value)
        strata.append(
            {
                "language": language,
                "ocr": ocr,
                "kind": kind,
                "scale": scale,
                "severity": severity,
                "seed_wins": duel["a_wins"],
                "lanczos_wins": duel["b_wins"],
                "ties": duel["ties"],
                "n": duel["n"],
                "mean_seed": _mean(values_by_engine.get("seedvr2-q8")),
                "mean_lanczos": _mean(values_by_engine.get("lanczos")),
                "mean_native_lr": _mean(values_by_engine.get("native-lr")),
                "verdict": duel["verdict"],
                "vs_native_lr": {
                    "lanczos": native_lanczos,
                    "seedvr2-q8": native_seed,
                },
                "worst_decile": {
                    engine: _tail_mean(values, lower_is_better=lower_is_better)
                    for engine, values in sorted(values_by_engine.items())
                },
            }
        )

    agreement = _ocr_agreement(strata)
    return {
        "schema_version": 2,
        "kind": "document-gate",
        "metric_key": metric_key,
        "lower_is_better": lower_is_better,
        "skipped_rows": skipped,
        "global_aggregate_forbidden": True,
        "judge": "ocr-task",
        "strata": strata,
        "ocr_agreement": agreement,
        "limitations": [
            "Claims are valid only inside a named stratum.",
            "No overall winner is defined or permitted.",
            "OCR is the document-task judge (CER / digit CER / field presence).",
            "OCR does not replace human preference, look, or artifact votes.",
            "Field exact is page-presence of the normalized GT string, not per-box crop OCR.",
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
        "| lang | OCR | kind | scale | severity | Seed vs Lanczos | n | vs LR Lanczos | vs LR Seed |",
        "|------|-----|------|------:|----------|-----------------|--:|---------------|------------|",
    ]
    for item in report.get("strata") or []:
        native = item.get("vs_native_lr") or {}
        lanczos_lr = (native.get("lanczos") or {}).get("verdict", "—")
        seed_lr = (native.get("seedvr2-q8") or {}).get("verdict", "—")
        lines.append(
            f"| {item['language']} | `{item['ocr']}` | {item['kind']} | {item['scale']} | "
            f"{item['severity']} | **{item['verdict']}** ({item['seed_wins']}-{item['lanczos_wins']}) | "
            f"{item['n']} | {lanczos_lr} | {seed_lr} |"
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
