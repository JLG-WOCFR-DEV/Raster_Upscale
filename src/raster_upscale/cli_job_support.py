from __future__ import annotations

from contextlib import suppress
from typing import Any

from raster_upscale.jobs.cancellation import JobInterrupted
from raster_upscale.jobs.journal import JobJournal
from raster_upscale.jobs.schema import JobJournalRecord, JobState


def fail_running_job(
    journal: JobJournal | None,
    error: BaseException,
    *,
    code: str,
) -> None:
    if journal is None or journal.record.state is not JobState.RUNNING:
        return
    with suppress(Exception):
        journal.fail(error, code=code)


def campaign_resume_benchmarks(record: JobJournalRecord) -> dict[str, Any]:
    result_benchmarks = record.result.get("benchmarks")
    if isinstance(result_benchmarks, dict):
        nested = result_benchmarks.get("benchmarks")
        if isinstance(nested, dict):
            return dict(nested)
    for transition in reversed(record.transitions):
        completed = transition.details.get("completed_benchmarks")
        if isinstance(completed, dict):
            return dict(completed)
        benchmarks = transition.details.get("benchmarks")
        if isinstance(benchmarks, dict):
            nested = benchmarks.get("benchmarks")
            if isinstance(nested, dict):
                return dict(nested)
    return {}


def resume_judge_results(record: JobJournalRecord) -> dict[str, Any]:
    judges = record.result.get("judges")
    if isinstance(judges, dict):
        nested = judges.get("judges")
        if isinstance(nested, dict):
            return dict(nested)
        return dict(judges)
    for transition in reversed(record.transitions):
        completed = transition.details.get("completed_judges")
        if isinstance(completed, dict):
            return dict(completed)
    return {}


def interrupt_running_job(
    journal: JobJournal | None,
    interruption: JobInterrupted,
    *,
    details: dict[str, Any] | None = None,
) -> None:
    if journal is None or journal.record.state is not JobState.RUNNING:
        return
    with suppress(Exception):
        journal.interrupt(
            reason=str(interruption),
            details={
                "source": interruption.source,
                **interruption.details,
                **(details or {}),
            },
        )
