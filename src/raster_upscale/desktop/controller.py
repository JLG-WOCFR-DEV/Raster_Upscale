from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import threading
import uuid
from collections.abc import Callable, Iterable
from contextlib import suppress
from pathlib import Path
from typing import IO, Any, BinaryIO, TextIO, cast

from pydantic import BaseModel, ValidationError

from raster_upscale import __version__
from raster_upscale.contracts.machine import MACHINE_EVENT_ADAPTER, ProgressEvent, StartedEvent
from raster_upscale.desktop.protocol import (
    MAX_DESKTOP_CONTROLLER_LINE_BYTES,
    MAX_DESKTOP_EXECUTION_REQUEST_BYTES,
    MAX_DESKTOP_EXECUTION_RESPONSE_BYTES,
    MAX_DESKTOP_EXECUTION_STDERR_BYTES,
    DesktopControllerAccepted,
    DesktopControllerCapability,
    DesktopControllerCompleted,
    DesktopControllerError,
    DesktopControllerExecuteCommand,
    DesktopControllerHello,
    DesktopControllerPingCommand,
    DesktopControllerPong,
    DesktopControllerProgress,
    DesktopControllerShutdownCommand,
    DesktopControllerSignalCommand,
    DesktopControllerSignalled,
    DesktopControllerStopped,
    DesktopExecutionRequest,
    DesktopExecutionResponse,
    decode_desktop_controller_command,
    encode_desktop_controller_message,
)

_CONTROLLER_CAPABILITIES: list[DesktopControllerCapability] = [
    "ping",
    "execute",
    "pause",
    "cancel",
    "shutdown",
]
_BASE_ENVIRONMENT_KEYS = ("PATH",)
_PYTHON_ENVIRONMENT = {
    "PYTHONUTF8": "1",
    "PYTHONUNBUFFERED": "1",
    "PYTHONDONTWRITEBYTECODE": "1",
}


def _read_bounded_file(path: Path, limit: int) -> bytes:
    metadata = path.lstat()
    if path.is_symlink() or not path.is_file():
        raise ValueError("desktop execution file must be a regular file")
    if metadata.st_size > limit:
        raise ValueError("desktop execution file exceeds its byte limit")
    payload = path.read_bytes()
    if len(payload) > limit:
        raise ValueError("desktop execution file exceeds its byte limit")
    return payload


def _bounded_reader(stream: IO[Any], limit: int) -> bytes:
    payload = stream.read(limit + 1)
    if len(payload) > limit:
        raise ValueError("desktop execution output exceeds its byte limit")
    return cast(bytes, payload)


def _append_bounded(buffer: bytearray, value: bytes, limit: int) -> None:
    remaining = limit - len(buffer)
    if remaining > 0:
        buffer.extend(value[:remaining])


class _ExecutionManager:
    def __init__(
        self,
        *,
        state_root: Path | None,
        controller_id: str,
        emit: Callable[[BaseModel], None],
    ) -> None:
        self._state_root = state_root
        self._controller_id = controller_id
        self._emit = emit
        self._lock = threading.Lock()
        self._process: subprocess.Popen[bytes] | None = None
        self._operation_id: str | None = None
        self._pause_allowed = True
        self._thread: threading.Thread | None = None

    def execute(self, command: DesktopControllerExecuteCommand) -> None:
        with self._lock:
            if self._process is not None:
                self._emit_error(
                    request_id=command.request_id,
                    operation_id=command.operation_id,
                    code="controller.execution-busy",
                    retryable=True,
                )
                return
            if self._state_root is None:
                self._emit_error(
                    request_id=command.request_id,
                    operation_id=command.operation_id,
                    code="controller.execution-request-invalid",
                )
                return
            try:
                request = self._load_request(command)
            except (OSError, UnicodeError, ValidationError, ValueError):
                assert self._state_root is not None
                (self._state_root / f"{command.request_id}.request.json").unlink(missing_ok=True)
                self._emit_error(
                    request_id=command.request_id,
                    operation_id=command.operation_id,
                    code="controller.execution-request-invalid",
                )
                return
            try:
                process = self._spawn(request)
            except OSError:
                self._emit_error(
                    request_id=command.request_id,
                    operation_id=command.operation_id,
                    code="controller.execution-spawn-failed",
                )
                return

            self._process = process
            self._operation_id = command.operation_id
            self._pause_allowed = not request.command.startswith("runtime.seedvr2.")
            self._thread = threading.Thread(
                target=self._collect,
                args=(command.request_id, request, process),
                name=f"desktop-execution-{command.operation_id}",
                daemon=True,
            )
            self._emit(
                DesktopControllerAccepted(
                    controller_id=self._controller_id,
                    request_id=command.request_id,
                    operation_id=command.operation_id,
                    process_id=process.pid,
                )
            )
            self._thread.start()

    def signal(self, command: DesktopControllerSignalCommand) -> None:
        with self._lock:
            process = self._process
            if (
                process is None
                or self._operation_id != command.operation_id
                or (command.command == "pause" and not self._pause_allowed)
            ):
                self._emit_error(
                    request_id=command.request_id,
                    operation_id=command.operation_id,
                    code="controller.execution-request-invalid",
                )
                return
            try:
                if command.command == "pause":
                    if not hasattr(signal, "SIGUSR1"):
                        raise OSError("pause signal unavailable")
                    process.send_signal(signal.SIGUSR1)
                else:
                    process.send_signal(signal.SIGINT)
            except OSError:
                self._emit_error(
                    request_id=command.request_id,
                    operation_id=command.operation_id,
                    code="controller.execution-response-failed",
                )
                return
            self._emit(
                DesktopControllerSignalled(
                    controller_id=self._controller_id,
                    request_id=command.request_id,
                    operation_id=command.operation_id,
                    signal=command.command,
                )
            )

    def shutdown(self) -> None:
        with self._lock:
            process = self._process
            thread = self._thread
            if process is not None and process.poll() is None:
                with suppress(OSError):
                    process.send_signal(signal.SIGINT)
        if thread is not None:
            thread.join(timeout=2)
        with self._lock:
            process = self._process
            if process is not None and process.poll() is None:
                process.kill()
                process.wait(timeout=2)

    def _load_request(self, command: DesktopControllerExecuteCommand) -> DesktopExecutionRequest:
        assert self._state_root is not None
        request_path = self._state_root / f"{command.request_id}.request.json"
        payload = _read_bounded_file(request_path, MAX_DESKTOP_EXECUTION_REQUEST_BYTES)
        request = DesktopExecutionRequest.model_validate_json(payload)
        if request.operation_id != command.operation_id:
            raise ValueError("desktop execution operation mismatch")
        request_path.unlink()
        return request

    def _spawn(self, request: DesktopExecutionRequest) -> subprocess.Popen[bytes]:
        environment = dict(_PYTHON_ENVIRONMENT)
        for key in _BASE_ENVIRONMENT_KEYS:
            value = os.environ.get(key)
            if value:
                environment[key] = value
        environment.update({str(key): value for key, value in request.environment.items()})
        return subprocess.Popen(
            [sys.executable, "-m", "raster_upscale", *request.arguments],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=environment,
        )

    def _collect(
        self,
        request_id: str,
        request: DesktopExecutionRequest,
        process: subprocess.Popen[bytes],
    ) -> None:
        assert process.stdout is not None
        assert process.stderr is not None
        diagnostics = bytearray()
        stderr_thread = threading.Thread(
            target=self._collect_stderr,
            args=(request_id, request.operation_id, process.stderr, diagnostics),
            name=f"desktop-progress-{request.operation_id}",
            daemon=True,
        )
        stderr_thread.start()
        try:
            stdout = _bounded_reader(process.stdout, MAX_DESKTOP_EXECUTION_RESPONSE_BYTES)
            exit_code = process.wait()
            stderr_thread.join()
            response = DesktopExecutionResponse(
                operation_id=request.operation_id,
                exit_code=exit_code,
                stdout=stdout.decode("utf-8"),
                stderr=bytes(diagnostics).decode("utf-8", errors="replace"),
            )
            self._write_response(request_id, response)
        except (OSError, UnicodeError, ValidationError, ValueError):
            if process.poll() is None:
                process.kill()
                process.wait()
            stderr_thread.join(timeout=1)
            self._emit_error(
                request_id=request_id,
                operation_id=request.operation_id,
                code="controller.execution-response-failed",
            )
            self._clear(process)
            return

        with self._lock:
            if self._process is process:
                self._process = None
                self._operation_id = None
                self._thread = None
            self._emit(
                DesktopControllerCompleted(
                    controller_id=self._controller_id,
                    request_id=request_id,
                    operation_id=request.operation_id,
                    exit_code=exit_code,
                )
            )

    def _collect_stderr(
        self,
        request_id: str,
        operation_id: str,
        stream: BinaryIO,
        diagnostics: bytearray,
    ) -> None:
        for raw_line in stream:
            if len(raw_line) > MAX_DESKTOP_CONTROLLER_LINE_BYTES:
                _append_bounded(diagnostics, raw_line, MAX_DESKTOP_EXECUTION_STDERR_BYTES)
                continue
            try:
                event = MACHINE_EVENT_ADAPTER.validate_json(raw_line)
            except ValidationError:
                _append_bounded(diagnostics, raw_line, MAX_DESKTOP_EXECUTION_STDERR_BYTES)
                continue
            if not isinstance(event, (StartedEvent, ProgressEvent)):
                _append_bounded(diagnostics, raw_line, MAX_DESKTOP_EXECUTION_STDERR_BYTES)
                continue
            self._emit(
                DesktopControllerProgress(
                    controller_id=self._controller_id,
                    request_id=request_id,
                    operation_id=operation_id,
                    progress=event,
                )
            )

    def _write_response(self, request_id: str, response: DesktopExecutionResponse) -> None:
        assert self._state_root is not None
        response_path = self._state_root / f"{request_id}.response.json"
        temporary_path = self._state_root / f".{request_id}.{uuid.uuid4().hex}.tmp"
        payload = encode_desktop_controller_message(response).encode("utf-8")
        if len(payload) > MAX_DESKTOP_EXECUTION_RESPONSE_BYTES:
            raise ValueError("desktop execution response exceeds its byte limit")
        descriptor = os.open(
            temporary_path,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o600,
        )
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            temporary_path.replace(response_path)
        finally:
            temporary_path.unlink(missing_ok=True)

    def _clear(self, process: subprocess.Popen[bytes]) -> None:
        with self._lock:
            if self._process is process:
                self._process = None
                self._operation_id = None
                self._thread = None

    def _emit_error(
        self,
        *,
        request_id: str,
        operation_id: str | None,
        code: str,
        retryable: bool = False,
    ) -> None:
        self._emit(
            DesktopControllerError.model_validate(
                {
                    "controller_id": self._controller_id,
                    "request_id": request_id,
                    "operation_id": operation_id,
                    "code": code,
                    "retryable": retryable,
                }
            )
        )


def _validated_state_root(path: Path | None) -> Path | None:
    if path is None:
        return None
    if not path.is_absolute():
        raise ValueError("desktop controller state root must be absolute")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink() or not path.is_dir():
        raise ValueError("desktop controller state root must be a regular directory")
    return path.resolve(strict=True)


def run_desktop_controller(
    *,
    input_lines: Iterable[str] | None = None,
    output: TextIO | None = None,
    process_id: int | None = None,
    controller_id: str | None = None,
    state_root: Path | None = None,
) -> None:
    """Serve the bounded desktop control plane and one local execution at a time."""
    lines = sys.stdin if input_lines is None else input_lines
    stream = sys.stdout if output is None else output
    identity = controller_id or uuid.uuid4().hex
    root = _validated_state_root(state_root)
    output_lock = threading.Lock()

    def emit(message: BaseModel) -> None:
        line = encode_desktop_controller_message(message) + "\n"
        with output_lock:
            stream.write(line)
            stream.flush()

    manager = _ExecutionManager(state_root=root, controller_id=identity, emit=emit)
    emit(
        DesktopControllerHello(
            controller_id=identity,
            process_id=process_id or os.getpid(),
            core_version=__version__,
            capabilities=_CONTROLLER_CAPABILITIES,
            max_request_bytes=MAX_DESKTOP_CONTROLLER_LINE_BYTES,
            max_execution_request_bytes=MAX_DESKTOP_EXECUTION_REQUEST_BYTES,
            max_execution_response_bytes=MAX_DESKTOP_EXECUTION_RESPONSE_BYTES,
        )
    )

    for raw_line in lines:
        if not raw_line.strip():
            continue
        if len(raw_line.encode("utf-8")) > MAX_DESKTOP_CONTROLLER_LINE_BYTES:
            emit(
                DesktopControllerError(
                    controller_id=identity,
                    code="controller.request-too-large",
                )
            )
            manager.shutdown()
            return
        try:
            command = decode_desktop_controller_command(raw_line)
        except (ValidationError, ValueError):
            emit(
                DesktopControllerError(
                    controller_id=identity,
                    code="controller.invalid-command",
                )
            )
            continue

        if isinstance(command, DesktopControllerPingCommand):
            emit(
                DesktopControllerPong(
                    controller_id=identity,
                    request_id=command.request_id,
                )
            )
        elif isinstance(command, DesktopControllerExecuteCommand):
            manager.execute(command)
        elif isinstance(command, DesktopControllerSignalCommand):
            manager.signal(command)
        elif isinstance(command, DesktopControllerShutdownCommand):
            manager.shutdown()
            emit(
                DesktopControllerStopped(
                    controller_id=identity,
                    request_id=command.request_id,
                )
            )
            return

    manager.shutdown()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--state-root", type=Path)
    arguments = parser.parse_args()
    try:
        run_desktop_controller(state_root=arguments.state_root)
    except (OSError, ValueError):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
