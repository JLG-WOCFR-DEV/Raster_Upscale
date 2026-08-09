from __future__ import annotations

import io
import json
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from raster_upscale.contracts.machine import (
    MACHINE_EVENT_ADAPTER,
    JsonLineWriter,
    MachineError,
    MachineEventEmitter,
    MachineResultEnvelope,
    MachineResultStatus,
    write_machine_result,
)


def test_machine_result_envelope_serializes_as_one_json_line() -> None:
    stream = io.StringIO()
    result = MachineResultEnvelope(
        command="version",
        status=MachineResultStatus.SUCCEEDED,
        result={"version": "0.5.0"},
    )

    write_machine_result(stream, result)

    lines = stream.getvalue().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0]) == {
        "schema_version": 1,
        "command": "version",
        "status": "succeeded",
        "result": {"version": "0.5.0"},
        "warnings": [],
        "error": None,
    }


def test_failed_result_requires_structured_error() -> None:
    with pytest.raises(ValidationError, match="failed machine results require error"):
        MachineResultEnvelope(command="run", status="failed")
    with pytest.raises(ValidationError, match="only failed machine results"):
        MachineResultEnvelope(
            command="run",
            status="succeeded",
            error=MachineError(code="run.failed", message="no"),
        )


def test_event_emitter_produces_ordered_discriminated_jsonl() -> None:
    stream = io.StringIO()
    emitted_at = datetime(2026, 8, 9, 12, 0, tzinfo=UTC)
    emitter = MachineEventEmitter(
        command="benchmark.run",
        writer=JsonLineWriter(stream),
        operation_id="operation-fixture",
        clock=lambda: emitted_at,
    )

    emitter.started(phase="load")
    emitter.progress(1, total=2, phase="cases")
    emitter.artifact(name="run", path="runs/one/run.json", phase="cases")
    emitter.warning(code="metric.missing", message="LPIPS unavailable", phase="metrics")
    emitter.completed(result={"session": "session.json"})

    lines = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert [line["event"] for line in lines] == [
        "started",
        "progress",
        "artifact",
        "warning",
        "completed",
    ]
    assert [line["sequence"] for line in lines] == list(range(5))
    assert all(line["operation_id"] == "operation-fixture" for line in lines)
    assert [MACHINE_EVENT_ADAPTER.validate_python(line).event for line in lines] == [
        "started",
        "progress",
        "artifact",
        "warning",
        "completed",
    ]
    with pytest.raises(RuntimeError, match="terminal"):
        emitter.progress(2, total=2)


def test_progress_and_error_codes_fail_closed() -> None:
    stream = io.StringIO()
    emitter = MachineEventEmitter(command="run", writer=JsonLineWriter(stream))
    with pytest.raises(ValidationError, match="current cannot exceed total"):
        emitter.progress(2, total=1)
    with pytest.raises(ValidationError, match="string_pattern_mismatch"):
        emitter.failed(code="Bad Code", message="invalid")
