from __future__ import annotations

import io
import json
from datetime import UTC, datetime

import pytest

from raster_upscale.contracts.machine import (
    MACHINE_EVENT_ADAPTER,
    MACHINE_EVENT_V1_ADAPTER,
    JsonLineWriter,
    MachineEventEmitter,
)
from raster_upscale.progress import (
    CanonicalMachineProgressReporter,
    MachineProgressReporter,
    PlainProgressReporter,
    ProgressMode,
    ProgressTracker,
    resolve_plain_progress,
)


def _clock(values: list[float]):
    iterator = iter(values)
    return lambda: next(iterator)


def test_tracker_uses_monotone_elapsed_and_waits_before_estimating_eta() -> None:
    updates = []
    tracker = ProgressTracker(
        updates.append,
        operation_id="job-fixture",
        clock=_clock([0.0, 1.0, 3.0, 7.0, 11.0]),
    )

    tracker.begin("cases", total=4, unit="cases", message="starting")
    tracker.update(1)
    estimated = tracker.update(2)
    completed = tracker.update(4)

    assert [update.event for update in updates] == [
        "phase-started",
        "progress",
        "progress",
        "phase-completed",
    ]
    assert updates[1].eta_seconds is None
    assert estimated.eta_is_estimate is True
    assert estimated.eta_seconds == pytest.approx(6.0)
    assert completed.eta_seconds == 0
    assert completed.eta_is_estimate is False
    assert completed.elapsed_seconds == 11.0
    with pytest.raises(ValueError, match="backwards"):
        tracker.update(3)


def test_plain_progress_is_explicit_and_auto_stays_quiet_when_not_interactive() -> None:
    stream = io.StringIO()
    assert (
        resolve_plain_progress(
            ProgressMode.AUTO,
            stream=stream,
            machine_result=False,
        )
        is None
    )
    reporter = resolve_plain_progress(
        ProgressMode.PLAIN,
        stream=stream,
        machine_result=True,
    )
    assert isinstance(reporter, PlainProgressReporter)
    tracker = ProgressTracker(reporter, clock=_clock([0.0, 0.0, 2.0, 4.0]))
    tracker.begin("cases", total=4, unit="cases")
    tracker.update(2, message="case two")
    tracker.update(4)

    text = stream.getvalue()
    assert "[cases] 2/4 cases" in text
    assert "ETA≈2.0s (estimate)" in text
    assert "case two" in text


def test_machine_progress_emits_v2_while_v1_remains_readable() -> None:
    stream = io.StringIO()
    emitter = MachineEventEmitter(
        command="benchmark.run",
        writer=JsonLineWriter(stream),
        operation_id="job-machine",
        clock=lambda: datetime(2026, 8, 11, tzinfo=UTC),
    )
    tracker = ProgressTracker(
        MachineProgressReporter(emitter),
        operation_id="job-machine",
        clock=_clock([0.0, 0.0, 2.0, 5.0]),
    )
    tracker.begin("cases", total=3, unit="cases")
    tracker.update(2)
    tracker.update(3)

    events = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert [event["event"] for event in events] == [
        "started",
        "progress",
        "progress",
        "progress",
    ]
    assert all(event["schema_version"] == 2 for event in events)
    parsed = [MACHINE_EVENT_ADAPTER.validate_python(event) for event in events]
    assert parsed[-2].progress.eta_is_estimate is True

    legacy = {
        "schema_version": 1,
        "command": "benchmark.run",
        "operation_id": "legacy",
        "sequence": 0,
        "emitted_at": "2026-08-11T00:00:00Z",
        "phase": "cases",
        "message": None,
        "event": "progress",
        "progress": {"current": 1, "total": 2, "unit": "cases"},
    }
    assert MACHINE_EVENT_V1_ADAPTER.validate_python(legacy).schema_version == 1


def test_machine_reporter_rejects_cross_job_updates() -> None:
    emitter = MachineEventEmitter(
        command="run",
        writer=JsonLineWriter(io.StringIO()),
        operation_id="expected",
    )
    tracker = ProgressTracker(
        MachineProgressReporter(emitter),
        operation_id="different",
        clock=_clock([0.0, 0.0]),
    )
    with pytest.raises(ValueError, match="operation_id"):
        tracker.begin("load")


def test_jsonl_progress_normalizes_nested_operation_ids() -> None:
    stream = io.StringIO()
    reporter = resolve_plain_progress(
        ProgressMode.JSONL,
        stream=stream,
        machine_result=True,
        command="batch.run",
    )
    assert isinstance(reporter, CanonicalMachineProgressReporter)

    first = ProgressTracker(reporter, operation_id="batch", clock=_clock([0.0, 0.0]))
    nested = ProgressTracker(reporter, operation_id="nested-run", clock=_clock([0.0, 1.0]))
    first.begin("batch-files", total=1, unit="files")
    nested.begin("inference", total=1, unit="image")

    events = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert [event["event"] for event in events] == ["started", "progress", "progress"]
    assert len({event["operation_id"] for event in events}) == 1
    assert [event["phase"] for event in events] == [
        "batch-files",
        "batch-files",
        "inference",
    ]


def test_jsonl_progress_requires_a_command_name() -> None:
    with pytest.raises(ValueError, match="command name"):
        resolve_plain_progress(
            ProgressMode.JSONL,
            stream=io.StringIO(),
            machine_result=True,
        )
