from __future__ import annotations

import signal
from datetime import datetime

import pytest

from raster_upscale.jobs.cancellation import (
    CancellationToken,
    JobInterrupted,
    PauseToken,
    capture_pause_signal,
    capture_sigint,
)


def test_cancellation_token_is_one_way_and_preserves_first_request() -> None:
    token = CancellationToken()
    assert token.requested is False

    first = token.cancel("first", source="ui")
    second = token.cancel("second", source="sigint")

    assert first is second
    assert isinstance(first.requested_at, datetime)
    assert token.requested is True
    with pytest.raises(JobInterrupted, match="first") as raised:
        token.raise_if_requested()
    assert raised.value.source == "ui"


def test_capture_sigint_requests_cooperative_stop_then_allows_hard_escape(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    handlers = []
    restored = object()
    monkeypatch.setattr(signal, "getsignal", lambda _signal: restored)
    monkeypatch.setattr(signal, "signal", lambda _signal, handler: handlers.append(handler))
    token = CancellationToken()

    with capture_sigint(token):
        handler = handlers[-1]
        handler(signal.SIGINT, None)
        assert token.requested is True
        with pytest.raises(KeyboardInterrupt):
            handler(signal.SIGINT, None)

    assert handlers[-1] is restored


def test_pause_token_is_one_way_and_preserves_first_request() -> None:
    token = PauseToken()
    assert token.requested is False

    first = token.pause("first", source="ui")
    second = token.pause("second", source="signal")

    assert first is second
    assert isinstance(first.requested_at, datetime)
    assert token.requested is True
    assert token.request is first


def test_capture_pause_signal_requests_a_safe_boundary_pause(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    handlers = []
    restored = object()
    monkeypatch.setattr(signal, "getsignal", lambda _signal: restored)
    monkeypatch.setattr(signal, "signal", lambda _signal, handler: handlers.append(handler))
    token = PauseToken()

    with capture_pause_signal(token):
        handler = handlers[-1]
        handler(signal.SIGUSR1, None)

    assert token.requested is True
    assert token.request is not None
    assert token.request.source == "sigusr1"
    assert handlers[-1] is restored
