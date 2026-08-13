"""Bradley-Terry strengths per question. Axes are never fused."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass(frozen=True)
class PairComparison:
    winner: str
    loser: str
    rater: str
    question: str
    item_id: str
    tie: bool = False


def fit_bradley_terry(
    comparisons: list[PairComparison],
    *,
    max_iter: int = 200,
    tol: float = 1e-8,
) -> dict[str, float]:
    """MM fit. Ties count as half a win for each side. Strengths sum to 1."""
    if not comparisons:
        return {}
    players: set[str] = set()
    wins: dict[tuple[str, str], float] = defaultdict(float)
    for item in comparisons:
        players.add(item.winner)
        players.add(item.loser)
        if item.tie:
            wins[(item.winner, item.loser)] += 0.5
            wins[(item.loser, item.winner)] += 0.5
        else:
            wins[(item.winner, item.loser)] += 1.0
    names = sorted(players)
    index = {name: position for position, name in enumerate(names)}
    size = len(names)
    strength = np.ones(size, dtype=np.float64) / size
    win_matrix = np.zeros((size, size), dtype=np.float64)
    for (winner, loser), count in wins.items():
        win_matrix[index[winner], index[loser]] = count
    games = win_matrix + win_matrix.T
    for _ in range(max_iter):
        previous = strength.copy()
        updated = np.zeros(size, dtype=np.float64)
        for i in range(size):
            denom = 0.0
            for j in range(size):
                if i == j or games[i, j] == 0:
                    continue
                denom += games[i, j] / (strength[i] + strength[j])
            wins_i = float(win_matrix[i].sum())
            updated[i] = wins_i / denom if denom > 0 else strength[i]
        total = float(updated.sum())
        strength = updated / total if total > 0 else previous
        if float(np.max(np.abs(strength - previous))) < tol:
            break
    return {name: float(strength[index[name]]) for name in names}


def bootstrap_grouped(
    comparisons: list[PairComparison],
    *,
    draws: int = 200,
    seed: int = 20260813,
) -> dict[str, dict[str, float]]:
    """Resample raters, then their items. Returns 2.5/97.5 percentiles per player."""
    if not comparisons:
        return {}
    by_rater: dict[str, list[PairComparison]] = defaultdict(list)
    for item in comparisons:
        by_rater[item.rater].append(item)
    raters = list(by_rater)
    rng = np.random.default_rng(seed)
    samples: dict[str, list[float]] = defaultdict(list)
    for _ in range(draws):
        drawn: list[PairComparison] = []
        for rater_index in rng.integers(0, len(raters), size=len(raters)):
            drawn.extend(by_rater[raters[int(rater_index)]])
        fitted = fit_bradley_terry(drawn)
        for name, value in fitted.items():
            samples[name].append(value)
    intervals: dict[str, dict[str, float]] = {}
    for name, values in samples.items():
        array = np.asarray(values, dtype=np.float64)
        intervals[name] = {
            "p025": float(np.quantile(array, 0.025)),
            "p975": float(np.quantile(array, 0.975)),
            "mean": float(array.mean()),
        }
    return intervals


def fit_by_question(
    comparisons: list[PairComparison],
    *,
    draws: int = 200,
    seed: int = 20260813,
) -> dict[str, Any]:
    questions = sorted({item.question for item in comparisons})
    axes: list[dict[str, Any]] = []
    for question in questions:
        subset = [item for item in comparisons if item.question == question]
        strengths = fit_bradley_terry(subset)
        intervals = bootstrap_grouped(subset, draws=draws, seed=seed)
        axes.append(
            {
                "question": question,
                "n": len(subset),
                "raters": sorted({item.rater for item in subset}),
                "strengths": strengths,
                "intervals": intervals,
            }
        )
    return {
        "schema_version": 1,
        "kind": "bradley-terry",
        "axes_fused": False,
        "axes": axes,
        "limitations": [
            "Axes stay separate. Do not average fidelity, detail, artifacts, and overall.",
            "This fit is not S4 and does not unlock G4 or commercial claims.",
        ],
    }


def render_bradley_terry_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Bradley-Terry (per question)",
        "",
        "Axes are **not** fused. Eligibility for S4 / G4 is not implied.",
        "",
    ]
    for axis in report.get("axes") or []:
        lines += [
            f"## Question `{axis['question']}` · n={axis['n']}",
            "",
            "| Player | strength | 2.5% | 97.5% |",
            "|--------|---------:|-----:|------:|",
        ]
        intervals = axis.get("intervals") or {}
        for name, value in sorted(
            (axis.get("strengths") or {}).items(),
            key=lambda item: item[1],
            reverse=True,
        ):
            band = intervals.get(name) or {}
            lines.append(
                f"| `{name}` | {value:.4f} | "
                f"{band.get('p025', float('nan')):.4f} | "
                f"{band.get('p975', float('nan')):.4f} |"
            )
        lines.append("")
    return "\n".join(lines)
