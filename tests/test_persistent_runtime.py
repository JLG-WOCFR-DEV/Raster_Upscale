from __future__ import annotations

from pathlib import Path

from raster_upscale.workers.persistent import (
    PersistentWorkerCallbacks,
    run_persistent_worker,
)
from raster_upscale.workers.protocol import (
    PersistentCommand,
    PersistentEvent,
    WorkerGeometry,
    WorkerRequest,
    WorkerStatus,
    encode_persistent_message,
    read_response,
    write_request,
)


class FixtureEngine:
    def __init__(self) -> None:
        self.request_count = 0
        self.closed = False


def test_shared_persistent_loop_survives_request_failure_and_shuts_down(
    tmp_path: Path,
) -> None:
    engine = FixtureEngine()
    malformed_request = tmp_path / "malformed.json"
    malformed_response = tmp_path / "malformed-response.json"
    valid_request = tmp_path / "request.json"
    valid_response = tmp_path / "response.json"
    malformed_request.write_text("{truncated", encoding="utf-8")
    write_request(valid_request, _request(tmp_path, request_id="valid-1"))
    events: list[PersistentEvent] = []

    def infer(
        loaded: FixtureEngine,
        request: WorkerRequest,
        _attempt: int,
    ) -> tuple[Path, dict[str, object], list[str]]:
        loaded.request_count += 1
        return Path(request.output_path), {"engine_request_index": loaded.request_count}, []

    run_persistent_worker(
        _callbacks(engine, infer=infer),
        input_lines=_commands(
            PersistentCommand(
                event="load",
                model_id="fixture",
                session_directory=str(tmp_path),
            ),
            PersistentCommand(
                event="run",
                request_id="malformed-1",
                request_path=str(malformed_request),
                response_path=str(malformed_response),
            ),
            PersistentCommand(
                event="run",
                request_id="valid-1",
                request_path=str(valid_request),
                response_path=str(valid_response),
            ),
            PersistentCommand(event="shutdown"),
        ),
        emit=events.append,
    )

    assert [event.event for event in events] == [
        "ready",
        "completed",
        "completed",
        "stopped",
    ]
    assert [event.status for event in events[1:3]] == [
        WorkerStatus.FAILED,
        WorkerStatus.SUCCEEDED,
    ]
    assert [event.metrics["persistent_request_index"] for event in events[1:3]] == [0, 1]
    assert read_response(malformed_response).status is WorkerStatus.FAILED
    assert read_response(valid_response).status is WorkerStatus.SUCCEEDED
    assert events[-1].metrics == {"requests_completed": 1}
    assert engine.closed is True


def test_shared_persistent_loop_fails_closed_on_invalid_state(tmp_path: Path) -> None:
    engine = FixtureEngine()
    callbacks = _callbacks(
        engine,
        infer=lambda _engine, request, _attempt: (Path(request.output_path), {}, []),
    )
    before_load: list[PersistentEvent] = []

    run_persistent_worker(
        callbacks,
        input_lines=_commands(
            PersistentCommand(
                event="run",
                request_id="early",
                request_path=str(tmp_path / "request.json"),
                response_path=str(tmp_path / "response.json"),
            )
        ),
        emit=before_load.append,
    )

    assert [event.event for event in before_load] == ["fatal"]
    assert before_load[0].message == "run before fixture load"

    duplicate_load: list[PersistentEvent] = []
    load = PersistentCommand(
        event="load",
        model_id="fixture",
        session_directory=str(tmp_path),
    )
    run_persistent_worker(
        callbacks,
        input_lines=_commands(load, load),
        emit=duplicate_load.append,
    )

    assert [event.event for event in duplicate_load] == ["ready", "fatal"]
    assert duplicate_load[-1].message == "fixture loaded twice"


def test_shared_persistent_loop_reports_malformed_command() -> None:
    events: list[PersistentEvent] = []
    run_persistent_worker(
        _callbacks(
            FixtureEngine(),
            infer=lambda _engine, request, _attempt: (Path(request.output_path), {}, []),
        ),
        input_lines=["{not-json\n"],
        emit=events.append,
    )

    assert [event.event for event in events] == ["fatal"]
    assert events[0].message is not None
    assert events[0].message.startswith("invalid persistent command:")


def test_shared_persistent_loop_closes_engine_when_ready_metrics_fail(
    tmp_path: Path,
) -> None:
    engine = FixtureEngine()
    events: list[PersistentEvent] = []
    callbacks = _callbacks(
        engine,
        infer=lambda _engine, request, _attempt: (Path(request.output_path), {}, []),
    )
    callbacks = PersistentWorkerCallbacks(
        load=callbacks.load,
        infer=callbacks.infer,
        ready_metrics=lambda _engine: _raise(RuntimeError("metrics failed")),
        close=callbacks.close,
        request_index=callbacks.request_index,
        load_twice_message=callbacks.load_twice_message,
        run_before_load_message=callbacks.run_before_load_message,
    )

    run_persistent_worker(
        callbacks,
        input_lines=_commands(
            PersistentCommand(
                event="load",
                model_id="fixture",
                session_directory=str(tmp_path),
            )
        ),
        emit=events.append,
    )

    assert [event.event for event in events] == ["fatal"]
    assert events[0].message == "RuntimeError: metrics failed"
    assert engine.closed is True


def _callbacks(engine: FixtureEngine, *, infer):
    return PersistentWorkerCallbacks(
        load=lambda _command: engine,
        infer=infer,
        ready_metrics=lambda _engine: {"engine": "fixture"},
        close=lambda loaded: setattr(loaded, "closed", True),
        request_index=lambda loaded, _attempts: loaded.request_count,
        load_twice_message="fixture loaded twice",
        run_before_load_message="run before fixture load",
    )


def _commands(*commands: PersistentCommand) -> list[str]:
    return [encode_persistent_message(command) + "\n" for command in commands]


def _request(tmp_path: Path, *, request_id: str) -> WorkerRequest:
    return WorkerRequest(
        protocol_version=2,
        request_id=request_id,
        model_id="fixture",
        input_path=str(tmp_path / "input.png"),
        output_path=str(tmp_path / "output.png"),
        run_directory=str(tmp_path),
        device="cpu",
        dtype="uint8",
        geometry=WorkerGeometry(
            source_width=1,
            source_height=1,
            target_width=2,
            target_height=2,
            effective_scale_x=2,
            effective_scale_y=2,
        ),
    )


def _raise(error: Exception):
    raise error
