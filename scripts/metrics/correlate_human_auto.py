#!/usr/bin/env python3
"""Correlate blind human votes with automatic reference metrics for one evaluation.

Uses answer-key + vote submission + completed benchmark sessions. Produces JSON/CSV/Markdown.
Descriptive only — no significance testing.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from raster_upscale.evaluation.schema import (
    EvaluationAnswerKey,
    EvaluationRecord,
    EvaluationSubmission,
    VoteChoice,
)


def _load_session_metrics(session_directory: Path) -> dict[str, dict[str, float]]:
    session = json.loads((session_directory / "session.json").read_text(encoding="utf-8"))
    by_case: dict[str, dict[str, float]] = {}
    for result in session.get("results", []):
        case_id = result.get("case_id")
        metrics = result.get("quality_metrics") or {}
        if not case_id:
            continue
        by_case[case_id] = {
            key: float(value)
            for key, value in metrics.items()
            if isinstance(value, (int, float)) and not isinstance(value, bool)
        }
    return by_case


def _preferred_model(
    choice: VoteChoice,
    left_model: str,
    right_model: str,
) -> str | None:
    if choice is VoteChoice.LEFT:
        return left_model
    if choice is VoteChoice.RIGHT:
        return right_model
    if choice is VoteChoice.TIE:
        return "tie"
    return None


def correlate(
    *,
    evaluation_directory: Path,
    votes_path: Path,
    session_roots: list[Path],
) -> dict[str, Any]:
    root = evaluation_directory.resolve()
    evaluation = EvaluationRecord.model_validate_json(
        (root / "evaluation.json").read_text(encoding="utf-8")
    )
    answer_key = EvaluationAnswerKey.model_validate_json(
        (root / "answer-key.json").read_text(encoding="utf-8")
    )
    submission = EvaluationSubmission.model_validate_json(
        votes_path.read_text(encoding="utf-8")
    )
    if submission.evaluation_id != evaluation.evaluation_id:
        raise ValueError("votes evaluation_id does not match evaluation.json")

    candidate_to_model = {
        item.candidate_id: item.model_id for item in answer_key.source_sessions
    }
    model_to_session = {
        item.model_id: item.session_id for item in answer_key.source_sessions
    }
    session_metrics: dict[str, dict[str, dict[str, float]]] = {}
    for session_root in session_roots:
        for session_id in model_to_session.values():
            path = session_root / session_id
            if path.is_dir() and (path / "session.json").is_file():
                session_metrics[session_id] = _load_session_metrics(path)
    # Also accept direct session directories.
    for session_root in session_roots:
        if (session_root / "session.json").is_file():
            session_id = json.loads((session_root / "session.json").read_text())["session_id"]
            session_metrics[session_id] = _load_session_metrics(session_root)

    items_by_id = {item.item_id: item for item in evaluation.items}
    answers_by_id = {answer.item_id: answer for answer in submission.answers}

    rows: list[dict[str, Any]] = []
    for item_id, answer in answers_by_id.items():
        item = items_by_id[item_id]
        left_model = candidate_to_model[item.left.candidate_id]
        right_model = candidate_to_model[item.right.candidate_id]
        left_session = model_to_session[left_model]
        right_session = model_to_session[right_model]
        left_m = session_metrics.get(left_session, {}).get(item.case_id, {})
        right_m = session_metrics.get(right_session, {}).get(item.case_id, {})

        for question_id, choice in answer.responses.items():
            preferred = _preferred_model(choice, left_model, right_model)
            row: dict[str, Any] = {
                "item_id": item_id,
                "case_id": item.case_id,
                "family": item.family,
                "view_id": item.view_id,
                "question_id": question_id,
                "choice": choice.value,
                "preferred_model": preferred,
                "left_model": left_model,
                "right_model": right_model,
            }
            for key in (
                "reference_psnr_db",
                "reference_ssim",
                "reference_lpips_alex",
                "reference_dists",
                "reference_mae_rgb",
            ):
                lv = left_m.get(key)
                rv = right_m.get(key)
                row[f"left_{key}"] = lv
                row[f"right_{key}"] = rv
                if lv is None or rv is None:
                    row[f"auto_pref_{key}"] = None
                    row[f"agree_{key}"] = None
                    continue
                # Higher-better metrics
                if key in {"reference_psnr_db", "reference_ssim"}:
                    auto_pref = left_model if lv > rv else right_model if rv > lv else "tie"
                else:
                    # Lower-better (error/dissimilarity)
                    auto_pref = left_model if lv < rv else right_model if rv < lv else "tie"
                row[f"auto_pref_{key}"] = auto_pref
                if preferred in {None, "tie"} or choice is VoteChoice.SKIP:
                    row[f"agree_{key}"] = None
                else:
                    row[f"agree_{key}"] = auto_pref == preferred
            rows.append(row)

    agreement: dict[str, dict[str, Any]] = {}
    for metric in (
        "reference_psnr_db",
        "reference_ssim",
        "reference_lpips_alex",
        "reference_dists",
        "reference_mae_rgb",
    ):
        key = f"agree_{metric}"
        usable = [row for row in rows if row.get(key) is not None]
        if not usable:
            agreement[metric] = {"n": 0, "agree": 0, "rate": None}
            continue
        agree = sum(1 for row in usable if row[key])
        agreement[metric] = {
            "n": len(usable),
            "agree": agree,
            "rate": round(agree / len(usable), 4),
        }

    by_family: dict[str, dict[str, Any]] = {}
    for family in sorted({row["family"] for row in rows}):
        fam_rows = [row for row in rows if row["family"] == family]
        fam_agreement: dict[str, Any] = {}
        for metric in ("reference_psnr_db", "reference_ssim", "reference_lpips_alex"):
            key = f"agree_{metric}"
            usable = [row for row in fam_rows if row.get(key) is not None]
            if not usable:
                fam_agreement[metric] = None
            else:
                fam_agreement[metric] = round(
                    sum(1 for row in usable if row[key]) / len(usable), 4
                )
        by_family[family] = fam_agreement

    # Per-case overall preference (human) vs metric deltas (seed - lanczos style)
    case_summary: list[dict[str, Any]] = []
    cases = sorted({row["case_id"] for row in rows})
    for case_id in cases:
        case_rows = [
            row
            for row in rows
            if row["case_id"] == case_id and row["question_id"] == "overall"
            and row["preferred_model"] not in {None, "tie"}
        ]
        if not case_rows:
            case_rows = [
                row
                for row in rows
                if row["case_id"] == case_id
                and row["preferred_model"] not in {None, "tie"}
            ]
        if not case_rows:
            continue
        votes = defaultdict(int)
        for row in case_rows:
            votes[row["preferred_model"]] += 1
        human_pref = max(votes.items(), key=lambda item: item[1])[0]
        sample = case_rows[0]
        # Recover metrics for both models from left/right depending on placement.
        models: dict[str, dict[str, float | None]] = {}
        for side, model_key in (("left", sample["left_model"]), ("right", sample["right_model"])):
            models[model_key] = {
                "psnr": sample.get(f"{side}_reference_psnr_db"),
                "ssim": sample.get(f"{side}_reference_ssim"),
                "lpips": sample.get(f"{side}_reference_lpips_alex"),
                "dists": sample.get(f"{side}_reference_dists"),
            }
        case_summary.append(
            {
                "case_id": case_id,
                "family": sample["family"],
                "human_pref": human_pref,
                "human_vote_counts": dict(votes),
                "models": models,
            }
        )

    return {
        "schema_version": 1,
        "evaluation_id": evaluation.evaluation_id,
        "evaluator_id": submission.evaluator_id,
        "answer_count": len(submission.answers),
        "row_count": len(rows),
        "agreement_with_human": agreement,
        "agreement_by_family": by_family,
        "case_summary": case_summary,
        "rows": rows,
        "note": (
            "Agreement is descriptive only (single rater possible). "
            "auto_pref uses higher-better for PSNR/SSIM and lower-better for LPIPS/DISTS/MAE."
        ),
    }


def _write_markdown(report: dict[str, Any], path: Path) -> None:
    lines = [
        f"# Human vs automatic metrics · {report['evaluation_id']}",
        "",
        f"Evaluator: `{report['evaluator_id']}` · rows: {report['row_count']}",
        "",
        report["note"],
        "",
        "## Agreement rate (auto preference matches human preference)",
        "",
        "| Metric | Agree | n | rate |",
        "|--------|------:|--:|-----:|",
    ]
    for metric, stats in report["agreement_with_human"].items():
        rate = stats["rate"]
        rate_s = "—" if rate is None else f"{rate:.1%}"
        lines.append(f"| {metric} | {stats['agree']} | {stats['n']} | {rate_s} |")
    lines += ["", "## Agreement by family (selected metrics)", ""]
    lines.append("| Family | PSNR | SSIM | LPIPS |")
    lines.append("|--------|-----:|-----:|------:|")
    for family, stats in report["agreement_by_family"].items():
        def fmt(key: str, family_stats: dict = stats) -> str:
            value = family_stats.get(key)
            return "—" if value is None else f"{value:.0%}"

        lines.append(
            f"| {family} | {fmt('reference_psnr_db')} | {fmt('reference_ssim')} | "
            f"{fmt('reference_lpips_alex')} |"
        )
    lines += ["", "## Per-case human preference", ""]
    lines.append("| Case | Family | Human pref |")
    lines.append("|------|--------|------------|")
    for item in report["case_summary"]:
        lines.append(f"| {item['case_id']} | {item['family']} | {item['human_pref']} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluation", type=Path, required=True)
    parser.add_argument("--votes", type=Path, required=True)
    parser.add_argument(
        "--session-root",
        type=Path,
        action="append",
        default=[],
        help="Directory containing session folders, or a session directory itself",
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    session_roots = args.session_root or [
        Path("benchmarks/mflux-seedvr2-expanded-q8"),
        Path("benchmarks/lanczos-expanded-mac"),
    ]
    report = correlate(
        evaluation_directory=args.evaluation,
        votes_path=args.votes,
        session_roots=session_roots,
    )
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    (output / "human-auto-correlation.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    # CSV of rows
    rows = report["rows"]
    if rows:
        fieldnames = list(rows[0].keys())
        csv_path = output / "human-auto-correlation.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
    _write_markdown(report, output / "human-auto-correlation.md")
    print(f"Wrote {output}")
    for metric, stats in report["agreement_with_human"].items():
        print(metric, stats)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
