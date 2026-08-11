from __future__ import annotations

import hashlib
import json
from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class JobState(StrEnum):
    PLANNED = "planned"
    RUNNING = "running"
    INTERRUPTED = "interrupted"
    PARTIAL = "partial"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


RETRYABLE_JOB_STATES = frozenset(
    {JobState.INTERRUPTED, JobState.PARTIAL, JobState.FAILED}
)
TERMINAL_JOB_STATES = frozenset({JobState.SUCCEEDED, JobState.CANCELLED})

ALLOWED_JOB_TRANSITIONS: dict[JobState, frozenset[JobState]] = {
    JobState.PLANNED: frozenset(
        {JobState.RUNNING, JobState.FAILED, JobState.CANCELLED}
    ),
    JobState.RUNNING: frozenset(
        {
            JobState.INTERRUPTED,
            JobState.PARTIAL,
            JobState.SUCCEEDED,
            JobState.FAILED,
            JobState.CANCELLED,
        }
    ),
    JobState.INTERRUPTED: frozenset({JobState.RUNNING, JobState.CANCELLED}),
    JobState.PARTIAL: frozenset({JobState.RUNNING, JobState.CANCELLED}),
    JobState.FAILED: frozenset({JobState.RUNNING, JobState.CANCELLED}),
    JobState.SUCCEEDED: frozenset(),
    JobState.CANCELLED: frozenset(),
}


def fingerprint_sha256(material: dict[str, Any]) -> str:
    canonical = json.dumps(
        material,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


class JobFingerprint(StrictModel):
    schema_version: Literal[1] = 1
    algorithm: Literal["sha256"] = "sha256"
    value: str = Field(pattern=r"^[0-9a-f]{64}$")
    application_version: str = Field(min_length=1)
    command: Literal[
        "run",
        "benchmark.run",
        "campaign.run",
        "campaign.judge",
        "judge.run",
    ]
    plan_schema_version: int = Field(ge=1)
    plan_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    identity: dict[str, Any]
    protocol_versions: dict[str, Any]

    @model_validator(mode="after")
    def validate_digest(self) -> JobFingerprint:
        material = self.model_dump(
            mode="json", exclude={"schema_version", "algorithm", "value"}
        )
        expected = fingerprint_sha256(material)
        if self.value != expected:
            raise ValueError("job fingerprint does not match its canonical identity")
        return self


class JobErrorRecord(StrictModel):
    type: str = Field(min_length=1)
    message: str
    code: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_.-]*$")
    retryable: bool = False
    details: dict[str, Any] = Field(default_factory=dict)


class JobAttemptRecord(StrictModel):
    number: int = Field(ge=1)
    state: JobState
    started_at: datetime
    completed_at: datetime | None = None
    error: JobErrorRecord | None = None
    result: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_completion(self) -> JobAttemptRecord:
        if self.state is JobState.RUNNING:
            if self.completed_at is not None or self.error is not None or self.result:
                raise ValueError("a running attempt cannot contain a terminal outcome")
        elif self.completed_at is None:
            raise ValueError("a completed attempt requires completed_at")
        if self.state is JobState.FAILED and self.error is None:
            raise ValueError("a failed attempt requires an error")
        if self.state is not JobState.FAILED and self.error is not None:
            raise ValueError("only a failed attempt may contain an error")
        return self


class JobTransitionRecord(StrictModel):
    sequence: int = Field(ge=0)
    from_state: JobState | None
    to_state: JobState
    at: datetime
    attempt: int = Field(ge=0)
    reason: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    error: JobErrorRecord | None = None

    @model_validator(mode="after")
    def validate_error(self) -> JobTransitionRecord:
        if self.to_state is JobState.FAILED and self.error is None:
            raise ValueError("a transition to failed requires an error")
        if self.to_state is not JobState.FAILED and self.error is not None:
            raise ValueError("only a transition to failed may contain an error")
        return self


class JobJournalRecord(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["job-journal"] = "job-journal"
    job_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    fingerprint: JobFingerprint
    state: JobState
    created_at: datetime
    updated_at: datetime
    revision: int = Field(ge=0)
    attempts: list[JobAttemptRecord] = Field(default_factory=list)
    transitions: list[JobTransitionRecord] = Field(min_length=1)
    result: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def reject_unsupported_schema(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        version = value.get("schema_version")
        if isinstance(version, bool) or not isinstance(version, int):
            raise ValueError("job-journal schema_version must be an integer")
        if version != 1:
            raise ValueError(f"unsupported job-journal schema_version {version}")
        return value

    @model_validator(mode="after")
    def validate_history(self) -> JobJournalRecord:
        first = self.transitions[0]
        if (
            first.sequence != 0
            or first.from_state is not None
            or first.to_state is not JobState.PLANNED
            or first.attempt != 0
        ):
            raise ValueError("job history must begin with transition 0 to planned")

        previous = JobState.PLANNED
        active_attempt = 0
        completed_attempt_states: dict[int, JobState] = {}
        for sequence, transition in enumerate(self.transitions):
            if transition.sequence != sequence:
                raise ValueError("job transition sequences must be contiguous")
            if sequence == 0:
                continue
            if transition.from_state is not previous:
                raise ValueError("job transition history is not contiguous")
            if transition.to_state not in ALLOWED_JOB_TRANSITIONS[previous]:
                raise ValueError(
                    f"invalid job transition {previous.value}->{transition.to_state.value}"
                )
            if transition.to_state is JobState.RUNNING:
                active_attempt += 1
                if transition.attempt != active_attempt:
                    raise ValueError("a running transition must start the next attempt")
            elif transition.attempt != active_attempt:
                raise ValueError("job transition refers to the wrong attempt")
            if previous is JobState.RUNNING:
                completed_attempt_states[active_attempt] = transition.to_state
            previous = transition.to_state

        if self.state is not previous:
            raise ValueError("job state does not match its last transition")
        if self.revision != len(self.transitions) - 1:
            raise ValueError("job revision does not match its transition history")
        if self.updated_at != self.transitions[-1].at:
            raise ValueError("job updated_at does not match its last transition")
        if len(self.attempts) != active_attempt:
            raise ValueError("job attempts do not match its transition history")
        for number, attempt in enumerate(self.attempts, start=1):
            if attempt.number != number:
                raise ValueError("job attempt numbers must be contiguous")
            expected = completed_attempt_states.get(number, JobState.RUNNING)
            if attempt.state is not expected:
                raise ValueError("job attempt state does not match its transitions")
        if self.state is JobState.SUCCEEDED and not self.result:
            raise ValueError("a succeeded job requires a result")
        return self
