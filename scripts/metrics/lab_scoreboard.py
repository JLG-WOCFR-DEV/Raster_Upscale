#!/usr/bin/env python3
"""Consolidate automatic-judge reports into one lab scoreboard.

Reads existing OCR / LPIPS / ROI / face rank JSON reports (no recompute).
Produces scoreboard.json, scoreboard.md, and optional CSV. Human votes optional.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from raster_upscale.metrics.registry import MetricDirection, default_metric_registry


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _config_family(label: str) -> str:
    """Collapse session-qualified labels into config families for head-to-head."""
    base = label.split("@", 1)[0]
    if base.startswith("mflux-seedvr2"):
        if "-q8" in base or base.endswith("q8"):
            return "seedvr2-q8"
        if "-q4" in base:
            return "seedvr2-q4"
        return "seedvr2"
    if base == "lanczos":
        return "lanczos"
    return base


def _pairwise_from_report(report: dict[str, Any]) -> list[dict[str, Any]]:
    summary = report.get("summary") or {}
    for key in ("pairwise", "pairwise_lpips", "pairwise_cosine", "pairwise_face"):
        items = summary.get(key)
        if items:
            return list(items)
    return []


def _ranking_from_report(report: dict[str, Any]) -> list[dict[str, Any]]:
    summary = report.get("summary") or {}
    return list(summary.get("ranking") or [])


def _family_head_to_head(
    pairwise: list[dict[str, Any]],
    *,
    lower_wins: bool,
) -> list[dict[str, Any]]:
    """Aggregate pairwise session rows into config-family vs family tallies."""
    # key: (family_a, family_b) with family_a < family_b lexicographically
    buckets: dict[tuple[str, str], dict[str, int]] = {}
    for item in pairwise:
        a = _config_family(str(item.get("a", "")))
        b = _config_family(str(item.get("b", "")))
        if not a or not b or a == b:
            continue
        a_wins = int(item.get("a_wins") or 0)
        b_wins = int(item.get("b_wins") or 0)
        ties = int(item.get("ties") or 0)
        # If labels are inverted vs sorted key, swap wins
        if a > b:
            a, b = b, a
            a_wins, b_wins = b_wins, a_wins
        key = (a, b)
        bucket = buckets.setdefault(key, {"a_wins": 0, "b_wins": 0, "ties": 0, "n": 0})
        bucket["a_wins"] += a_wins
        bucket["b_wins"] += b_wins
        bucket["ties"] += ties
        bucket["n"] += a_wins + b_wins + ties
    rows = []
    for (a, b), counts in sorted(buckets.items()):
        n = counts["n"]
        if n == 0:
            continue
        rows.append(
            {
                "a": a,
                "b": b,
                "a_wins": counts["a_wins"],
                "b_wins": counts["b_wins"],
                "ties": counts["ties"],
                "n": n,
                "lower_is_better": lower_wins,
            }
        )
    return rows


def _ingest_report(path: Path) -> dict[str, Any]:
    report = _load_json(path)
    judge = str(report.get("judge") or path.stem)
    registry = default_metric_registry()
    profile = registry.profile_for_judge(judge)
    if profile is None:
        raise ValueError(f"judge {judge!r} has no registered benchmark profile")
    metric = registry.primary_metric(profile)
    lower_wins = metric.direction is MetricDirection.LOWER
    ranking = _ranking_from_report(report)
    pairwise = _pairwise_from_report(report)
    return {
        "source": str(path),
        "judge": judge,
        "note": report.get("note"),
        "profile_id": profile.id,
        "primary_metric": metric.model_dump(mode="json"),
        "profile_analysis": report.get("profile_analysis"),
        "lower_is_better": lower_wins,
        "ranking": ranking,
        "pairwise": pairwise,
        "family_head_to_head": _family_head_to_head(pairwise, lower_wins=lower_wins),
    }


def _seedvr2_vs_lanczos_line(h2h: list[dict[str, Any]]) -> dict[str, Any] | None:
    for row in h2h:
        families = {row["a"], row["b"]}
        seed = next((f for f in families if f.startswith("seedvr2")), None)
        if seed and "lanczos" in families:
            if row["a"] == seed:
                return {
                    "seed": seed,
                    "seed_wins": row["a_wins"],
                    "lanczos_wins": row["b_wins"],
                    "ties": row["ties"],
                    "n": row["n"],
                }
            return {
                "seed": seed,
                "seed_wins": row["b_wins"],
                "lanczos_wins": row["a_wins"],
                "ties": row["ties"],
                "n": row["n"],
            }
    return None


def _render_md(board: dict[str, Any]) -> str:
    lines = [
        "# Lab automatic scoreboard",
        "",
        board.get("note") or "Consolidated automatic judges (no recompute).",
        "",
        "## SeedVR2 vs Lanczos (family roll-up)",
        "",
        "| Judge | Seed wins | Lanczos wins | ties | n | Verdict |",
        "|-------|----------:|-------------:|-----:|--:|---------|",
    ]
    for block in board["judges"]:
        duel = _seedvr2_vs_lanczos_line(block["family_head_to_head"])
        if not duel:
            lines.append(f"| `{block['judge']}` | — | — | — | — | no paired data |")
            continue
        if duel["seed_wins"] > duel["lanczos_wins"]:
            verdict = f"**{duel['seed']}**"
        elif duel["lanczos_wins"] > duel["seed_wins"]:
            verdict = "**lanczos**"
        else:
            verdict = "tie"
        lines.append(
            f"| `{block['judge']}` | {duel['seed_wins']} | {duel['lanczos_wins']} | "
            f"{duel['ties']} | {duel['n']} | {verdict} |"
        )

    lines += ["", "## Per-judge rankings", ""]
    for block in board["judges"]:
        lines += [f"### `{block['judge']}`", ""]
        if block.get("note"):
            lines += [str(block["note"]), ""]
        lines += [
            f"Profile: `{block['profile_id']}` · primary metric: "
            f"`{block['primary_metric']['id']}`.",
            "",
        ]
        direction = "lower better" if block["lower_is_better"] else "higher better"
        lines += [f"Direction: **{direction}**.", ""]
        analysis = block.get("profile_analysis") or {}
        pareto = analysis.get("pareto") or {}
        if pareto.get("front"):
            front = ", ".join(f"`{label}`" for label in pareto["front"])
            lines += [f"Pareto front (no implicit weighting): {front}", ""]
        ranking = block.get("ranking") or []
        if not ranking:
            lines += ["_(no ranking rows)_", ""]
            continue
        # Dynamic columns from first row
        sample = ranking[0]
        metric_keys = [
            k
            for k in sample
            if k not in {"label", "n"} and not k.startswith("_")
        ]
        header = "| Rank | Config | n | " + " | ".join(metric_keys) + " |"
        sep = "|-----:|--------|--:|" + "|".join(["------:" for _ in metric_keys]) + "|"
        lines += [header, sep]
        for index, item in enumerate(ranking, start=1):
            cells = []
            for key in metric_keys:
                value = item.get(key)
                if value is None:
                    cells.append("—")
                elif isinstance(value, float):
                    cells.append(f"{value:.4f}")
                else:
                    cells.append(str(value))
            lines.append(
                f"| {index} | `{item.get('label', '?')}` | {item.get('n', '—')} | "
                + " | ".join(cells)
                + " |"
            )
        lines.append("")

        h2h = block.get("family_head_to_head") or []
        if h2h:
            lines += [
                "Family head-to-head:",
                "",
                "| A | B | A wins | B wins | ties | n |",
                "|---|---|-------:|-------:|-----:|--:|",
            ]
            for row in h2h:
                lines.append(
                    f"| `{row['a']}` | `{row['b']}` | {row['a_wins']} | {row['b_wins']} | "
                    f"{row['ties']} | {row['n']} |"
                )
            lines.append("")

        lines += [f"Source: `{block['source']}`", ""]

    lines += [
        "## Sources",
        "",
    ]
    for block in board["judges"]:
        lines.append(f"- `{block['source']}` · judge=`{block['judge']}`")
    lines.append("")
    return "\n".join(lines)


def _discover_default_reports(root: Path) -> list[Path]:
    patterns = [
        "evaluations/**/ocr-rank.json",
        "evaluations/**/lpips-rank.json",
        "evaluations/**/roi-rank.json",
        "evaluations/**/face-rank.json",
        "evaluations/**/face-artifact-rank.json",
        "evaluations/**/redgradation-rank.json",
        "evaluations/**/annotation-ocr-rank.json",
    ]
    found: list[Path] = []
    for pattern in patterns:
        found.extend(sorted(root.glob(pattern)))
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report",
        type=Path,
        action="append",
        default=[],
        help="Path to a rank JSON report (repeatable). If omitted, discover under evaluations/.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Output directory for scoreboard.md / .json / .csv",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path.cwd(),
        help="Repo root for default discovery (default: cwd)",
    )
    parser.add_argument(
        "--include",
        action="append",
        default=[],
        help="Only include reports whose path contains this substring (repeatable)",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        help="Exclude reports whose path contains this substring (repeatable)",
    )
    args = parser.parse_args()
    root = args.root.resolve()
    paths = [p.resolve() for p in args.report] if args.report else _discover_default_reports(root)
    if args.include:
        paths = [p for p in paths if any(s in str(p) for s in args.include)]
    if args.exclude:
        paths = [p for p in paths if not any(s in str(p) for s in args.exclude)]
    # Prefer the richest OCR/LPIPS reports when many exist: keep all unless excluded.
    # Drop empty discovery.
    paths = [p for p in paths if p.is_file()]
    if not paths:
        raise SystemExit("No judge reports found. Pass --report or generate rank JSON first.")

    judges = [_ingest_report(path) for path in paths]
    board: dict[str, Any] = {
        "schema_version": 1,
        "kind": "lab-auto-scoreboard",
        "note": (
            "Consolidated automatic judges from existing rank JSON. "
            "No human votes required. Family roll-up collapses session-qualified labels "
            "(e.g. mflux-seedvr2-3b-q8@…) into config families (seedvr2-q8, lanczos)."
        ),
        "judges": judges,
        "seedvr2_vs_lanczos": {
            block["judge"]: _seedvr2_vs_lanczos_line(block["family_head_to_head"])
            for block in judges
        },
    }

    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "scoreboard.json").write_text(
        json.dumps(board, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    md = _render_md(board)
    (out / "scoreboard.md").write_text(md, encoding="utf-8")

    # Flat CSV of family head-to-head rows
    flat: list[dict[str, Any]] = []
    for block in judges:
        for row in block.get("family_head_to_head") or []:
            flat.append(
                {
                    "judge": block["judge"],
                    "source": block["source"],
                    **row,
                }
            )
    if flat:
        fields = list(flat[0].keys())
        with (out / "scoreboard.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(flat)

    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
