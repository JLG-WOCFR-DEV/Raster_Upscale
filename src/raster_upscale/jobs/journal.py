from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from raster_upscale.jobs.schema import (
    ALLOWED_JOB_TRANSITIONS,
    RETRYABLE_JOB_STATES,
    JobAttemptRecord,
    JobErrorRecord,
    JobFingerprint,
    JobJournalRecord,
    JobState,
    JobTransitionRecord,
)
from raster_upscale.storage import write_json_atomic


class JobJournalError(RuntimeError):
    """A journal is invalid, stale, or asked to perform an illegal transition."""


def load_job_journal(path: Path) -> JobJournalRecord:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return JobJournalRecord.model_validate(payload)
    except (OSError, json.JSONDecodeError, ValidationError, ValueError) as exc:
        raise JobJournalError(f"invalid job journal {path}: {exc}") from exc


class JobJournal:
    def __init__(
        self,
        path: Path,
        record: JobJournalRecord,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.path = path.expanduser().resolve()
        self.record = record
        self._clock = clock or (lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        path: Path,
        fingerprint: JobFingerprint,
        *,
        job_id: str | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> JobJournal:
        resolved = path.expanduser().resolve()
        if resolved.exists():
            raise JobJournalError(f"job journal already exists: {resolved}")
        effective_clock = clock or (lambda: datetime.now(UTC))
        now = effective_clock()
        identifier = job_id or _make_job_id(fingerprint.command)
        record = JobJournalRecord(
            schema_version=1,
            job_id=identifier,
            fingerprint=fingerprint,
            state=JobState.PLANNED,
            created_at=now,
            updated_at=now,
            revision=0,
            transitions=[
                JobTransitionRecord(
                    sequence=0,
                    from_state=None,
                    to_state=JobState.PLANNED,
                    at=now,
                    attempt=0,
                    reason="preflight accepted",
                )
            ],
        )
        try:
            write_json_atomic(resolved, record.model_dump(mode="json"))
        except BaseException as publication_error:
            try:
                published = load_job_journal(resolved)
            except JobJournalError:
                raise publication_error from None
            if published != record:
                raise publication_error from None
            record = published
        return cls(resolved, record, clock=effective_clock)

    @classmethod
    def create_in(
        cls,
        root: Path,
        fingerprint: JobFingerprint,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> JobJournal:
        job_id = _make_job_id(fingerprint.command)
        path = root.expanduser().resolve() / job_id / "job.json"
        return cls.create(path, fingerprint, job_id=job_id, clock=clock)

    @classmethod
    def open(
        cls,
        path: Path,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> JobJournal:
        return cls(path, load_job_journal(path), clock=clock)

    def start(self, *, reason: str = "execution started") -> JobJournalRecord:
        return self._transition(JobState.RUNNING, reason=reason)

    def resume(
        self,
        fingerprint: JobFingerprint,
        *,
        reason: str = "explicit resume",
    ) -> JobJournalRecord:
        disk = load_job_journal(self.path)
        if disk.fingerprint != fingerprint:
            raise JobJournalError(
                "resume fingerprint differs from the journal; inputs, model, parameters, "
                "destination or protocol changed"
            )
        self.record = disk
        if self.record.state is JobState.RUNNING:
            self.recover_running_as_interrupted(
                reason="explicit resume recovered a job left running"
            )
        if self.record.state not in RETRYABLE_JOB_STATES:
            raise JobJournalError(
                f"job in state {self.record.state.value!r} cannot be resumed"
            )
        return self.start(reason=reason)

    def succeed(
        self,
        result: dict[str, Any],
        *,
        reason: str = "execution completed",
    ) -> JobJournalRecord:
        if not result:
            raise JobJournalError("a succeeded job requires a non-empty result")
        return self._transition(JobState.SUCCEEDED, reason=reason, result=result)

    def partial(
        self,
        result: dict[str, Any],
        *,
        reason: str = "execution completed with failures",
    ) -> JobJournalRecord:
        return self._transition(JobState.PARTIAL, reason=reason, result=result)

    def fail(
        self,
        error: BaseException | JobErrorRecord,
        *,
        code: str | None = None,
        retryable: bool = False,
        details: dict[str, Any] | None = None,
        reason: str = "execution failed",
    ) -> JobJournalRecord:
        record = (
            error
            if isinstance(error, JobErrorRecord)
            else JobErrorRecord(
                type=type(error).__name__,
                message=str(error),
                code=code,
                retryable=retryable,
                details=details or {},
            )
        )
        return self._transition(JobState.FAILED, reason=reason, error=record)

    def interrupt(
        self,
        *,
        reason: str = "execution interrupted",
        details: dict[str, Any] | None = None,
    ) -> JobJournalRecord:
        return self._transition(JobState.INTERRUPTED, reason=reason, details=details)

    def cancel(
        self,
        *,
        reason: str = "execution cancelled",
        details: dict[str, Any] | None = None,
    ) -> JobJournalRecord:
        return self._transition(JobState.CANCELLED, reason=reason, details=details)

    def recover_running_as_interrupted(
        self,
        *,
        reason: str = "previous process stopped while the job was running",
    ) -> JobJournalRecord:
        if self.record.state is not JobState.RUNNING:
            raise JobJournalError("only a running journal can be recovered as interrupted")
        return self.interrupt(reason=reason, details={"recovered": True})

    def _transition(
        self,
        target: JobState,
        *,
        reason: str,
        details: dict[str, Any] | None = None,
        result: dict[str, Any] | None = None,
        error: JobErrorRecord | None = None,
    ) -> JobJournalRecord:
        disk = load_job_journal(self.path)
        if disk.revision != self.record.revision:
            raise JobJournalError(
                f"stale job journal revision {self.record.revision}; "
                f"current revision is {disk.revision}"
            )
        source = disk.state
        if target not in ALLOWED_JOB_TRANSITIONS[source]:
            raise JobJournalError(f"invalid job transition {source.value}->{target.value}")

        now = self._clock()
        attempts = [attempt.model_copy(deep=True) for attempt in disk.attempts]
        attempt_number = len(attempts)
        if target is JobState.RUNNING:
            attempt_number += 1
            attempts.append(
                JobAttemptRecord(
                    number=attempt_number,
                    state=JobState.RUNNING,
                    started_at=now,
                )
            )
        elif source is JobState.RUNNING:
            attempt = attempts[-1]
            attempts[-1] = attempt.model_copy(
                update={
                    "state": target,
                    "completed_at": now,
                    "error": error,
                    "result": result or {},
                }
            )

        transition = JobTransitionRecord(
            sequence=disk.revision + 1,
            from_state=source,
            to_state=target,
            at=now,
            attempt=attempt_number,
            reason=reason,
            details=details or {},
            error=error,
        )
        updated = disk.model_copy(
            update={
                "state": target,
                "updated_at": now,
                "revision": disk.revision + 1,
                "attempts": attempts,
                "transitions": [*disk.transitions, transition],
                "result": result or disk.result,
            }
        )
        updated = JobJournalRecord.model_validate(updated.model_dump(mode="json"))
        try:
            write_json_atomic(self.path, updated.model_dump(mode="json"))
        except BaseException:
            # A directory-fsync error happens after os.replace: in that case the full new
            # revision is already visible and is the only recoverable source of truth.
            with_disk = load_job_journal(self.path)
            if with_disk != updated:
                raise
            self.record = with_disk
            return with_disk
        self.record = updated
        return updated


def _make_job_id(command: str) -> str:
    prefix = command.replace(".", "-")
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ").lower()
    return f"{prefix}-{stamp}-{uuid.uuid4().hex[:8]}"
