#!/usr/bin/env python3
"""Fit Bradley-Terry strengths per question. Axes stay separate."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from raster_upscale.evaluation.bradley_terry import (
    PairComparison,
    fit_by_question,
    render_bradley_terry_markdown,
)
from raster_upscale.storage import write_json_atomic, write_text_atomic


def _load_comparisons(path: Path) -> list[PairComparison]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = payload.get("comparisons") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise ValueError("comparison file must be a list or {comparisons: [...]}")
    comparisons: list[PairComparison] = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("each comparison must be an object")
        comparisons.append(
            PairComparison(
                winner=str(row["winner"]),
                loser=str(row["loser"]),
                rater=str(row["rater"]),
                question=str(row["question"]),
                item_id=str(row.get("item_id") or "item"),
                tie=bool(row.get("tie", False)),
            )
        )
    return comparisons


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comparisons", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--draws", type=int, default=200)
    parser.add_argument("--seed", type=int, default=20260813)
    args = parser.parse_args()
    report = fit_by_question(
        _load_comparisons(args.comparisons.resolve()),
        draws=args.draws,
        seed=args.seed,
    )
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    write_json_atomic(out / "bradley-terry.json", report)
    write_text_atomic(out / "bradley-terry.md", render_bradley_terry_markdown(report))
    print((out / "bradley-terry.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
