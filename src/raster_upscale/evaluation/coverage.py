"""Organizer-only accounting for included, filtered and unsuccessful corpus cases."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from raster_upscale.benchmark.schema import BenchmarkSessionRecord, CaseBenchmarkStatus
from raster_upscale.evaluation.schema import EvaluationAnswerKey, EvaluationRecord, StrictModel


class EvaluationCaseCoverage(StrictModel):
    case_id: str
    family: str
    included: bool
    reason: Literal["included", "filtered", "not-successful-in-all-sessions", "no-common-view"]
    candidate_statuses: dict[str, Literal["succeeded", "failed", "missing"]]


class EvaluationCoverage(StrictModel):
    schema_version: Literal[1] = 1
    kind: Literal["evaluation-coverage"] = "evaluation-coverage"
    evaluation_id: str
    source_session_hashes: dict[str, str]
    requested_cases: list[str] = Field(default_factory=list)
    requested_families: list[str] = Field(default_factory=list)
    cases: list[EvaluationCaseCoverage]


def build_coverage(
    evaluation: EvaluationRecord,
    answer_key: EvaluationAnswerKey,
    sessions: list[BenchmarkSessionRecord],
    *,
    requested_cases: list[str] | None,
    requested_families: list[str] | None,
) -> EvaluationCoverage:
    by_candidate = {
        source.candidate_id: {result.case_id: result for result in session.results}
        for source, session in zip(answer_key.source_sessions, sessions, strict=True)
    }
    universe = {case for session in sessions for case in session.selected_cases}
    universe.update(case for results in by_candidate.values() for case in results)
    included = {item.case_id for item in evaluation.items}
    cases = []
    for case_id in sorted(universe):
        results = [values[case_id] for values in by_candidate.values() if case_id in values]
        family = results[0].family if results else "unknown"
        statuses: dict[str, Literal["succeeded", "failed", "missing"]] = {}
        for candidate, values in by_candidate.items():
            result = values.get(case_id)
            statuses[candidate] = (
                "missing"
                if result is None
                else "succeeded"
                if result.status is CaseBenchmarkStatus.SUCCEEDED and result.run_directory
                else "failed"
            )
        reason: Literal["included", "filtered", "not-successful-in-all-sessions", "no-common-view"]
        if case_id in included:
            reason = "included"
        elif (requested_cases and case_id not in requested_cases) or (
            requested_families and family not in requested_families
        ):
            reason = "filtered"
        elif any(status != "succeeded" for status in statuses.values()):
            reason = "not-successful-in-all-sessions"
        else:
            reason = "no-common-view"
        cases.append(
            EvaluationCaseCoverage(
                case_id=case_id,
                family=family,
                included=case_id in included,
                reason=reason,
                candidate_statuses=statuses,
            )
        )
    return EvaluationCoverage(
        evaluation_id=evaluation.evaluation_id,
        source_session_hashes={
            source.candidate_id: source.session_sha256 for source in answer_key.source_sessions
        },
        requested_cases=requested_cases or [],
        requested_families=requested_families or [],
        cases=cases,
    )


def validate_coverage(
    coverage: EvaluationCoverage, evaluation: EvaluationRecord, answer_key: EvaluationAnswerKey
) -> None:
    expected_hashes = {
        source.candidate_id: source.session_sha256 for source in answer_key.source_sessions
    }
    if (
        coverage.evaluation_id != evaluation.evaluation_id
        or coverage.source_session_hashes != expected_hashes
    ):
        raise ValueError("coverage does not match the evaluation source sessions")
    case_ids = [case.case_id for case in coverage.cases]
    if len(case_ids) != len(set(case_ids)):
        raise ValueError("coverage repeats a case id")
    if {case.case_id for case in coverage.cases if case.included} != {
        item.case_id for item in evaluation.items
    }:
        raise ValueError("coverage included cases differ from the evaluation")
    for case in coverage.cases:
        if set(case.candidate_statuses) != set(expected_hashes):
            raise ValueError(f"coverage candidates differ for case {case.case_id}")
        if case.included != (case.reason == "included") or (
            case.included
            and any(status != "succeeded" for status in case.candidate_statuses.values())
        ):
            raise ValueError(f"coverage inclusion is inconsistent for case {case.case_id}")
        filtered = bool(
            (coverage.requested_cases and case.case_id not in coverage.requested_cases)
            or (coverage.requested_families and case.family not in coverage.requested_families)
        )
        if (case.reason == "filtered") != filtered:
            raise ValueError(f"coverage filtering is inconsistent for case {case.case_id}")
        all_succeeded = all(status == "succeeded" for status in case.candidate_statuses.values())
        if case.reason == "not-successful-in-all-sessions" and all_succeeded:
            raise ValueError(f"coverage incorrectly reports an unsuccessful case: {case.case_id}")
        if case.reason == "no-common-view" and not all_succeeded:
            raise ValueError(f"coverage hides an unsuccessful case: {case.case_id}")
