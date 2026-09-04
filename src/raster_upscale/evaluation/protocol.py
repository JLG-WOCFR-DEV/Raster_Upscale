"""Local, content-bound exploratory voting protocols; never a trusted timestamp."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import AwareDatetime, Field, field_validator, model_validator

from raster_upscale.evaluation.builder import validate_evaluation_directory
from raster_upscale.evaluation.coverage import EvaluationCoverage
from raster_upscale.evaluation.schema import EvaluationRecord, EvaluationSubmission, StrictModel
from raster_upscale.image.io import sha256_file
from raster_upscale.storage import write_json_atomic

_BOUND_FILES = ("evaluation.json", "answer-key.json", "evaluator-package.zip", "coverage.json")
_RATER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def _identity(payload: dict[str, Any]) -> str:
    content = {key: value for key, value in payload.items() if key != "protocol_id"}
    return hashlib.sha256(
        json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


class EvaluationProtocol(StrictModel):
    schema_version: Literal[1] = 1
    kind: Literal["evaluation-protocol"] = "evaluation-protocol"
    protocol_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    registered_at: AwareDatetime
    evaluation_id: str
    scope: Literal["exploratory-fixed-evaluation"] = "exploratory-fixed-evaluation"
    trusted_timestamp: Literal[False] = False
    commercial_claims_qualified: Literal[False] = False
    file_hashes: dict[str, str]
    primary_question: Literal["fidelity", "detail", "artifacts", "overall"]
    expected_evaluators: list[str] = Field(min_length=3, max_length=100)
    recruitment_protocol: str = Field(min_length=10, max_length=4000)
    display_protocol: str = Field(min_length=10, max_length=4000)
    collection_rule: Literal["one-complete-submission-per-declared-evaluator; skip-allowed"] = (
        "one-complete-submission-per-declared-evaluator; skip-allowed"
    )
    exclusion_policy: Literal["no-post-hoc-rater-or-case-exclusion"] = (
        "no-post-hoc-rater-or-case-exclusion"
    )
    analysis_policy: Literal["separate-axes; descriptive-only; no-population-inference"] = (
        "separate-axes; descriptive-only; no-population-inference"
    )

    @field_validator("expected_evaluators")
    @classmethod
    def validate_roster(cls, values: list[str]) -> list[str]:
        if any(not _RATER.fullmatch(value) or value.casefold() == "anonymous" for value in values):
            raise ValueError("use named pseudonyms of 1–64 ASCII letters, digits, '.', '_' or '-'")
        if len({value.casefold() for value in values}) != len(values):
            raise ValueError("expected evaluator pseudonyms must be unique (case-insensitive)")
        return values

    @field_validator("display_protocol", "recruitment_protocol")
    @classmethod
    def require_description(cls, value: str) -> str:
        if len(value.strip()) < 10:
            raise ValueError("describe the protocol, not a blank placeholder")
        return value

    @field_validator("file_hashes")
    @classmethod
    def require_bound_files(cls, value: dict[str, str]) -> dict[str, str]:
        if set(value) != set(_BOUND_FILES) or any(
            not re.fullmatch(r"[0-9a-f]{64}", digest) for digest in value.values()
        ):
            raise ValueError("protocol must pin all four organizer artifacts with SHA-256")
        return value

    @model_validator(mode="after")
    def check_identity(self) -> EvaluationProtocol:
        if self.protocol_id != _identity(self.model_dump(mode="json")):
            raise ValueError("evaluation protocol identity mismatch")
        return self


def _file_hashes(root: Path) -> dict[str, str]:
    hashes = {}
    for name in _BOUND_FILES:
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"protocol requires a regular organizer artifact: {name}")
        hashes[name] = sha256_file(path)
    return hashes


def register_protocol(
    *,
    evaluation_directory: Path,
    output_path: Path,
    expected_evaluators: list[str],
    primary_question: str,
    recruitment_protocol: str,
    display_protocol: str,
) -> EvaluationProtocol:
    root = evaluation_directory.resolve()
    errors = validate_evaluation_directory(root)
    if errors:
        raise ValueError("cannot register an invalid evaluation: " + "; ".join(errors))
    evaluation = EvaluationRecord.model_validate_json((root / "evaluation.json").read_bytes())
    if evaluation.artifacts.get("coverage") != "coverage.json":
        raise ValueError("recreate this legacy evaluation to record included and excluded cases")
    if primary_question not in {question.id for question in evaluation.questions}:
        raise ValueError("primary question is not present in this evaluation")
    registered_at = datetime.now(UTC)
    if evaluation.created_at.utcoffset() is None or evaluation.created_at > registered_at:
        raise ValueError("evaluation creation time must precede local registration")
    # Include defaults in the content identity, not just fields provided by the caller.
    defaults = {
        name: field.default
        for name, field in EvaluationProtocol.model_fields.items()
        if not field.is_required()
    }
    payload = {
        **defaults,
        "registered_at": registered_at.isoformat().replace("+00:00", "Z"),
        "evaluation_id": evaluation.evaluation_id,
        "file_hashes": _file_hashes(root),
        "primary_question": primary_question,
        "expected_evaluators": expected_evaluators,
        "recruitment_protocol": recruitment_protocol,
        "display_protocol": display_protocol,
    }
    protocol = EvaluationProtocol.model_validate({**payload, "protocol_id": _identity(payload)})
    verify_protocol(protocol, root)
    destination = output_path.absolute()
    destination.parent.mkdir(parents=True, exist_ok=True)
    # A hard link publishes the complete, fsynced file without overwriting an existing protocol.
    with tempfile.TemporaryDirectory(
        prefix=".evaluation-protocol-", dir=destination.parent
    ) as temporary:
        staged = Path(temporary) / "protocol.json"
        write_json_atomic(staged, protocol.model_dump(mode="json"))
        staged.chmod(0o600)
        os.link(staged, destination)
    return protocol


def verify_protocol(protocol: EvaluationProtocol, evaluation_directory: Path) -> EvaluationRecord:
    root = evaluation_directory.resolve()
    if _file_hashes(root) != protocol.file_hashes:
        raise ValueError("evaluation artifacts changed since protocol registration")
    errors = validate_evaluation_directory(root)
    if errors:
        raise ValueError("registered evaluation is invalid: " + "; ".join(errors))
    evaluation = EvaluationRecord.model_validate_json((root / "evaluation.json").read_bytes())
    if evaluation.evaluation_id != protocol.evaluation_id or protocol.primary_question not in {
        question.id for question in evaluation.questions
    }:
        raise ValueError("protocol does not match this evaluation")
    if evaluation.created_at.utcoffset() is None or not (
        evaluation.created_at <= protocol.registered_at <= datetime.now(UTC)
    ):
        raise ValueError("protocol chronology is invalid")
    return evaluation


def protocol_collection_status(
    protocol: EvaluationProtocol,
    evaluation: EvaluationRecord,
    submissions: list[EvaluationSubmission],
    coverage: EvaluationCoverage,
) -> dict[str, Any]:
    identities = [submission.evaluator_id.casefold() for submission in submissions]
    if len(set(identities)) != len(identities):
        raise ValueError("each declared evaluator may provide only one submission")
    expected = set(protocol.expected_evaluators)
    question_ids = {question.id for question in evaluation.questions}
    item_ids = {item.item_id for item in evaluation.items}
    complete = []
    missing_responses = 0
    abstentions = 0
    for submission in submissions:
        if submission.evaluator_id not in expected:
            raise ValueError(f"undeclared evaluator: {submission.evaluator_id}")
        if submission.exported_at.utcoffset() is None or not (
            protocol.registered_at <= submission.exported_at <= datetime.now(UTC)
        ):
            raise ValueError("votes must be exported after local protocol registration")
        answers = {answer.item_id: answer for answer in submission.answers}
        missing = sum(
            len(question_ids - set(answers[item_id].responses))
            if item_id in answers
            else len(question_ids)
            for item_id in item_ids
        )
        missing_responses += missing
        abstentions += sum(
            choice.value == "skip"
            for answer in submission.answers
            for choice in answer.responses.values()
        )
        if not missing:
            complete.append(submission.evaluator_id)
    received = {submission.evaluator_id for submission in submissions}
    return {
        "protocol_id": protocol.protocol_id,
        "registered_at": protocol.registered_at.isoformat(),
        "status": "collection-complete" if set(complete) == expected else "collecting",
        "primary_question": protocol.primary_question,
        "expected_evaluators": protocol.expected_evaluators,
        "complete_evaluators": sorted(complete),
        "missing_evaluators": sorted(expected - received),
        "incomplete_evaluators": sorted(received - set(complete)),
        "missing_responses": missing_responses,
        "abstentions": abstentions,
        "included_cases": sum(case.included for case in coverage.cases),
        "excluded_cases": [
            case.model_dump(mode="json") for case in coverage.cases if not case.included
        ],
        "independent_humans_verified": False,
        "trusted_timestamp": False,
        "commercial_claims_qualified": False,
        "limitations": [
            "Pseudonyms and export timestamps are declarations, not proof of independent humans or chronology.",
            "Collection completeness includes abstentions and is not a quality or statistical gate.",
            "The fixed evaluation is exploratory: no confidence interval, population inference or commercial claim.",
        ],
    }
