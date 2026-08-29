from __future__ import annotations

import time
from collections.abc import Callable
from enum import StrEnum
from typing import Literal, Protocol, TextIO

from pydantic import BaseModel, ConfigDict, Field, model_validator

from raster_upscale.contracts.machine import JsonLineWriter, MachineEventEmitter


class ProgressMode(StrEnum):
    AUTO = "auto"
    PLAIN = "plain"
    JSONL = "jsonl"
    OFF = "off"


class ProgressUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operation_id: str | None = None
    event: Literal["phase-started", "progress", "phase-completed"]
    phase: str = Field(min_length=1)
    current: int = Field(ge=0)
    total: int | None = Field(default=None, ge=0)
    unit: str = Field(min_length=1)
    elapsed_seconds: float = Field(ge=0)
    phase_elapsed_seconds: float = Field(ge=0)
    eta_seconds: float | None = Field(default=None, ge=0)
    eta_is_estimate: bool = False
    message: str | None = None

    @model_validator(mode="after")
    def validate_progress(self) -> ProgressUpdate:
        if self.total is not None and self.current > self.total:
            raise ValueError("progress current cannot exceed total")
        if self.eta_is_estimate and self.eta_seconds is None:
            raise ValueError("estimated ETA requires eta_seconds")
        if (
            self.event == "phase-completed"
            and self.total is not None
            and self.current != self.total
        ):
            raise ValueError("completed phase progress must reach total")
        return self


class ProgressCallback(Protocol):
    def __call__(self, update: ProgressUpdate) -> None: ...


class ProgressTracker:
    """Create monotone phase progress with a deliberately conservative ETA."""

    def __init__(
        self,
        callback: ProgressCallback | None,
        *,
        operation_id: str | None = None,
        clock: Callable[[], float] | None = None,
        min_eta_samples: int = 2,
    ) -> None:
        if min_eta_samples < 1:
            raise ValueError("min_eta_samples must be positive")
        self._callback = callback
        self._operation_id = operation_id
        self._clock = clock or time.monotonic
        self._operation_started = self._clock()
        self._phase: str | None = None
        self._phase_started = self._operation_started
        self._current = 0
        self._total: int | None = None
        self._unit = "items"
        self._min_eta_samples = min_eta_samples

    def begin(
        self,
        phase: str,
        *,
        total: int | None = None,
        unit: str = "items",
        message: str | None = None,
    ) -> ProgressUpdate:
        now = self._clock()
        self._phase = phase
        self._phase_started = now
        self._current = 0
        self._total = total
        self._unit = unit
        return self._emit(
            event="phase-started",
            now=now,
            current=0,
            total=total,
            unit=unit,
            eta_seconds=None,
            eta_is_estimate=False,
            message=message,
        )

    def update(
        self,
        current: int,
        *,
        message: str | None = None,
    ) -> ProgressUpdate:
        if self._phase is None:
            raise RuntimeError("progress phase has not been started")
        if current < self._current:
            raise ValueError("progress current cannot move backwards")
        if self._total is not None and current > self._total:
            raise ValueError("progress current cannot exceed total")
        now = self._clock()
        phase_elapsed = max(0.0, now - self._phase_started)
        eta: float | None = None
        estimated = False
        if self._total is not None:
            remaining = self._total - current
            if remaining == 0:
                eta = 0.0
            elif current >= self._min_eta_samples and phase_elapsed > 0:
                eta = phase_elapsed / current * remaining
                estimated = True
        self._current = current
        event = (
            "phase-completed"
            if self._total is not None and current == self._total
            else "progress"
        )
        return self._emit(
            event=event,
            now=now,
            current=current,
            total=self._total,
            unit=self._unit,
            eta_seconds=eta,
            eta_is_estimate=estimated,
            message=message,
        )

    def _emit(
        self,
        *,
        event: Literal["phase-started", "progress", "phase-completed"],
        now: float,
        current: int,
        total: int | None,
        unit: str,
        eta_seconds: float | None,
        eta_is_estimate: bool,
        message: str | None,
    ) -> ProgressUpdate:
        update = ProgressUpdate(
            operation_id=self._operation_id,
            event=event,
            phase=self._phase or "unknown",
            current=current,
            total=total,
            unit=unit,
            elapsed_seconds=max(0.0, now - self._operation_started),
            phase_elapsed_seconds=max(0.0, now - self._phase_started),
            eta_seconds=eta_seconds,
            eta_is_estimate=eta_is_estimate,
            message=message,
        )
        if self._callback is not None:
            self._callback(update)
        return update


class PlainProgressReporter:
    def __init__(self, stream: TextIO) -> None:
        self._stream = stream

    def __call__(self, update: ProgressUpdate) -> None:
        count = str(update.current)
        if update.total is not None:
            count = f"{count}/{update.total}"
        parts = [
            f"[{update.phase}] {count} {update.unit}",
            f"elapsed={_duration(update.elapsed_seconds)}",
        ]
        if update.eta_is_estimate and update.eta_seconds is not None:
            parts.append(f"ETA≈{_duration(update.eta_seconds)} (estimate)")
        if update.message:
            parts.append(update.message)
        self._stream.write(" · ".join(parts) + "\n")
        self._stream.flush()


class MachineProgressReporter:
    def __init__(self, emitter: MachineEventEmitter) -> None:
        self._emitter = emitter
        self._started = False

    def __call__(self, update: ProgressUpdate) -> None:
        if update.operation_id not in {None, self._emitter.operation_id}:
            raise ValueError("progress operation_id does not match machine emitter")
        if not self._started:
            self._emitter.started(phase=update.phase, message=update.message)
            self._started = True
        self._emitter.progress(
            update.current,
            total=update.total,
            unit=update.unit,
            phase=update.phase,
            message=update.message,
            elapsed_seconds=update.elapsed_seconds,
            phase_elapsed_seconds=update.phase_elapsed_seconds,
            eta_seconds=update.eta_seconds,
            eta_is_estimate=update.eta_is_estimate,
        )


class CanonicalMachineProgressReporter:
    """Bridge nested progress trackers onto one machine-operation identity."""

    def __init__(self, emitter: MachineEventEmitter) -> None:
        self._emitter = emitter
        self._reporter = MachineProgressReporter(emitter)

    def __call__(self, update: ProgressUpdate) -> None:
        normalized = update.model_copy(update={"operation_id": self._emitter.operation_id})
        self._reporter(normalized)


def resolve_plain_progress(
    mode: ProgressMode,
    *,
    stream: TextIO,
    machine_result: bool,
    command: str | None = None,
) -> ProgressCallback | None:
    if mode is ProgressMode.OFF:
        return None
    if mode is ProgressMode.JSONL:
        if not command:
            raise ValueError("JSONL progress requires a command name")
        return CanonicalMachineProgressReporter(
            MachineEventEmitter(command=command, writer=JsonLineWriter(stream))
        )
    if mode is ProgressMode.AUTO and (machine_result or not stream.isatty()):
        return None
    return PlainProgressReporter(stream)


def _duration(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes, remainder = divmod(int(round(seconds)), 60)
    if minutes < 60:
        return f"{minutes}m{remainder:02d}s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h{minutes:02d}m"
