from __future__ import annotations

import signal
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from types import FrameType
from typing import Any


class JobInterrupted(RuntimeError):
    """Raised at a safe boundary after an execution stop was requested."""

    def __init__(
        self,
        reason: str,
        *,
        source: str = "request",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(reason)
        self.reason = reason
        self.source = source
        self.details = dict(details or {})


@dataclass(frozen=True)
class CancellationRequest:
    reason: str
    source: str
    requested_at: datetime

    def to_details(self) -> dict[str, str]:
        return {
            "reason": self.reason,
            "source": self.source,
            "requested_at": self.requested_at.isoformat(),
        }


@dataclass(frozen=True)
class PauseRequest:
    reason: str
    source: str
    requested_at: datetime

    def to_details(self) -> dict[str, str]:
        return {
            "reason": self.reason,
            "source": self.source,
            "requested_at": self.requested_at.isoformat(),
        }


class CancellationToken:
    """Thread-safe, one-way cancellation signal shared by a complete job."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._lock = threading.Lock()
        self._request: CancellationRequest | None = None

    @property
    def requested(self) -> bool:
        return self._event.is_set()

    @property
    def request(self) -> CancellationRequest | None:
        with self._lock:
            return self._request

    def cancel(
        self,
        reason: str = "execution stop requested",
        *,
        source: str = "request",
    ) -> CancellationRequest:
        with self._lock:
            if self._request is None:
                self._request = CancellationRequest(
                    reason=reason,
                    source=source,
                    requested_at=datetime.now(UTC),
                )
                self._event.set()
            return self._request

    def raise_if_requested(self) -> None:
        request = self.request
        if request is not None:
            raise JobInterrupted(request.reason, source=request.source)


class PauseToken:
    """Thread-safe request observed only at an explicit durable boundary."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._lock = threading.Lock()
        self._request: PauseRequest | None = None

    @property
    def requested(self) -> bool:
        return self._event.is_set()

    @property
    def request(self) -> PauseRequest | None:
        with self._lock:
            return self._request

    def pause(
        self,
        reason: str = "pause requested at the next durable boundary",
        *,
        source: str = "request",
    ) -> PauseRequest:
        with self._lock:
            if self._request is None:
                self._request = PauseRequest(
                    reason=reason,
                    source=source,
                    requested_at=datetime.now(UTC),
                )
                self._event.set()
            return self._request


@contextmanager
def capture_sigint(token: CancellationToken) -> Iterator[None]:
    """Turn the first main-thread SIGINT into a cooperative stop request.

    A second SIGINT restores the usual immediate ``KeyboardInterrupt`` escape hatch.
    Non-main-thread callers simply use the token without changing signal handlers.
    """

    if threading.current_thread() is not threading.main_thread():
        yield
        return
    previous = signal.getsignal(signal.SIGINT)
    count = 0

    def handle_sigint(_signum: int, _frame: FrameType | None) -> None:
        nonlocal count
        count += 1
        if count == 1:
            token.cancel("SIGINT received", source="sigint")
            return
        raise KeyboardInterrupt

    signal.signal(signal.SIGINT, handle_sigint)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, previous)


@contextmanager
def capture_pause_signal(token: PauseToken) -> Iterator[None]:
    """Turn SIGUSR1 into a durable pause request on Unix-like hosts."""

    pause_signal = getattr(signal, "SIGUSR1", None)
    if pause_signal is None or threading.current_thread() is not threading.main_thread():
        yield
        return
    previous = signal.getsignal(pause_signal)

    def handle_pause(_signum: int, _frame: FrameType | None) -> None:
        token.pause("pause requested after the active batch item", source="sigusr1")

    signal.signal(pause_signal, handle_pause)
    try:
        yield
    finally:
        signal.signal(pause_signal, previous)
