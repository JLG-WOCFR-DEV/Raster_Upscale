"""Bradley-Terry fit on synthetic comparisons with a known winner."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from raster_upscale.evaluation.bradley_terry import (
    PairComparison,
    fit_bradley_terry,
    fit_by_question,
)

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "metrics" / "human_bt_model.py"


def test_known_winner_ranks_higher() -> None:
    comparisons = [
        PairComparison("seed", "lanczos", "r1", "overall", "a"),
        PairComparison("seed", "lanczos", "r1", "overall", "b"),
        PairComparison("seed", "lanczos", "r2", "overall", "a"),
        PairComparison("seed", "lanczos", "r2", "overall", "b"),
        PairComparison("seed", "lanczos", "r3", "overall", "a"),
    ]
    strengths = fit_bradley_terry(comparisons)
    assert strengths["seed"] > strengths["lanczos"]
    assert abs(sum(strengths.values()) - 1.0) < 1e-9


def test_ties_are_near_equal() -> None:
    comparisons = [
        PairComparison("seed", "lanczos", "r1", "fidelity", "a", tie=True),
        PairComparison("seed", "lanczos", "r2", "fidelity", "b", tie=True),
        PairComparison("seed", "lanczos", "r3", "fidelity", "c", tie=True),
    ]
    strengths = fit_bradley_terry(comparisons)
    assert abs(strengths["seed"] - strengths["lanczos"]) < 1e-6


def test_axes_are_not_fused() -> None:
    comparisons = [
        PairComparison("seed", "lanczos", "r1", "overall", "a"),
        PairComparison("lanczos", "seed", "r1", "fidelity", "a"),
    ]
    report = fit_by_question(comparisons, draws=20, seed=1)
    assert report["axes_fused"] is False
    by_q = {axis["question"]: axis["strengths"] for axis in report["axes"]}
    assert by_q["overall"]["seed"] > by_q["overall"]["lanczos"]
    assert by_q["fidelity"]["lanczos"] > by_q["fidelity"]["seed"]


def test_human_bt_cli(tmp_path: Path) -> None:
    payload = {
        "comparisons": [
            {
                "winner": "seed",
                "loser": "lanczos",
                "rater": "r1",
                "question": "overall",
                "item_id": "x4-1",
            },
            {
                "winner": "seed",
                "loser": "lanczos",
                "rater": "r2",
                "question": "overall",
                "item_id": "x4-1",
            },
        ]
    }
    path = tmp_path / "comparisons.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    out = tmp_path / "bt"
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--comparisons", str(path), "--output", str(out), "--draws", "16"],
        check=True,
        capture_output=True,
        text=True,
    )
    report = json.loads((out / "bradley-terry.json").read_text(encoding="utf-8"))
    assert report["axes"][0]["strengths"]["seed"] > report["axes"][0]["strengths"]["lanczos"]
    assert "overall" in proc.stdout
