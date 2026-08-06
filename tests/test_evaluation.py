from __future__ import annotations

import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from raster_upscale.benchmark.runner import BenchmarkRunner
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.evaluation.builder import EvaluationBuilder, validate_evaluation_directory
from raster_upscale.evaluation.schema import EvaluationAnswerKey, EvaluationSubmission
from raster_upscale.evaluation.summary import summarize_submissions


def _make_sessions(tmp_path: Path) -> tuple[Path, Path]:
    _, corpus_path = generate_smoke_corpus(
        tmp_path / "corpus",
        cases_per_family=1,
        include_technical=False,
    )
    runner = BenchmarkRunner()
    _, first = runner.run(
        corpus_manifest=corpus_path,
        model_id="lanczos",
        output_root=tmp_path / "benchmarks-a",
        device="cpu",
        dtype="uint8",
        seed=7,
        parameters={},
        limit=1,
    )
    _, second = runner.run(
        corpus_manifest=corpus_path,
        model_id="worker-reference-persistent",
        output_root=tmp_path / "benchmarks-b",
        device="cpu",
        dtype="uint8",
        seed=7,
        parameters={},
        limit=1,
    )
    return first, second


def test_blind_evaluation_build_validate_and_summarize(tmp_path: Path) -> None:
    first, second = _make_sessions(tmp_path)
    evaluation, directory = EvaluationBuilder().create(
        session_directories=[first, second],
        output_directory=tmp_path / "evaluation",
        random_seed=123,
        locale="fr",
    )

    assert len(evaluation.items) == 4  # full image plus three fixed ROIs
    assert validate_evaluation_directory(directory) == []
    viewer = (directory / "index.html").read_text(encoding="utf-8")
    assert "lanczos" not in viewer
    assert "worker-reference-persistent" not in viewer
    with zipfile.ZipFile(directory / "evaluator-package.zip", "r") as package:
        assert "answer-key.json" not in package.namelist()
        assert {"evaluation.json", "index.html", "README.txt"}.issubset(package.namelist())

    answer_key = EvaluationAnswerKey.model_validate_json(
        (directory / "answer-key.json").read_text(encoding="utf-8")
    )
    assert {entry.model_id for entry in answer_key.source_sessions} == {
        "lanczos",
        "worker-reference-persistent",
    }

    vote_payload = {
        "schema_version": 1,
        "evaluation_id": evaluation.evaluation_id,
        "evaluator_id": "tester",
        "exported_at": datetime.now(UTC).isoformat(),
        "answers": [
            {
                "item_id": item.item_id,
                "responses": {question.id: "left" for question in evaluation.questions},
                "note": "",
            }
            for item in evaluation.items
        ],
    }
    votes = tmp_path / "votes.json"
    votes.write_text(json.dumps(vote_payload), encoding="utf-8")
    EvaluationSubmission.model_validate_json(votes.read_text(encoding="utf-8"))

    summary, summary_directory = summarize_submissions(
        evaluation_directory=directory,
        submission_paths=[votes],
        output_directory=tmp_path / "summary",
    )
    assert summary["submission_count"] == 1
    assert (summary_directory / "evaluation-summary.html").is_file()
    assert (summary_directory / "evaluation-summary.csv").is_file()
    overall_fidelity = [
        row
        for row in summary["model_scores"]
        if row["scope"] == "overall" and row["question_id"] == "fidelity"
    ]
    assert sum(row["wins"] for row in overall_fidelity) == len(evaluation.items)
    assert sum(row["losses"] for row in overall_fidelity) == len(evaluation.items)


def test_same_model_sessions_receive_distinct_comparison_labels(tmp_path: Path) -> None:
    _, corpus_path = generate_smoke_corpus(
        tmp_path / "corpus",
        cases_per_family=1,
        include_technical=False,
    )
    runner = BenchmarkRunner()
    sessions = []
    for index in range(2):
        _, directory = runner.run(
            corpus_manifest=corpus_path,
            model_id="lanczos",
            output_root=tmp_path / f"benchmarks-{index}",
            device="cpu",
            dtype="uint8",
            seed=index,
            parameters={},
            limit=1,
        )
        sessions.append(directory)

    _, evaluation_directory = EvaluationBuilder().create(
        session_directories=sessions,
        output_directory=tmp_path / "same-model-evaluation",
        include_rois=False,
    )
    answer_key = EvaluationAnswerKey.model_validate_json(
        (evaluation_directory / "answer-key.json").read_text(encoding="utf-8")
    )
    labels = [source.comparison_label for source in answer_key.source_sessions]
    assert len(set(labels)) == 2
    assert all(label.startswith("lanczos@") for label in labels)
