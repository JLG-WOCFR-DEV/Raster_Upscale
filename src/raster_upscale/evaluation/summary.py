from __future__ import annotations

import csv
import html
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from raster_upscale.evaluation.coverage import EvaluationCoverage
from raster_upscale.evaluation.protocol import (
    EvaluationProtocol,
    protocol_collection_status,
    verify_protocol,
)
from raster_upscale.evaluation.schema import (
    EvaluationAnswerKey,
    EvaluationRecord,
    EvaluationSubmission,
    VoteChoice,
)
from raster_upscale.storage import write_json_atomic


class SubmissionError(ValueError):
    """Raised when an exported blind-evaluation submission is invalid."""


def summarize_submissions(
    *,
    evaluation_directory: Path,
    submission_paths: list[Path],
    output_directory: Path,
    overwrite: bool = False,
    protocol_path: Path | None = None,
) -> tuple[dict[str, Any], Path]:
    if not submission_paths:
        raise SubmissionError("At least one vote submission is required")
    root = evaluation_directory.resolve()
    evaluation = EvaluationRecord.model_validate_json(
        (root / "evaluation.json").read_text(encoding="utf-8")
    )
    answer_key = EvaluationAnswerKey.model_validate_json(
        (root / "answer-key.json").read_text(encoding="utf-8")
    )
    if answer_key.evaluation_id != evaluation.evaluation_id:
        raise SubmissionError("answer-key.json does not match evaluation.json")

    submissions = [_load_submission(path, evaluation) for path in submission_paths]
    evaluator_ids = [submission.evaluator_id.strip().casefold() for submission in submissions]
    if any(not identifier for identifier in evaluator_ids) or len(set(evaluator_ids)) != len(
        evaluator_ids
    ):
        raise SubmissionError("Each evaluator must have one unique nonblank id and one submission")
    collection = None
    protocol = None
    if protocol_path is not None:
        protocol = EvaluationProtocol.model_validate_json(protocol_path.read_bytes())
        verify_protocol(protocol, root)
        coverage = EvaluationCoverage.model_validate_json((root / "coverage.json").read_bytes())
        collection = protocol_collection_status(protocol, evaluation, submissions, coverage)
    summary, rows = _aggregate(evaluation, answer_key, submissions)
    if collection is not None:
        summary["protocol"] = collection
        summary["interpretation"]["warning"] += (
            f" Local protocol: {collection['status']}; "
            f"{len(collection['complete_evaluators'])}/{len(collection['expected_evaluators'])} "
            "declared evaluators complete. Independent humans and a trusted timestamp are not verified."
        )
    destination = output_directory.resolve()
    if destination.exists() and any(destination.iterdir()) and not overwrite:
        raise SubmissionError(f"Summary directory is not empty: {destination}")
    destination.mkdir(parents=True, exist_ok=True)
    if protocol is not None:
        write_json_atomic(
            destination / "evaluation-protocol.json", protocol.model_dump(mode="json")
        )
    summary_path = destination / "evaluation-summary.json"
    csv_path = destination / "evaluation-summary.csv"
    html_path = destination / "evaluation-summary.html"
    write_json_atomic(summary_path, summary)
    _write_csv(csv_path, rows)
    html_path.write_text(_render_html(summary, rows), encoding="utf-8")
    return summary, destination


def _load_submission(path: Path, evaluation: EvaluationRecord) -> EvaluationSubmission:
    try:
        submission = EvaluationSubmission.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SubmissionError(f"Invalid vote submission {path}: {exc}") from exc
    if submission.evaluation_id != evaluation.evaluation_id:
        raise SubmissionError(f"Submission {path} belongs to another evaluation")
    item_ids = {item.item_id for item in evaluation.items}
    question_ids = {question.id for question in evaluation.questions}
    seen: set[str] = set()
    for answer in submission.answers:
        if answer.item_id not in item_ids:
            raise SubmissionError(f"Submission {path} contains unknown item {answer.item_id}")
        if answer.item_id in seen:
            raise SubmissionError(f"Submission {path} repeats item {answer.item_id}")
        seen.add(answer.item_id)
        unknown_questions = set(answer.responses) - question_ids
        if unknown_questions:
            raise SubmissionError(
                f"Submission {path} contains unknown question(s): "
                + ", ".join(sorted(unknown_questions))
            )
    return submission


def _aggregate(
    evaluation: EvaluationRecord,
    answer_key: EvaluationAnswerKey,
    submissions: list[EvaluationSubmission],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    candidate_to_model = {
        source.candidate_id: source.comparison_label for source in answer_key.source_sessions
    }
    counters: dict[tuple[str, str, str], dict[str, float]] = defaultdict(_empty_counter)
    pair_counters: dict[tuple[str, str, str, str], dict[str, float]] = defaultdict(
        _empty_pair_counter
    )
    response_counts: dict[str, int] = defaultdict(int)

    for submission in submissions:
        answer_map = {answer.item_id: answer for answer in submission.answers}
        for item in evaluation.items:
            answer = answer_map.get(item.item_id)
            if answer is None:
                continue
            left_model = candidate_to_model[item.left.candidate_id]
            right_model = candidate_to_model[item.right.candidate_id]
            pair = tuple(sorted((left_model, right_model)))
            for question in evaluation.questions:
                choice = answer.responses.get(question.id)
                if choice is None:
                    continue
                response_counts[question.id] += 1
                scopes = ("overall", item.family)
                for scope in scopes:
                    _apply_choice(
                        counters[(scope, question.id, left_model)],
                        counters[(scope, question.id, right_model)],
                        choice,
                    )
                pair_key = (item.family, question.id, pair[0], pair[1])
                _apply_pair_choice(
                    pair_counters[pair_key],
                    choice,
                    left_model=left_model,
                    right_model=right_model,
                    first_model=pair[0],
                )

    rows: list[dict[str, Any]] = []
    for (scope, question_id, model_id), values in sorted(counters.items()):
        comparisons = values["wins"] + values["losses"] + values["ties"]
        score = values["wins"] + 0.5 * values["ties"]
        rows.append(
            {
                "scope": scope,
                "question_id": question_id,
                "model_id": model_id,
                "comparisons": int(comparisons),
                "wins": int(values["wins"]),
                "losses": int(values["losses"]),
                "ties": int(values["ties"]),
                "skips": int(values["skips"]),
                "score": round(score, 3),
                "score_rate": round(score / comparisons, 6) if comparisons else None,
            }
        )

    pairwise = []
    for (family, question_id, first, second), values in sorted(pair_counters.items()):
        pairwise.append(
            {
                "family": family,
                "question_id": question_id,
                "first_model": first,
                "second_model": second,
                "first_wins": int(values["first_wins"]),
                "second_wins": int(values["second_wins"]),
                "ties": int(values["ties"]),
                "skips": int(values["skips"]),
            }
        )

    summary = {
        "schema_version": 1,
        "evaluation_id": evaluation.evaluation_id,
        "generated_at": datetime.now(UTC).isoformat(),
        "submission_count": len(submissions),
        "evaluators": [submission.evaluator_id for submission in submissions],
        "question_response_counts": dict(sorted(response_counts.items())),
        "model_scores": rows,
        "pairwise": pairwise,
        "interpretation": {
            "score": "wins + 0.5 * ties",
            "score_rate": "score / non-skipped comparisons",
            "warning": "Descriptive only; no confidence interval or significance test is implied.",
        },
    }
    return summary, rows


def _empty_counter() -> dict[str, float]:
    return {"wins": 0.0, "losses": 0.0, "ties": 0.0, "skips": 0.0}


def _empty_pair_counter() -> dict[str, float]:
    return {"first_wins": 0.0, "second_wins": 0.0, "ties": 0.0, "skips": 0.0}


def _apply_choice(
    left: dict[str, float],
    right: dict[str, float],
    choice: VoteChoice,
) -> None:
    if choice is VoteChoice.LEFT:
        left["wins"] += 1
        right["losses"] += 1
    elif choice is VoteChoice.RIGHT:
        right["wins"] += 1
        left["losses"] += 1
    elif choice is VoteChoice.TIE:
        left["ties"] += 1
        right["ties"] += 1
    else:
        left["skips"] += 1
        right["skips"] += 1


def _apply_pair_choice(
    counter: dict[str, float],
    choice: VoteChoice,
    *,
    left_model: str,
    right_model: str,
    first_model: str,
) -> None:
    if choice is VoteChoice.TIE:
        counter["ties"] += 1
    elif choice is VoteChoice.SKIP:
        counter["skips"] += 1
    else:
        winner = left_model if choice is VoteChoice.LEFT else right_model
        counter["first_wins" if winner == first_model else "second_wins"] += 1


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = [
        "scope",
        "question_id",
        "model_id",
        "comparisons",
        "wins",
        "losses",
        "ties",
        "skips",
        "score",
        "score_rate",
    ]
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _score_rate_cell(score_rate: float | None) -> str:
    if score_rate is None:
        return ""
    return f"{100 * score_rate:.1f}%"


def _render_html(summary: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    overall_rows = [row for row in rows if row["scope"] == "overall"]
    table_rows = "\n".join(
        "<tr>"
        f"<td>{html.escape(str(row['question_id']))}</td>"
        f"<td>{html.escape(str(row['model_id']))}</td>"
        f"<td>{row['comparisons']}</td>"
        f"<td>{row['wins']}</td>"
        f"<td>{row['losses']}</td>"
        f"<td>{row['ties']}</td>"
        f"<td>{row['skips']}</td>"
        f"<td>{_score_rate_cell(row['score_rate'])}</td></tr>"
        for row in overall_rows
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Raster_Upscale evaluation summary</title>
<style>
:root{{color-scheme:light dark;font-family:ui-sans-serif,system-ui,sans-serif}}body{{margin:0;padding:24px;background:#f6f6f4;color:#171717}}main{{max-width:1180px;margin:auto}}.card{{background:#fff;border:1px solid #d8d7d2;border-radius:8px;padding:18px;margin:14px 0}}table{{width:100%;border-collapse:collapse}}th,td{{padding:9px;border-bottom:1px solid #ddd;text-align:left}}th{{font-size:12px;color:#666}}code{{word-break:break-all}}@media(prefers-color-scheme:dark){{body{{background:#141414;color:#eee}}.card{{background:#1d1d1d;border-color:#393936}}th,td{{border-color:#393936}}th{{color:#aaa}}}}
</style></head><body><main>
<h1>Blind A/B evaluation summary</h1>
<div class="card"><strong>Evaluation</strong><br><code>{html.escape(str(summary["evaluation_id"]))}</code><p>{summary["submission_count"]} submission(s). Scores are descriptive: wins + half of ties.</p></div>
<p>{html.escape(str(summary["interpretation"]["warning"]))}</p>
<div class="card"><table><thead><tr><th>Question</th><th>Model</th><th>Comparisons</th><th>Wins</th><th>Losses</th><th>Ties</th><th>Skips</th><th>Score rate</th></tr></thead><tbody>{table_rows}</tbody></table></div>
</main></body></html>"""
