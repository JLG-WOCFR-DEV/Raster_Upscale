from __future__ import annotations

import json
import threading
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any, Literal, TextIO, TypeAlias, TypeVar

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MachineResultStatus(StrEnum):
    SUCCEEDED = "succeeded"
    PARTIAL = "partial"
    FAILED = "failed"


class MachineError(StrictModel):
    code: str = Field(pattern=r"^[a-z][a-z0-9_.-]*$")
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
    retryable: bool = False


class MachineWarning(StrictModel):
    code: str = Field(pattern=r"^[a-z][a-z0-9_.-]*$")
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class MachineResultEnvelope(StrictModel):
    schema_version: Literal[1] = 1
    command: str = Field(min_length=1)
    status: MachineResultStatus
    result: dict[str, Any] | None = None
    warnings: list[MachineWarning] = Field(default_factory=list)
    error: MachineError | None = None

    @model_validator(mode="after")
    def validate_outcome(self) -> MachineResultEnvelope:
        if self.status is MachineResultStatus.FAILED and self.error is None:
            raise ValueError("failed machine results require error")
        if self.status is not MachineResultStatus.FAILED and self.error is not None:
            raise ValueError("only failed machine results may contain error")
        return self


class ProgressValueV1(StrictModel):
    current: int = Field(ge=0)
    total: int | None = Field(default=None, ge=0)
    unit: str = "items"

    @model_validator(mode="after")
    def validate_bounds(self) -> ProgressValueV1:
        if self.total is not None and self.current > self.total:
            raise ValueError("progress current cannot exceed total")
        return self


class ArtifactValue(StrictModel):
    name: str = Field(min_length=1)
    path: str = Field(min_length=1)
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    media_type: str | None = None


class _EventBaseV1(StrictModel):
    schema_version: Literal[1] = 1
    command: str = Field(min_length=1)
    operation_id: str = Field(min_length=1)
    sequence: int = Field(ge=0)
    emitted_at: datetime
    phase: str | None = None
    message: str | None = None


class StartedEventV1(_EventBaseV1):
    event: Literal["started"] = "started"


class ProgressEventV1(_EventBaseV1):
    event: Literal["progress"] = "progress"
    progress: ProgressValueV1


class ArtifactEventV1(_EventBaseV1):
    event: Literal["artifact"] = "artifact"
    artifact: ArtifactValue


class WarningEventV1(_EventBaseV1):
    event: Literal["warning"] = "warning"
    warning: MachineWarning


class CompletedEventV1(_EventBaseV1):
    event: Literal["completed"] = "completed"
    result: dict[str, Any] = Field(default_factory=dict)


class FailedEventV1(_EventBaseV1):
    event: Literal["failed"] = "failed"
    error: MachineError


MachineEventV1: TypeAlias = Annotated[
    StartedEventV1
    | ProgressEventV1
    | ArtifactEventV1
    | WarningEventV1
    | CompletedEventV1
    | FailedEventV1,
    Field(discriminator="event"),
]
MACHINE_EVENT_V1_ADAPTER: TypeAdapter[MachineEventV1] = TypeAdapter(MachineEventV1)


class ProgressValue(StrictModel):
    current: int = Field(ge=0)
    total: int | None = Field(default=None, ge=0)
    unit: str = "items"
    elapsed_seconds: float = Field(ge=0)
    phase_elapsed_seconds: float = Field(ge=0)
    eta_seconds: float | None = Field(default=None, ge=0)
    eta_is_estimate: bool = False

    @model_validator(mode="after")
    def validate_bounds(self) -> ProgressValue:
        if self.total is not None and self.current > self.total:
            raise ValueError("progress current cannot exceed total")
        if self.eta_is_estimate and self.eta_seconds is None:
            raise ValueError("estimated ETA requires eta_seconds")
        return self


class _EventBase(StrictModel):
    schema_version: Literal[2] = 2
    command: str = Field(min_length=1)
    operation_id: str = Field(min_length=1)
    sequence: int = Field(ge=0)
    emitted_at: datetime
    phase: str | None = None
    message: str | None = None


class StartedEvent(_EventBase):
    event: Literal["started"] = "started"


class ProgressEvent(_EventBase):
    event: Literal["progress"] = "progress"
    progress: ProgressValue


class ArtifactEvent(_EventBase):
    event: Literal["artifact"] = "artifact"
    artifact: ArtifactValue


class WarningEvent(_EventBase):
    event: Literal["warning"] = "warning"
    warning: MachineWarning


class CompletedEvent(_EventBase):
    event: Literal["completed"] = "completed"
    result: dict[str, Any] = Field(default_factory=dict)


class FailedEvent(_EventBase):
    event: Literal["failed"] = "failed"
    error: MachineError


MachineEvent: TypeAlias = Annotated[
    StartedEvent | ProgressEvent | ArtifactEvent | WarningEvent | CompletedEvent | FailedEvent,
    Field(discriminator="event"),
]
MACHINE_EVENT_ADAPTER: TypeAdapter[MachineEvent] = TypeAdapter(MachineEvent)

EventT = TypeVar("EventT", bound=_EventBase)


class JsonLineWriter:
    """Thread-safe JSONL transport that never writes human diagnostics."""

    def __init__(self, stream: TextIO) -> None:
        self._stream = stream
        self._lock = threading.Lock()

    def write(self, value: BaseModel | dict[str, Any]) -> None:
        payload = value.model_dump(mode="json") if isinstance(value, BaseModel) else value
        line = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        with self._lock:
            self._stream.write(line + "\n")
            self._stream.flush()


class MachineEventEmitter:
    def __init__(
        self,
        *,
        command: str,
        writer: JsonLineWriter,
        operation_id: str | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if not command:
            raise ValueError("command must not be empty")
        self.command = command
        self.operation_id = operation_id or uuid.uuid4().hex
        self._writer = writer
        self._clock = clock or (lambda: datetime.now(UTC))
        self._sequence = 0
        self._terminal = False

    def started(self, *, phase: str | None = None, message: str | None = None) -> StartedEvent:
        return self._emit(StartedEvent, phase=phase, message=message)

    def progress(
        self,
        current: int,
        *,
        total: int | None = None,
        unit: str = "items",
        phase: str | None = None,
        message: str | None = None,
        elapsed_seconds: float = 0.0,
        phase_elapsed_seconds: float = 0.0,
        eta_seconds: float | None = None,
        eta_is_estimate: bool = False,
    ) -> ProgressEvent:
        return self._emit(
            ProgressEvent,
            phase=phase,
            message=message,
            progress=ProgressValue(
                current=current,
                total=total,
                unit=unit,
                elapsed_seconds=elapsed_seconds,
                phase_elapsed_seconds=phase_elapsed_seconds,
                eta_seconds=eta_seconds,
                eta_is_estimate=eta_is_estimate,
            ),
        )

    def artifact(
        self,
        *,
        name: str,
        path: Path | str,
        sha256: str | None = None,
        media_type: str | None = None,
        phase: str | None = None,
        message: str | None = None,
    ) -> ArtifactEvent:
        return self._emit(
            ArtifactEvent,
            phase=phase,
            message=message,
            artifact=ArtifactValue(
                name=name,
                path=str(path),
                sha256=sha256,
                media_type=media_type,
            ),
        )

    def warning(
        self,
        *,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
        phase: str | None = None,
    ) -> WarningEvent:
        return self._emit(
            WarningEvent,
            phase=phase,
            message=message,
            warning=MachineWarning(code=code, message=message, details=details or {}),
        )

    def completed(
        self,
        *,
        result: dict[str, Any] | None = None,
        phase: str | None = None,
        message: str | None = None,
    ) -> CompletedEvent:
        return self._emit(
            CompletedEvent,
            terminal=True,
            phase=phase,
            message=message,
            result=result or {},
        )

    def failed(
        self,
        *,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
        retryable: bool = False,
        phase: str | None = None,
    ) -> FailedEvent:
        return self._emit(
            FailedEvent,
            terminal=True,
            phase=phase,
            message=message,
            error=MachineError(
                code=code,
                message=message,
                details=details or {},
                retryable=retryable,
            ),
        )

    def _emit(
        self,
        event_type: type[EventT],
        *,
        terminal: bool = False,
        **payload: Any,
    ) -> EventT:
        if self._terminal:
            raise RuntimeError("cannot emit after a terminal machine event")
        event = event_type.model_validate(
            {
                "command": self.command,
                "operation_id": self.operation_id,
                "sequence": self._sequence,
                "emitted_at": self._clock(),
                **payload,
            }
        )
        self._writer.write(event)
        self._sequence += 1
        self._terminal = terminal
        return event


def write_machine_result(stream: TextIO, result: MachineResultEnvelope) -> None:
    JsonLineWriter(stream).write(result)
