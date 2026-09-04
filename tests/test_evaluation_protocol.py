from __future__ import annotations

import json
import shutil
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from typer.testing import CliRunner

from raster_upscale.benchmark.runner import BenchmarkRunner
from raster_upscale.cli import app
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.evaluation.builder import EvaluationBuilder, validate_evaluation_directory
from raster_upscale.evaluation.coverage import EvaluationCoverage
from raster_upscale.evaluation.protocol import (
    EvaluationProtocol,
    register_protocol,
    verify_protocol,
)
from raster_upscale.evaluation.schema import EvaluationRecord
from raster_upscale.evaluation.summary import SubmissionError, summarize_submissions

ROSTER = ["fixture-rater-1", "fixture-rater-2", "fixture-rater-3"]


@pytest.fixture(scope="module")
def source_evaluation(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("protocol-fixture")
    _, corpus = generate_smoke_corpus(root / "corpus", cases_per_family=1, include_technical=False)
    sessions = []
    for index in range(2):
        _, directory = BenchmarkRunner().run(
            corpus_manifest=corpus,
            model_id="lanczos",
            output_root=root / f"runs-{index}",
            device="cpu",
            dtype="uint8",
            seed=index,
            parameters={},
            limit=3,
        )
        sessions.append(directory)
    # Deliberate fixture failure: it must be accounted for, not silently disappear.
    session_file = sessions[1] / "session.json"
    document = json.loads(session_file.read_text())
    document["results"][1].update(
        status="failed", run_directory=None, run_id=None, error="fixture failure"
    )
    session_file.write_text(json.dumps(document))
    _, directory = EvaluationBuilder().create(
        session_directories=sessions,
        output_directory=root / "evaluation",
        include_rois=False,
    )
    return directory


@pytest.fixture
def evaluation(tmp_path: Path, source_evaluation: Path) -> Path:
    return Path(shutil.copytree(source_evaluation, tmp_path / "evaluation"))


def register(evaluation: Path, output: Path, **overrides: object) -> EvaluationProtocol:
    return register_protocol(
        **{
            "evaluation_directory": evaluation,
            "output_path": output,
            "expected_evaluators": ROSTER,
            "primary_question": "fidelity",
            "recruitment_protocol": "Fixture only: three independent test identities, no human study.",
            "display_protocol": "Fixture only: common display and zoom instructions.",
            **overrides,
        }
    )


def votes(evaluation: Path, destination: Path, evaluator: str, *, choice: str = "left") -> Path:
    """Synthetic ballots exercise code only; they are not study evidence."""
    record = EvaluationRecord.model_validate_json((evaluation / "evaluation.json").read_bytes())
    destination.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "evaluation_id": record.evaluation_id,
                "evaluator_id": evaluator,
                "exported_at": datetime.now(UTC).isoformat(),
                "answers": [
                    {
                        "item_id": item.item_id,
                        "responses": {question.id: choice for question in record.questions},
                    }
                    for item in record.items
                ],
            }
        )
    )
    return destination


def test_protocol_freezes_package_and_reports_collection_and_exclusions(
    tmp_path: Path, evaluation: Path
) -> None:
    protocol_file = tmp_path / "protocol.json"
    protocol = register(evaluation, protocol_file)
    assert EvaluationProtocol.model_validate_json(protocol_file.read_bytes()) == protocol
    verify_protocol(protocol, evaluation)
    coverage = EvaluationCoverage.model_validate_json((evaluation / "coverage.json").read_bytes())
    assert len(coverage.cases) == 3
    excluded = [case for case in coverage.cases if not case.included]
    assert len(excluded) == 1
    assert excluded[0].reason == "not-successful-in-all-sessions"
    assert "failed" in excluded[0].candidate_statuses.values()
    with zipfile.ZipFile(evaluation / "evaluator-package.zip") as archive:
        assert "coverage.json" not in archive.namelist()
        assert "answer-key.json" not in archive.namelist()
    ballots = [
        votes(evaluation, tmp_path / f"{index}.json", rater) for index, rater in enumerate(ROSTER)
    ]
    interim, _ = summarize_submissions(
        evaluation_directory=evaluation,
        submission_paths=ballots[:1],
        output_directory=tmp_path / "interim",
        protocol_path=protocol_file,
    )
    assert interim["protocol"]["status"] == "collecting"
    assert interim["protocol"]["missing_evaluators"] == ROSTER[1:]
    final, directory = summarize_submissions(
        evaluation_directory=evaluation,
        submission_paths=ballots,
        output_directory=tmp_path / "summary",
        protocol_path=protocol_file,
    )
    assert final["protocol"]["status"] == "collection-complete"
    assert final["protocol"]["included_cases"] == 2
    assert len(final["protocol"]["excluded_cases"]) == 1
    assert not final["protocol"]["commercial_claims_qualified"]
    assert not final["protocol"]["independent_humans_verified"]
    assert (
        EvaluationProtocol.model_validate_json(
            (directory / "evaluation-protocol.json").read_bytes()
        )
        == protocol
    )
    assert "3/3 declared evaluators complete" in (directory / "evaluation-summary.html").read_text()


@pytest.mark.parametrize(
    "artifact", ["evaluation.json", "answer-key.json", "coverage.json", "evaluator-package.zip"]
)
def test_bound_artifact_changes_are_rejected_before_summary_creation(
    tmp_path: Path, evaluation: Path, artifact: str
) -> None:
    protocol_file = tmp_path / "protocol.json"
    register(evaluation, protocol_file)
    ballot = votes(evaluation, tmp_path / "votes.json", ROSTER[0])
    path = evaluation / artifact
    path.write_bytes(path.read_bytes() + b"\n")
    destination = tmp_path / "not-created"
    with pytest.raises(ValueError, match="changed since"):
        summarize_submissions(
            evaluation_directory=evaluation,
            submission_paths=[ballot],
            output_directory=destination,
            protocol_path=protocol_file,
        )
    assert not destination.exists()


@pytest.mark.parametrize(
    "roster", [["a", "b"], ["a", "A", "b"], ["a", "b", "anonymous"], ["a", "b", " "]]
)
def test_protocol_requires_three_distinct_named_evaluators(
    tmp_path: Path, evaluation: Path, roster: list[str]
) -> None:
    path = tmp_path / "protocol.json"
    with pytest.raises(ValueError):
        register(evaluation, path, expected_evaluators=roster)
    assert not path.exists()


def test_protocol_cannot_be_overwritten_or_edited_silently(
    tmp_path: Path, evaluation: Path
) -> None:
    path = tmp_path / "protocol.json"
    register(evaluation, path)
    content = path.read_bytes()
    with pytest.raises(FileExistsError):
        register(evaluation, path)
    assert path.read_bytes() == content
    payload = json.loads(content)
    payload["primary_question"] = "detail"
    with pytest.raises(ValueError, match="identity mismatch"):
        EvaluationProtocol.model_validate(payload)


@pytest.mark.parametrize("with_protocol", [False, True])
def test_same_rater_cannot_count_twice(
    tmp_path: Path, evaluation: Path, with_protocol: bool
) -> None:
    path = tmp_path / "protocol.json"
    if with_protocol:
        register(evaluation, path)
    ballots = [
        votes(evaluation, tmp_path / f"votes-{i}.json", name)
        for i, name in enumerate([ROSTER[0], ROSTER[0].upper()])
    ]
    with pytest.raises(SubmissionError, match="one unique nonblank id"):
        summarize_submissions(
            evaluation_directory=evaluation,
            submission_paths=ballots,
            output_directory=tmp_path / "summary",
            protocol_path=path if with_protocol else None,
        )
    assert not (tmp_path / "summary").exists()


@pytest.mark.parametrize("mutation", ["unknown-rater", "pre-registration", "future", "naive"])
def test_unregistered_and_badly_dated_votes_are_refused(
    tmp_path: Path, evaluation: Path, mutation: str
) -> None:
    path = tmp_path / "protocol.json"
    protocol = register(evaluation, path)
    ballot = votes(evaluation, tmp_path / "votes.json", ROSTER[0])
    payload = json.loads(ballot.read_text())
    if mutation == "unknown-rater":
        payload["evaluator_id"] = "undeclared"
    else:
        date = {
            "pre-registration": protocol.registered_at - timedelta(seconds=1),
            "future": datetime.now(UTC) + timedelta(days=1),
            "naive": datetime.now(UTC).replace(tzinfo=None),
        }[mutation]
        payload["exported_at"] = date.isoformat()
    ballot.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="undeclared evaluator|after local protocol"):
        summarize_submissions(
            evaluation_directory=evaluation,
            submission_paths=[ballot],
            output_directory=tmp_path / "summary",
            protocol_path=path,
        )


def test_partial_and_abstaining_votes_do_not_become_quality_claims(
    tmp_path: Path, evaluation: Path
) -> None:
    path = tmp_path / "protocol.json"
    register(evaluation, path)
    ballots = [
        votes(evaluation, tmp_path / f"{i}.json", rater, choice="skip")
        for i, rater in enumerate(ROSTER)
    ]
    first = json.loads(ballots[0].read_text())
    del first["answers"][0]["responses"]["fidelity"]
    ballots[0].write_text(json.dumps(first))
    report, _ = summarize_submissions(
        evaluation_directory=evaluation,
        submission_paths=ballots,
        output_directory=tmp_path / "summary",
        protocol_path=path,
    )
    assert report["protocol"]["status"] == "collecting"
    assert report["protocol"]["missing_responses"] == 1
    assert report["protocol"]["incomplete_evaluators"] == [ROSTER[0]]
    assert report["protocol"]["abstentions"] > 0
    assert all(row["score_rate"] is None for row in report["model_scores"])


def test_registration_refuses_a_different_packaged_manifest(
    tmp_path: Path, evaluation: Path
) -> None:
    package = evaluation / "evaluator-package.zip"
    with zipfile.ZipFile(package) as archive:
        contents = {name: archive.read(name) for name in archive.namelist()}
    packaged = json.loads(contents["evaluation.json"])
    packaged["questions"][0]["label"] = "A different question with the same evaluation id"
    contents["evaluation.json"] = json.dumps(packaged).encode()
    with zipfile.ZipFile(package, "w") as archive:
        for name, content in contents.items():
            archive.writestr(name, content)
    assert any(
        "differs from the organizer" in error for error in validate_evaluation_directory(evaluation)
    )
    with pytest.raises(ValueError, match="invalid evaluation"):
        register(evaluation, tmp_path / "protocol.json")


def test_case_filter_is_explicit_and_preserves_failure_accounting(
    tmp_path: Path,
    source_evaluation: Path,
) -> None:
    original = EvaluationRecord.model_validate_json(
        (source_evaluation / "evaluation.json").read_bytes()
    )
    sessions = [next((source_evaluation.parent / f"runs-{i}").iterdir()) for i in range(2)]
    evaluation, directory = EvaluationBuilder().create(
        session_directories=sessions,
        output_directory=tmp_path / "filtered",
        include_rois=False,
        case_ids=[original.items[0].case_id],
    )
    coverage = EvaluationCoverage.model_validate_json((directory / "coverage.json").read_bytes())
    assert len(evaluation.items) == 1
    assert sum(case.reason == "filtered" for case in coverage.cases) == 2
    assert sum("failed" in case.candidate_statuses.values() for case in coverage.cases) == 1
    assert validate_evaluation_directory(directory) == []


def test_inconsistent_case_coverage_prevents_registration(tmp_path: Path, evaluation: Path) -> None:
    path = evaluation / "coverage.json"
    payload = json.loads(path.read_text())
    excluded = next(case for case in payload["cases"] if not case["included"])
    excluded["reason"] = "no-common-view"
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="hides an unsuccessful case"):
        register(evaluation, tmp_path / "protocol.json")


def test_protocol_cli_register_and_summarize(tmp_path: Path, evaluation: Path) -> None:
    protocol = tmp_path / "protocol.json"
    result = CliRunner().invoke(
        app,
        [
            "evaluation",
            "preregister",
            "--evaluation",
            str(evaluation),
            "--output",
            str(protocol),
            "--evaluator",
            ROSTER[0],
            "--evaluator",
            ROSTER[1],
            "--evaluator",
            ROSTER[2],
            "--recruitment",
            "Fixture roster, not human recruitment.",
            "--display",
            "Fixture common display conditions.",
            "--json",
        ],
    )
    assert result.exit_code == 0, result.output
    response = json.loads(result.stdout)
    assert response["command"] == "evaluation.preregister"
    assert response["result"]["expected_evaluators"] == 3
    ballot = votes(evaluation, tmp_path / "votes.json", ROSTER[0])
    result = CliRunner().invoke(
        app,
        [
            "evaluation",
            "summarize",
            "--evaluation",
            str(evaluation),
            "--protocol",
            str(protocol),
            "--votes",
            str(ballot),
            "--output",
            str(tmp_path / "summary"),
            "--json",
        ],
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["result"]["protocol"]["status"] == "collecting"
