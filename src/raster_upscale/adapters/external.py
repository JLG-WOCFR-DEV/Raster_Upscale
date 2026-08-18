from __future__ import annotations

import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from contextlib import suppress
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import BinaryIO

from raster_upscale.adapters.base import (
    AdapterResult,
    InferenceRequest,
    ModelAdapter,
    ModelLoadRequest,
    RuntimeContext,
)
from raster_upscale.jobs.cancellation import CancellationToken
from raster_upscale.manifests.schema import ExternalWorkerSpec, ModelManifest
from raster_upscale.storage import write_json_atomic
from raster_upscale.workers.isolation import isolate_worker_command, network_isolation_backend
from raster_upscale.workers.protocol import (
    PersistentCommand,
    PersistentEvent,
    WorkerGeometry,
    WorkerRequest,
    WorkerResponse,
    WorkerStatus,
    decode_persistent_event,
    encode_persistent_message,
    read_response,
    write_request,
)

_LOG_CHUNK_BYTES = 64 * 1024
_MAX_PROTOCOL_LINE_BYTES = 1024 * 1024
_MAX_PENDING_EVENTS = 64
_DEFAULT_WORKER_ENVIRONMENT = frozenset(
    {
        # Process discovery, locale, temporary files and platform user directories.
        "APPDATA",
        "COMSPEC",
        "CURL_CA_BUNDLE",
        "HOME",
        "HOMEDRIVE",
        "HOMEPATH",
        "LANG",
        "LC_ALL",
        "LC_CTYPE",
        "LOCALAPPDATA",
        "NO_COLOR",
        "PATH",
        "PATHEXT",
        "PROCESSOR_ARCHITECTURE",
        "PROCESSOR_ARCHITEW6432",
        "REQUESTS_CA_BUNDLE",
        "SSL_CERT_DIR",
        "SSL_CERT_FILE",
        "SYSTEMROOT",
        "TEMP",
        "TMP",
        "TMPDIR",
        "TZ",
        "USERPROFILE",
        "WINDIR",
        # Public cache placement and explicit offline/telemetry policy; credentials are
        # deliberately absent and require manifest passthrough.
        "HF_HOME",
        "HF_HUB_CACHE",
        "HF_HUB_DISABLE_TELEMETRY",
        "HF_HUB_ENABLE_HF_TRANSFER",
        "HF_HUB_OFFLINE",
        "HUGGINGFACE_HUB_CACHE",
        "TORCH_HOME",
        "TRANSFORMERS_CACHE",
        "TRANSFORMERS_OFFLINE",
        "XDG_CACHE_HOME",
        "SAFETENSORS_FAST_GPU",
        # Device selection, allocator and deterministic thread controls.
        "CUDA_CACHE_MAXSIZE",
        "CUDA_CACHE_PATH",
        "CUDA_DEVICE_ORDER",
        "CUDA_HOME",
        "CUDA_MODULE_LOADING",
        "CUDA_PATH",
        "CUDA_VISIBLE_DEVICES",
        "HIP_VISIBLE_DEVICES",
        "NVIDIA_DRIVER_CAPABILITIES",
        "NVIDIA_VISIBLE_DEVICES",
        "MLX_METAL_CACHE",
        "MLX_METAL_PREWARM",
        "PYTORCH_CUDA_ALLOC_CONF",
        "PYTORCH_ENABLE_MPS_FALLBACK",
        "ROCR_VISIBLE_DEVICES",
        "TOKENIZERS_PARALLELISM",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
        # Python stream and determinism controls. PYTHONPATH is intentionally opt-in.
        "PYTHONDONTWRITEBYTECODE",
        "PYTHONHASHSEED",
        "PYTHONIOENCODING",
        "PYTHONNOUSERSITE",
        "PYTHONSAFEPATH",
        "PYTHONUNBUFFERED",
        "PYTHONUTF8",
        "PYTHONWARNINGS",
    }
)


@dataclass(frozen=True)
class OneShotWorkerSession:
    spec: ExternalWorkerSpec
    command: tuple[str, ...]


@dataclass(frozen=True)
class _StreamClosed:
    stream_name: str


@dataclass(frozen=True)
class _LogStats:
    truncated: bool
    dropped_bytes: int
    retained_bytes: int


class _BoundedLogFile:
    def __init__(self, path: Path, max_bytes: int) -> None:
        self.path = path
        self.max_bytes = max_bytes
        self.retained_bytes = 0
        self.dropped_bytes = 0
        path.parent.mkdir(parents=True, exist_ok=True)
        self._stream = path.open("wb")
        self._closed = False

    def write(self, payload: bytes) -> None:
        if self._closed:
            return
        available = max(0, self.max_bytes - self.retained_bytes)
        retained = payload[:available]
        if retained:
            self._stream.write(retained)
            self._stream.flush()
            self.retained_bytes += len(retained)
        self.dropped_bytes += len(payload) - len(retained)

    def close(self) -> _LogStats:
        if not self._closed:
            self._stream.close()
            self._closed = True
        return _LogStats(
            truncated=self.dropped_bytes > 0,
            dropped_bytes=self.dropped_bytes,
            retained_bytes=self.retained_bytes,
        )


class _RotatingLog:
    """Two-segment binary log whose retained disk footprint never exceeds max_bytes."""

    def __init__(self, path: Path, max_bytes: int) -> None:
        self.path = path
        self.backup_path = path.with_name(path.name + ".1")
        self.max_bytes = max_bytes
        self.segment_bytes = max(1, max_bytes // 2)
        self._lock = threading.Lock()
        self._current_bytes = 0
        self._dropped_bytes = 0
        self._capture: _BoundedLogFile | None = None
        self._closed = False
        path.parent.mkdir(parents=True, exist_ok=True)
        self.backup_path.unlink(missing_ok=True)
        self._stream = path.open("wb")

    def write(self, payload: bytes) -> None:
        with self._lock:
            if self._closed:
                return
            if self._capture is not None:
                self._capture.write(payload)
            remaining = memoryview(payload)
            while remaining:
                if self._current_bytes >= self.segment_bytes:
                    self._rotate()
                available = self.segment_bytes - self._current_bytes
                chunk = remaining[:available]
                self._stream.write(chunk)
                self._stream.flush()
                self._current_bytes += len(chunk)
                remaining = remaining[len(chunk) :]

    def start_capture(self, path: Path, max_bytes: int) -> _BoundedLogFile:
        with self._lock:
            if self._capture is not None:
                raise RuntimeError(f"a log capture is already active for {self.path}")
            self._capture = _BoundedLogFile(path, max_bytes)
            return self._capture

    def finish_capture(self, capture: _BoundedLogFile) -> _LogStats:
        with self._lock:
            if self._capture is not capture:
                raise RuntimeError(f"log capture is not active for {self.path}")
            self._capture = None
            return capture.close()

    @property
    def dropped_bytes(self) -> int:
        with self._lock:
            return self._dropped_bytes

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._stream.close()
            self._closed = True

    def _rotate(self) -> None:
        self._stream.close()
        if self.backup_path.exists():
            self._dropped_bytes += self.backup_path.stat().st_size
            self.backup_path.unlink()
        os.replace(self.path, self.backup_path)
        self._stream = self.path.open("wb")
        self._current_bytes = 0


class PersistentWorkerState(StrEnum):
    HEALTHY = "healthy"
    POISONED = "poisoned"
    CLOSED = "closed"


class WorkerProtocolError(RuntimeError):
    """The worker transport or response violated the protocol contract."""


class WorkerExecutionError(RuntimeError):
    """One request failed while the persistent worker remains reusable."""


@dataclass
class PersistentWorkerSession:
    spec: ExternalWorkerSpec
    command: tuple[str, ...]
    process: subprocess.Popen[bytes]
    events: queue.Queue[PersistentEvent | _StreamClosed | BaseException]
    stdout_path: Path
    stderr_path: Path
    stdout_thread: threading.Thread
    stderr_thread: threading.Thread
    stdout_log: _RotatingLog
    stderr_log: _RotatingLog
    worker_id: str | None = None
    ready_metrics: dict[str, object] = field(default_factory=dict)
    request_count: int = 0
    state: PersistentWorkerState = PersistentWorkerState.HEALTHY
    poison_reason: str | None = None

    @property
    def closed(self) -> bool:
        return self.state is PersistentWorkerState.CLOSED


WorkerSession = OneShotWorkerSession | PersistentWorkerSession


class ExternalProcessAdapter(ModelAdapter):
    """Run research engines in isolated one-shot or persistent processes."""

    def availability(self, manifest: ModelManifest, runtime: RuntimeContext) -> tuple[bool, str]:
        worker = manifest.external_worker
        if worker is None or not worker.command:
            return False, "external worker command is not configured"
        try:
            command = _expand_command(worker.command, runtime.run_directory, None, None)
        except ValueError as exc:
            return False, str(exc)
        executable = command[0]
        if worker.network_access == "deny" and network_isolation_backend() is None:
            return False, (
                "external worker requires OS network isolation; install bubblewrap on Linux "
                "(macOS uses sandbox-exec)"
            )
        if Path(executable).is_file() or shutil.which(executable):
            return (
                True,
                f"external {worker.mode} worker configured: "
                f"{worker.environment or executable}",
            )
        return False, f"external worker executable was not found: {executable}"

    def load(
        self,
        manifest: ModelManifest,
        runtime: RuntimeContext,
        request: ModelLoadRequest,
    ) -> WorkerSession:
        worker = manifest.external_worker
        if worker is None or not worker.command:
            raise ValueError(f"Model '{manifest.id}' has no external worker command")
        if (
            manifest.checkpoint is not None
            and manifest.checkpoint.serialization == "pickle"
            and request.model_path is None
        ):
            raise ValueError(
                f"Model '{manifest.id}' uses pickle serialization; --model-path is required "
                "so integrity and quarantine policy are checked before worker startup"
            )
        command = tuple(worker.command)
        if worker.mode == "one-shot":
            return OneShotWorkerSession(spec=worker, command=command)
        return self._start_persistent_worker(manifest, runtime, request, worker, command)

    def infer(
        self,
        loaded_model: WorkerSession,
        manifest: ModelManifest,
        runtime: RuntimeContext,
        request: InferenceRequest,
    ) -> AdapterResult:
        if isinstance(loaded_model, PersistentWorkerSession):
            return self._infer_persistent(loaded_model, manifest, runtime, request)
        return self._infer_one_shot(loaded_model, manifest, runtime, request)

    def unload(self, loaded_model: WorkerSession) -> None:
        if not isinstance(loaded_model, PersistentWorkerSession) or loaded_model.closed:
            return
        if loaded_model.state is PersistentWorkerState.POISONED:
            _terminate_process(
                loaded_model,
                timeout_seconds=loaded_model.spec.shutdown_timeout_seconds,
                final_state=PersistentWorkerState.CLOSED,
            )
            return
        process = loaded_model.process
        try:
            try:
                _send_command(process, PersistentCommand(event="shutdown"))
                _wait_for_event(
                    loaded_model,
                    expected={"stopped"},
                    timeout_seconds=loaded_model.spec.shutdown_timeout_seconds,
                )
            except (RuntimeError, TimeoutError, BrokenPipeError):
                if process.poll() is None:
                    process.terminate()
            try:
                process.wait(timeout=loaded_model.spec.shutdown_timeout_seconds)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        finally:
            _terminate_process(
                loaded_model,
                timeout_seconds=loaded_model.spec.shutdown_timeout_seconds,
                final_state=PersistentWorkerState.CLOSED,
            )

    def _start_persistent_worker(
        self,
        manifest: ModelManifest,
        runtime: RuntimeContext,
        request: ModelLoadRequest,
        spec: ExternalWorkerSpec,
        raw_command: tuple[str, ...],
    ) -> PersistentWorkerSession:
        if any("{request}" in token or "{response}" in token for token in raw_command):
            raise ValueError("persistent worker commands cannot contain {request} or {response}")

        worker_directory = runtime.run_directory / "worker-session"
        worker_directory.mkdir(parents=True, exist_ok=True)
        stdout_path = worker_directory / "stdout.txt"
        stderr_path = worker_directory / "stderr.txt"
        expanded = _expand_command(list(raw_command), runtime.run_directory, None, None)
        isolated, _isolation_backend = isolate_worker_command(
            expanded,
            network_access=spec.network_access,
        )
        command = tuple(isolated)
        environment = _worker_environment(spec, runtime.cache_directory)
        working_directory = _working_directory(spec, runtime.run_directory)
        process = subprocess.Popen(
            list(command),
            cwd=working_directory,
            env=environment,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
        )
        if process.stdin is None or process.stdout is None or process.stderr is None:
            process.kill()
            raise RuntimeError("failed to open persistent worker pipes")

        events: queue.Queue[PersistentEvent | _StreamClosed | BaseException] = queue.Queue(
            maxsize=_MAX_PENDING_EVENTS
        )
        stdout_log = _RotatingLog(stdout_path, spec.max_stdout_bytes)
        stderr_log = _RotatingLog(stderr_path, spec.max_stderr_bytes)
        stdout_thread = threading.Thread(
            target=_read_protocol_stream,
            args=(process.stdout, stdout_log, events),
            name=f"upscale-worker-stdout-{process.pid}",
            daemon=True,
        )
        stderr_thread = threading.Thread(
            target=_copy_stream,
            args=(process.stderr, stderr_log),
            name=f"upscale-worker-stderr-{process.pid}",
            daemon=True,
        )
        session = PersistentWorkerSession(
            spec=spec,
            command=command,
            process=process,
            events=events,
            stdout_path=stdout_path,
            stderr_path=stderr_path,
            stdout_thread=stdout_thread,
            stderr_thread=stderr_thread,
            stdout_log=stdout_log,
            stderr_log=stderr_log,
        )
        stdout_thread.start()
        stderr_thread.start()

        load_command = PersistentCommand(
            event="load",
            model_id=manifest.id,
            session_directory=str(runtime.run_directory.resolve()),
            device=runtime.device,
            dtype=runtime.dtype,
            seed=request.seed,
            parameters=request.parameters,
            model_path=str(request.model_path.resolve()) if request.model_path else None,
            manifest=manifest.model_dump(mode="json"),
        )
        write_json_atomic(
            worker_directory / "load-command.json",
            load_command.model_dump(mode="json"),
        )
        try:
            _send_command(process, load_command)
            ready = _wait_for_event(
                session,
                expected={"ready"},
                timeout_seconds=spec.startup_timeout_seconds,
                cancellation=runtime.cancellation,
            )
        except Exception:
            _terminate_process(
                session,
                timeout_seconds=5,
                final_state=PersistentWorkerState.CLOSED,
            )
            raise
        session.worker_id = ready.worker_id
        session.ready_metrics = dict(ready.metrics)
        return session

    def _infer_one_shot(
        self,
        loaded_model: OneShotWorkerSession,
        manifest: ModelManifest,
        runtime: RuntimeContext,
        request: InferenceRequest,
    ) -> AdapterResult:
        paths = _worker_paths(runtime.run_directory)
        request_id = uuid.uuid4().hex
        protocol_request = _build_request(
            protocol_version=1,
            request_id=request_id,
            manifest=manifest,
            runtime=runtime,
            request=request,
        )
        write_request(paths.request, protocol_request)

        command = _expand_command(
            list(loaded_model.command), runtime.run_directory, paths.request, paths.response
        )
        original_command = loaded_model.spec.command or []
        if not any("{request}" in token for token in original_command):
            command.extend(["--request", str(paths.request)])
        if not any("{response}" in token for token in original_command):
            command.extend(["--response", str(paths.response)])
        command, isolation_backend = isolate_worker_command(
            command,
            network_access=loaded_model.spec.network_access,
        )

        return_code, stdout_stats, stderr_stats = _run_one_shot_process(
            command,
            cwd=_working_directory(loaded_model.spec, runtime.run_directory),
            env=_worker_environment(loaded_model.spec, runtime.cache_directory),
            timeout=loaded_model.spec.timeout_seconds,
            stdout_path=paths.stdout,
            stderr_path=paths.stderr,
            max_stdout_bytes=loaded_model.spec.max_stdout_bytes,
            max_stderr_bytes=loaded_model.spec.max_stderr_bytes,
            cancellation=runtime.cancellation,
        )
        response = _read_and_validate_response(
            paths.response,
            request_id=request_id,
            protocol_version=1,
            return_code=return_code,
            stderr_path=paths.stderr,
        )
        _raise_for_worker_failure(response)
        return _adapter_result_from_response(
            response=response,
            request=request,
            runtime=runtime,
            paths=paths,
            metrics={
                "worker_exit_code": return_code,
                "worker_environment": loaded_model.spec.environment,
                "worker_protocol_version": loaded_model.spec.protocol_version,
                "worker_mode": loaded_model.spec.mode,
                "worker_command": command,
                "worker_network_access": loaded_model.spec.network_access,
                "worker_isolation_backend": isolation_backend,
                **_log_metrics(stdout_stats, stderr_stats),
            },
        )

    def _infer_persistent(
        self,
        loaded_model: PersistentWorkerSession,
        manifest: ModelManifest,
        runtime: RuntimeContext,
        request: InferenceRequest,
    ) -> AdapterResult:
        _assert_persistent_worker_healthy(loaded_model)
        paths = _worker_paths(runtime.run_directory)
        request_id = uuid.uuid4().hex
        write_request(
            paths.request,
            _build_request(
                protocol_version=2,
                request_id=request_id,
                manifest=manifest,
                runtime=runtime,
                request=request,
            ),
        )
        stdout_capture = loaded_model.stdout_log.start_capture(
            paths.stdout,
            loaded_model.spec.max_stdout_bytes,
        )
        try:
            stderr_capture = loaded_model.stderr_log.start_capture(
                paths.stderr,
                loaded_model.spec.max_stderr_bytes,
            )
        except BaseException:
            loaded_model.stdout_log.finish_capture(stdout_capture)
            raise
        try:
            _send_command(
                loaded_model.process,
                PersistentCommand(
                    event="run",
                    request_id=request_id,
                    request_path=str(paths.request.resolve()),
                    response_path=str(paths.response.resolve()),
                ),
            )
            event = _wait_for_event(
                loaded_model,
                expected={"completed"},
                request_id=request_id,
                timeout_seconds=loaded_model.spec.timeout_seconds,
                cancellation=runtime.cancellation,
            )
            loaded_model.request_count += 1
            response = _read_and_validate_response(
                paths.response,
                request_id=request_id,
                protocol_version=2,
                return_code=None,
                stderr_path=paths.stderr,
            )
            if event.status != response.status:
                raise WorkerProtocolError(
                    "persistent worker event and response status disagree"
                )
        except BaseException as exc:
            _poison_session(loaded_model, exc)
            raise
        finally:
            stdout_stats = loaded_model.stdout_log.finish_capture(stdout_capture)
            stderr_stats = loaded_model.stderr_log.finish_capture(stderr_capture)

        _raise_for_worker_failure(response)
        metrics: dict[str, object] = {
            "worker_environment": loaded_model.spec.environment,
            "worker_protocol_version": loaded_model.spec.protocol_version,
            "worker_mode": loaded_model.spec.mode,
            "worker_command": list(loaded_model.command),
            "worker_network_access": loaded_model.spec.network_access,
            "worker_isolation_backend": (
                network_isolation_backend()
                if loaded_model.spec.network_access == "deny"
                else None
            ),
            "worker_pid": loaded_model.process.pid,
            "worker_id": loaded_model.worker_id,
            "worker_request_index": loaded_model.request_count,
            "worker_ready_metrics": loaded_model.ready_metrics,
            "worker_session_state": loaded_model.state.value,
            "worker_session_stdout_dropped_bytes": loaded_model.stdout_log.dropped_bytes,
            "worker_session_stderr_dropped_bytes": loaded_model.stderr_log.dropped_bytes,
            **_log_metrics(stdout_stats, stderr_stats),
        }
        metrics.update(event.metrics)
        try:
            return _adapter_result_from_response(
                response=response,
                request=request,
                runtime=runtime,
                paths=paths,
                metrics=metrics,
            )
        except Exception as exc:
            _poison_session(loaded_model, exc)
            raise


@dataclass(frozen=True)
class _WorkerPaths:
    request: Path
    response: Path
    stdout: Path
    stderr: Path


def _worker_paths(run_directory: Path) -> _WorkerPaths:
    directory = run_directory / "worker"
    directory.mkdir(parents=True, exist_ok=True)
    return _WorkerPaths(
        request=directory / "request.json",
        response=directory / "response.json",
        stdout=directory / "stdout.txt",
        stderr=directory / "stderr.txt",
    )


def _build_request(
    *,
    protocol_version: int,
    request_id: str,
    manifest: ModelManifest,
    runtime: RuntimeContext,
    request: InferenceRequest,
) -> WorkerRequest:
    return WorkerRequest(
        protocol_version=protocol_version,
        request_id=request_id,
        model_id=manifest.id,
        input_path=str(request.input_path.resolve()),
        output_path=str(request.output_path.resolve()),
        run_directory=str(runtime.run_directory.resolve()),
        device=runtime.device,
        dtype=runtime.dtype,
        seed=request.seed,
        geometry=WorkerGeometry(**request.geometry.__dict__),
        parameters=request.parameters,
        model_path=str(request.model_path.resolve()) if request.model_path else None,
        manifest=manifest.model_dump(mode="json"),
    )


def _read_and_validate_response(
    response_path: Path,
    *,
    request_id: str,
    protocol_version: int,
    return_code: int | None,
    stderr_path: Path,
) -> WorkerResponse:
    if not response_path.is_file():
        exit_description = f" returned {return_code}" if return_code is not None else ""
        raise WorkerProtocolError(
            f"External worker{exit_description} without response.json; see {stderr_path}"
        )
    try:
        response = read_response(response_path)
    except Exception as exc:
        raise WorkerProtocolError(
            f"External worker wrote an invalid response.json; see {stderr_path}: {exc}"
        ) from exc
    if response.protocol_version != protocol_version:
        raise WorkerProtocolError(
            "External worker response protocol_version does not match the request"
        )
    if response.request_id != request_id:
        raise WorkerProtocolError(
            "External worker response request_id does not match the request"
        )
    if return_code not in {None, 0} and response.status is WorkerStatus.SUCCEEDED:
        raise WorkerProtocolError(
            f"External worker reported success but exited with code {return_code}"
        )
    return response


def _raise_for_worker_failure(response: WorkerResponse) -> None:
    if response.status is WorkerStatus.FAILED:
        message = response.error.message if response.error else "worker reported failure"
        raise WorkerExecutionError(f"External worker failed: {message}")


def _adapter_result_from_response(
    *,
    response: WorkerResponse,
    request: InferenceRequest,
    runtime: RuntimeContext,
    paths: _WorkerPaths,
    metrics: dict[str, object],
) -> AdapterResult:
    output_path = Path(response.output_path or request.output_path).expanduser().resolve()
    _require_run_artifact(output_path, runtime.run_directory)
    if not output_path.is_file():
        raise FileNotFoundError(f"External worker output does not exist: {output_path}")

    artifacts: dict[str, Path] = {
        "worker_request": paths.request,
        "worker_response": paths.response,
        "worker_stdout": paths.stdout,
        "worker_stderr": paths.stderr,
    }
    for name, raw_path in response.artifacts.items():
        artifact_path = Path(raw_path).expanduser().resolve()
        _require_run_artifact(artifact_path, runtime.run_directory)
        if not artifact_path.exists():
            raise FileNotFoundError(f"Worker artifact '{name}' does not exist: {artifact_path}")
        artifacts[f"worker_{name}"] = artifact_path

    combined_metrics = dict(response.metrics)
    combined_metrics.update(metrics)
    return AdapterResult(
        output_path=output_path,
        warnings=tuple(response.warnings),
        artifacts=artifacts,
        metrics=combined_metrics,
    )


def _terminate_process(
    session: PersistentWorkerSession,
    *,
    timeout_seconds: int,
    final_state: PersistentWorkerState,
) -> None:
    process = session.process
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
    if process.stdin is not None:
        with suppress(BrokenPipeError, OSError):
            process.stdin.close()
    session.stdout_thread.join(timeout=2)
    session.stderr_thread.join(timeout=2)
    session.stdout_log.close()
    session.stderr_log.close()
    session.state = final_state


def _assert_persistent_worker_healthy(session: PersistentWorkerSession) -> None:
    if session.state is PersistentWorkerState.CLOSED:
        raise RuntimeError("persistent worker session is closed")
    if session.state is PersistentWorkerState.POISONED:
        detail = f": {session.poison_reason}" if session.poison_reason else ""
        raise RuntimeError(f"persistent worker session is poisoned{detail}")
    if session.process.poll() is not None:
        error = WorkerProtocolError(
            f"persistent worker exited with code {session.process.returncode}; "
            f"see {session.stderr_path}"
        )
        _poison_session(session, error)
        raise error


def _poison_session(
    session: PersistentWorkerSession,
    error: BaseException,
) -> None:
    if session.state is not PersistentWorkerState.HEALTHY:
        return
    session.state = PersistentWorkerState.POISONED
    session.poison_reason = f"{type(error).__name__}: {error}"
    _terminate_process(
        session,
        timeout_seconds=min(session.spec.shutdown_timeout_seconds, 5),
        final_state=PersistentWorkerState.POISONED,
    )


def _send_command(process: subprocess.Popen[bytes], command: PersistentCommand) -> None:
    if process.stdin is None or process.poll() is not None:
        raise BrokenPipeError("persistent worker stdin is unavailable")
    process.stdin.write((encode_persistent_message(command) + "\n").encode("utf-8"))
    process.stdin.flush()


def _wait_for_event(
    session: PersistentWorkerSession,
    *,
    expected: set[str],
    timeout_seconds: int,
    request_id: str | None = None,
    cancellation: CancellationToken | None = None,
) -> PersistentEvent:
    deadline = time.monotonic() + timeout_seconds
    while True:
        if cancellation is not None:
            cancellation.raise_if_requested()
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(
                f"persistent worker timed out waiting for {sorted(expected)}; "
                f"see {session.stderr_path}"
            )
        try:
            item = session.events.get(timeout=min(remaining, 0.5))
        except queue.Empty:
            if session.process.poll() is not None:
                raise RuntimeError(
                    f"persistent worker exited with code {session.process.returncode}; "
                    f"see {session.stderr_path}"
                ) from None
            continue
        if isinstance(item, BaseException):
            raise RuntimeError(f"persistent worker protocol reader failed: {item}") from item
        if isinstance(item, _StreamClosed):
            if session.process.poll() is not None:
                raise RuntimeError(
                    f"persistent worker {item.stream_name} closed with exit code "
                    f"{session.process.returncode}; see {session.stderr_path}"
                )
            continue
        if item.event == "fatal":
            raise RuntimeError(f"persistent worker failed: {item.message}")
        if item.event not in expected:
            raise WorkerProtocolError(
                f"persistent worker emitted unexpected event {item.event!r}; "
                f"expected {sorted(expected)}"
            )
        if request_id is not None and item.request_id != request_id:
            raise WorkerProtocolError(
                "persistent worker event request_id does not match the active request"
            )
        return item


def _run_one_shot_process(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout: int,
    stdout_path: Path,
    stderr_path: Path,
    max_stdout_bytes: int,
    max_stderr_bytes: int,
    cancellation: CancellationToken | None = None,
) -> tuple[int, _LogStats, _LogStats]:
    process = subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        bufsize=0,
    )
    if process.stdout is None or process.stderr is None:
        process.kill()
        raise RuntimeError("failed to open one-shot worker pipes")
    stdout_log = _BoundedLogFile(stdout_path, max_stdout_bytes)
    stderr_log = _BoundedLogFile(stderr_path, max_stderr_bytes)
    stdout_thread = threading.Thread(
        target=_copy_stream,
        args=(process.stdout, stdout_log),
        name=f"upscale-one-shot-stdout-{process.pid}",
        daemon=True,
    )
    stderr_thread = threading.Thread(
        target=_copy_stream,
        args=(process.stderr, stderr_log),
        name=f"upscale-one-shot-stderr-{process.pid}",
        daemon=True,
    )
    stdout_thread.start()
    stderr_thread.start()
    try:
        deadline = time.monotonic() + timeout
        while process.poll() is None:
            if cancellation is not None:
                cancellation.raise_if_requested()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(command, timeout)
            try:
                process.wait(timeout=min(remaining, 0.25))
            except subprocess.TimeoutExpired:
                continue
        return_code = process.returncode
    except BaseException:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
        raise
    finally:
        stdout_thread.join(timeout=5)
        stderr_thread.join(timeout=5)
        stdout_stats = stdout_log.close()
        stderr_stats = stderr_log.close()
    return return_code, stdout_stats, stderr_stats


def _read_protocol_stream(
    stream: BinaryIO,
    log: _RotatingLog,
    events: queue.Queue[PersistentEvent | _StreamClosed | BaseException],
) -> None:
    pending = bytearray()
    discarding_oversized_line = False
    log_error_reported = False
    try:
        while chunk := stream.read(_LOG_CHUNK_BYTES):
            try:
                log.write(chunk)
            except BaseException as exc:  # pragma: no cover - disk failure boundary
                if not log_error_reported:
                    _queue_transport_item(events, exc)
                    log_error_reported = True
            cursor = 0
            while cursor < len(chunk):
                if discarding_oversized_line:
                    newline = chunk.find(b"\n", cursor)
                    if newline < 0:
                        break
                    cursor = newline + 1
                    discarding_oversized_line = False
                    continue
                newline = chunk.find(b"\n", cursor)
                end = len(chunk) if newline < 0 else newline
                pending.extend(chunk[cursor:end])
                if len(pending) > _MAX_PROTOCOL_LINE_BYTES:
                    pending.clear()
                    discarding_oversized_line = newline < 0
                elif newline >= 0:
                    _decode_and_queue_event(pending, events)
                    pending.clear()
                if newline < 0:
                    break
                cursor = newline + 1
        if pending and not discarding_oversized_line:
            _decode_and_queue_event(pending, events)
    except BaseException as exc:  # pragma: no cover - defensive thread boundary
        _queue_transport_item(events, exc)
    finally:
        _queue_transport_item(events, _StreamClosed("stdout"))


def _decode_and_queue_event(
    raw: bytes,
    events: queue.Queue[PersistentEvent | _StreamClosed | BaseException],
) -> None:
    stripped = raw.strip()
    if not stripped:
        return
    try:
        event = decode_persistent_event(stripped.decode("utf-8", errors="replace"))
    except Exception:
        # Third-party libraries may print progress to stdout. It remains in the bounded
        # diagnostic log but is deliberately ignored by the JSON-line channel.
        return
    _queue_transport_item(events, event)


def _queue_transport_item(
    events: queue.Queue[PersistentEvent | _StreamClosed | BaseException],
    item: PersistentEvent | _StreamClosed | BaseException,
) -> None:
    try:
        events.put_nowait(item)
    except queue.Full:
        with suppress(queue.Empty):
            events.get_nowait()
        with suppress(queue.Full):
            events.put_nowait(WorkerProtocolError("persistent worker event queue overflow"))


def _copy_stream(stream: BinaryIO, log: _BoundedLogFile | _RotatingLog) -> None:
    logging_failed = False
    while chunk := stream.read(_LOG_CHUNK_BYTES):
        if logging_failed:
            continue
        try:
            log.write(chunk)
        except BaseException:  # pragma: no cover - keep draining a broken diagnostic sink
            logging_failed = True


def _log_metrics(stdout: _LogStats, stderr: _LogStats) -> dict[str, object]:
    return {
        "worker_stdout_truncated": stdout.truncated,
        "worker_stdout_dropped_bytes": stdout.dropped_bytes,
        "worker_stdout_retained_bytes": stdout.retained_bytes,
        "worker_stderr_truncated": stderr.truncated,
        "worker_stderr_dropped_bytes": stderr.dropped_bytes,
        "worker_stderr_retained_bytes": stderr.retained_bytes,
    }


def _worker_environment(
    spec: ExternalWorkerSpec,
    cache_directory: Path | None = None,
) -> dict[str, str]:
    inherited = _DEFAULT_WORKER_ENVIRONMENT.union(spec.environment_passthrough)
    environment = {name: os.environ[name] for name in inherited if name in os.environ}
    _normalise_pythonpath(environment)
    environment.update(spec.environment_variables)
    if cache_directory is not None:
        cache = cache_directory.resolve()
        cache.mkdir(parents=True, exist_ok=True)
        environment.update(
            {
                "RASTER_UPSCALE_RUNTIME_CACHE": str(cache),
                "CUDA_CACHE_PATH": str(cache / "cuda"),
                "TORCHINDUCTOR_CACHE_DIR": str(cache / "torchinductor"),
            }
        )
    if spec.environment:
        environment["RASTER_UPSCALE_WORKER_ENVIRONMENT"] = spec.environment
    return environment


def _working_directory(spec: ExternalWorkerSpec, fallback: Path) -> Path:
    return (
        Path(spec.working_directory).expanduser().resolve()
        if spec.working_directory
        else fallback
    )


def _expand_command(
    command: list[str],
    run_directory: Path,
    request_path: Path | None,
    response_path: Path | None,
) -> list[str]:
    replacements = {
        "{python}": sys.executable,
        "{run_directory}": str(run_directory.resolve()),
        "{request}": str(request_path.resolve()) if request_path else "{request}",
        "{response}": str(response_path.resolve()) if response_path else "{response}",
    }
    expanded: list[str] = []
    environment_pattern = re.compile(r"\{env:([A-Za-z_][A-Za-z0-9_]*)\}")
    for token in command:
        value = token
        for placeholder, replacement in replacements.items():
            value = value.replace(placeholder, replacement)

        def replace_environment(match: re.Match[str]) -> str:
            name = match.group(1)
            resolved = os.environ.get(name)
            if not resolved:
                raise ValueError(f"required worker environment variable is not set: {name}")
            return resolved

        value = environment_pattern.sub(replace_environment, value)
        expanded.append(value)
    return expanded


def _normalise_pythonpath(environment: dict[str, str]) -> None:
    raw = environment.get("PYTHONPATH")
    if not raw:
        return
    entries: list[str] = []
    for item in raw.split(os.pathsep):
        if not item:
            continue
        path = Path(item).expanduser()
        entries.append(str(path.resolve()) if not path.is_absolute() else str(path))
    environment["PYTHONPATH"] = os.pathsep.join(entries)


def _require_run_artifact(path: Path, run_directory: Path) -> None:
    try:
        path.relative_to(run_directory.resolve())
    except ValueError as exc:
        raise ValueError(f"External worker path escapes the run directory: {path}") from exc
