from __future__ import annotations

import sys
import traceback
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Generic, TypeVar

from raster_upscale.workers.protocol import (
    PersistentCommand,
    PersistentEvent,
    WorkerError,
    WorkerRequest,
    WorkerResponse,
    WorkerStatus,
    decode_persistent_command,
    encode_persistent_message,
    read_request,
    write_response,
)

EngineT = TypeVar("EngineT")
InferenceResult = tuple[Path, dict[str, Any], list[str]]


@dataclass(frozen=True)
class PersistentWorkerCallbacks(Generic[EngineT]):
    """Engine callbacks for the shared protocol-v2 process loop."""

    load: Callable[[PersistentCommand], EngineT]
    infer: Callable[[EngineT, WorkerRequest, int], InferenceResult]
    ready_metrics: Callable[[EngineT], dict[str, Any]]
    close: Callable[[EngineT], None]
    request_index: Callable[[EngineT, int], int]
    load_twice_message: str
    run_before_load_message: str


def emit_persistent_event(event: PersistentEvent) -> None:
    print(encode_persistent_message(event), flush=True)


def run_engine_request(
    engine: Any,
    request_path: Path,
    response_path: Path,
    request_id: str,
) -> WorkerStatus:
    """Compatibility helper for engines exposing ``infer(request)``."""
    return execute_persistent_request(
        engine,
        lambda loaded, request, _request_index: loaded.infer(request),
        request_path,
        response_path,
        request_id,
        request_index=0,
    )


def execute_persistent_request(
    engine: EngineT,
    infer: Callable[[EngineT, WorkerRequest, int], InferenceResult],
    request_path: Path,
    response_path: Path,
    request_id: str,
    *,
    request_index: int,
) -> WorkerStatus:
    """Turn every per-request failure into a durable FAILED response."""
    try:
        request = read_request(request_path)
        if request.request_id != request_id:
            raise ValueError("worker request_id does not match persistent command")
        output_path, metrics, warnings = infer(engine, request, request_index)
        write_response(
            response_path,
            WorkerResponse(
                protocol_version=2,
                request_id=request_id,
                status=WorkerStatus.SUCCEEDED,
                output_path=str(output_path),
                warnings=warnings,
                metrics=metrics,
            ),
        )
        return WorkerStatus.SUCCEEDED
    except Exception as exc:
        write_response(
            response_path,
            WorkerResponse(
                protocol_version=2,
                request_id=request_id,
                status=WorkerStatus.FAILED,
                error=WorkerError(
                    type=type(exc).__name__,
                    message=str(exc),
                    traceback=traceback.format_exc(),
                ),
            ),
        )
        return WorkerStatus.FAILED


def run_persistent_worker(
    callbacks: PersistentWorkerCallbacks[EngineT],
    *,
    input_lines: Iterable[str] | None = None,
    emit: Callable[[PersistentEvent], None] = emit_persistent_event,
) -> None:
    """Run the shared load/run/shutdown state machine for one persistent engine."""
    worker_id = uuid.uuid4().hex
    engine: EngineT | None = None
    attempts = 0
    lines = sys.stdin if input_lines is None else input_lines
    for raw_line in lines:
        if not raw_line.strip():
            continue
        try:
            command = decode_persistent_command(raw_line)
        except Exception as exc:
            emit(
                PersistentEvent(
                    event="fatal",
                    message=f"invalid persistent command: {exc}",
                    worker_id=worker_id,
                )
            )
            return

        if command.event == "load":
            if engine is not None:
                emit(
                    PersistentEvent(
                        event="fatal",
                        message=callbacks.load_twice_message,
                        worker_id=worker_id,
                    )
                )
                return
            candidate: EngineT | None = None
            try:
                candidate = callbacks.load(command)
                ready_metrics = callbacks.ready_metrics(candidate)
            except Exception as exc:
                traceback.print_exc(file=sys.stderr)
                if candidate is not None:
                    try:
                        callbacks.close(candidate)
                    except Exception:
                        traceback.print_exc(file=sys.stderr)
                emit(
                    PersistentEvent(
                        event="fatal",
                        message=f"{type(exc).__name__}: {exc}",
                        worker_id=worker_id,
                    )
                )
                return
            engine = candidate
            emit(
                PersistentEvent(
                    event="ready",
                    worker_id=worker_id,
                    metrics=ready_metrics,
                )
            )
            continue

        if command.event == "run":
            if engine is None:
                emit(
                    PersistentEvent(
                        event="fatal",
                        message=callbacks.run_before_load_message,
                        worker_id=worker_id,
                    )
                )
                return
            attempts += 1
            status = execute_persistent_request(
                engine,
                callbacks.infer,
                Path(command.request_path or ""),
                Path(command.response_path or ""),
                command.request_id or "",
                request_index=attempts,
            )
            request_index = callbacks.request_index(engine, attempts)
            emit(
                PersistentEvent(
                    event="completed",
                    request_id=command.request_id,
                    status=status,
                    worker_id=worker_id,
                    metrics={"persistent_request_index": request_index},
                )
            )
            continue

        if command.event == "shutdown":
            if engine is not None:
                try:
                    callbacks.close(engine)
                except Exception as exc:
                    traceback.print_exc(file=sys.stderr)
                    emit(
                        PersistentEvent(
                            event="fatal",
                            message=f"{type(exc).__name__}: {exc}",
                            worker_id=worker_id,
                        )
                    )
                    return
            completed = callbacks.request_index(engine, attempts) if engine is not None else 0
            emit(
                PersistentEvent(
                    event="stopped",
                    worker_id=worker_id,
                    metrics={"requests_completed": completed},
                )
            )
            return
