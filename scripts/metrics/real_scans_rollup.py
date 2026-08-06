#!/usr/bin/env python3
"""Roll up real-scan campaigns (FUNSD EN + XFUND FR) into one lab report.

Reads existing evaluation folders + session timings. No re-inference.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def _load(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _session_timing(session_dir: Path) -> dict[str, Any]:
    session_path = session_dir / "session.json"
    if not session_path.is_file():
        return {"error": f"missing {session_path}"}
    session = json.loads(session_path.read_text(encoding="utf-8"))
    times: list[float] = []
    for result in session.get("results") or []:
        if result.get("status") != "succeeded":
            continue
        t = result.get("total_seconds")
        if t is None and result.get("run_directory"):
            run_path = session_dir / result["run_directory"] / "run.json"
            if run_path.is_file():
                run = json.loads(run_path.read_text(encoding="utf-8"))
                t = (run.get("timings") or {}).get("total_seconds")
        if t is not None:
            times.append(float(t))
    if not times:
        return {
            "session_id": session.get("session_id"),
            "model_id": session.get("model_id"),
            "n": 0,
        }
    return {
        "session_id": session.get("session_id"),
        "model_id": session.get("model_id"),
        "n": len(times),
        "mean_seconds": round(sum(times) / len(times), 3),
        "total_minutes": round(sum(times) / 60.0, 2),
        "min_seconds": round(min(times), 3),
        "max_seconds": round(max(times), 3),
    }


def _duel_line(scoreboard: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not scoreboard:
        return []
    rows = []
    for judge, duel in (scoreboard.get("seedvr2_vs_lanczos") or {}).items():
        if not duel:
            continue
        if duel["seed_wins"] > duel["lanczos_wins"]:
            verdict = "seedvr2-q8"
        elif duel["lanczos_wins"] > duel["seed_wins"]:
            verdict = "lanczos"
        else:
            verdict = "tie"
        rows.append({"judge": judge, **duel, "verdict": verdict})
    return rows


def _ocr_by_scale(matrix: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not matrix:
        return []
    for block in matrix.get("slices") or []:
        if block.get("metric_key") == "ocr_cer" or "ocr" in str(block.get("judge", "")).lower():
            return list(block.get("by_scale") or [])
    return []


def _ann_scale(ann: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not ann:
        return []
    out = []
    for item in (ann.get("summary") or {}).get("pairwise_by_scale") or []:
        # normalize labels
        a = item.get("a", "")
        a_is_seed = "seed" in a or "mflux" in a
        if a_is_seed:
            seed_wins, lanc_wins = item["a_wins"], item["b_wins"]
        else:
            seed_wins, lanc_wins = item["b_wins"], item["a_wins"]
        if seed_wins > lanc_wins:
            verdict = "seedvr2-q8"
        elif lanc_wins > seed_wins:
            verdict = "lanczos"
        else:
            verdict = "tie"
        out.append(
            {
                "scale": item["scale"],
                "seed_wins": seed_wins,
                "lanczos_wins": lanc_wins,
                "ties": item["ties"],
                "n": item["n"],
                "verdict": verdict,
            }
        )
    return out


def build_rollup(campaigns: list[dict[str, Any]]) -> dict[str, Any]:
    blocks = []
    for camp in campaigns:
        root = Path(camp["eval_dir"])
        scoreboard = _load(root / "scoreboard" / "scoreboard.json")
        matrix = _load(root / "matrix-slice" / "matrix-slice.json")
        ann = _load(root / "annotation-ocr" / "annotation-ocr-rank.json")
        timings = {}
        for role, path in (camp.get("sessions") or {}).items():
            timings[role] = _session_timing(Path(path))
        blocks.append(
            {
                "id": camp["id"],
                "title": camp.get("title") or camp["id"],
                "eval_dir": str(root),
                "language": camp.get("language", "und"),
                "scoreboard_duels": _duel_line(scoreboard),
                "ocr_by_scale": _ocr_by_scale(matrix),
                "annotation_ocr_by_scale": _ann_scale(ann),
                "timings": timings,
            }
        )
    return {
        "schema_version": 1,
        "kind": "real-scans-rollup",
        "generated_at": datetime.now(UTC).isoformat(),
        "campaigns": blocks,
        "rule": (
            "Across synthetic + FUNSD EN + XFUND FR: LPIPS→Seed, redgrad→Lanczos, "
            "OCR full-frame ×2→Lanczos, ×4→Seed."
        ),
    }


def render_md(report: dict[str, Any]) -> str:
    lines = [
        "# Real scanned documents rollup",
        "",
        report["rule"],
        "",
        f"Generated: {report['generated_at']}",
        "",
    ]
    for block in report["campaigns"]:
        lines += [
            f"## {block['title']} (`{block['id']}`, lang={block['language']})",
            "",
            f"Eval: `{block['eval_dir']}`",
            "",
            "### Scoreboard head-to-head",
            "",
            "| Judge | Seed | Lanczos | ties | n | Verdict |",
            "|-------|-----:|--------:|-----:|--:|---------|",
        ]
        for d in block["scoreboard_duels"]:
            lines.append(
                f"| `{d['judge']}` | {d['seed_wins']} | {d['lanczos_wins']} | "
                f"{d['ties']} | {d['n']} | **{d['verdict']}** |"
            )
        if block["ocr_by_scale"]:
            lines += [
                "",
                "### OCR full-frame by scale",
                "",
                "| scale | Seed | Lanczos | ties | n | Verdict |",
                "|------:|-----:|--------:|-----:|--:|---------|",
            ]
            for d in block["ocr_by_scale"]:
                lines.append(
                    f"| {d['group']} | {d['seed_wins']} | {d['lanczos_wins']} | "
                    f"{d['ties']} | {d['n']} | **{d['verdict']}** |"
                )
        if block["annotation_ocr_by_scale"]:
            lines += [
                "",
                "### Annotation-GT OCR by scale",
                "",
                "| scale | Seed | Lanczos | ties | n | Verdict |",
                "|------:|-----:|--------:|-----:|--:|---------|",
            ]
            for d in block["annotation_ocr_by_scale"]:
                lines.append(
                    f"| {d['scale']} | {d['seed_wins']} | {d['lanczos_wins']} | "
                    f"{d['ties']} | {d['n']} | **{d['verdict']}** |"
                )
        lines += ["", "### Timing (succeeded runs)", ""]
        lines.append("| Role | model | n | mean s | total min | min | max |")
        lines.append("|------|-------|--:|-------:|----------:|----:|----:|")
        for role, t in block["timings"].items():
            if t.get("n"):
                lines.append(
                    f"| {role} | `{t.get('model_id')}` | {t['n']} | {t['mean_seconds']} | "
                    f"{t['total_minutes']} | {t['min_seconds']} | {t['max_seconds']} |"
                )
            else:
                lines.append(f"| {role} | — | 0 | — | — | — | — |")
        lines.append("")

    lines += [
        "## Product rule (measured)",
        "",
        "| Need | Prefer |",
        "|------|--------|",
        "| Look / perceptual fidelity | **SeedVR2 q8** |",
        "| Document OCR after ~×2 downscale | **Lanczos** |",
        "| Document OCR after ~×4 downscale | **SeedVR2 q8** |",
        "| LR cycle / no invented detail | **Lanczos** |",
        "| Throughput (no MLX) | **Lanczos** (~100× faster here) |",
        "",
        "See `docs/engine-selection.md`.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    root = Path.cwd()
    campaigns = [
        {
            "id": "scanned-forms-v1",
            "title": "FUNSD English scanned forms",
            "language": "en",
            "eval_dir": root / "evaluations/campaigns/scanned-forms-v1",
            "sessions": {
                "seedvr2-q8": root
                / "benchmarks/mflux-seedvr2-scanned-forms-q8/20260805T105016Z_mflux-seedvr2-3b_7945d1d9",
                "lanczos": root
                / "benchmarks/lanczos-scanned-forms/20260805T104950Z_lanczos_045b382e",
            },
        },
        {
            "id": "scanned-forms-fr-v1",
            "title": "XFUND French scanned forms",
            "language": "fr",
            "eval_dir": root / "evaluations/campaigns/scanned-forms-fr-v1",
            "sessions": {
                "seedvr2-q8": root
                / "benchmarks/mflux-seedvr2-scanned-forms-fr-q8/20260805T114036Z_mflux-seedvr2-3b_dd9f546f",
                "lanczos": root
                / "benchmarks/lanczos-scanned-forms-fr/20260805T114016Z_lanczos_e7027788",
            },
        },
    ]
    report = build_rollup(campaigns)
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "real-scans-rollup.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    md = render_md(report)
    (out / "real-scans-rollup.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
