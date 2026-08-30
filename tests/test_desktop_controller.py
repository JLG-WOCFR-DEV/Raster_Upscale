from __future__ import annotations

import io
import json
import subprocess
import sys
from typing import Literal

from raster_upscale.desktop.controller import run_desktop_controller
from raster_upscale.desktop.protocol import (
    DESKTOP_CONTROLLER_EVENT_ADAPTER,
    DESKTOP_CONTROLLER_PROTOCOL,
    MAX_DESKTOP_CONTROLLER_LINE_BYTES,
    DesktopControllerCommand,
    DesktopControllerPong,
    encode_desktop_controller_message,
)


def command(name: Literal["ping", "shutdown"], request_id: str) -> str:
    return encode_desktop_controller_message(
        DesktopControllerCommand(command=name, request_id=request_id)
    )


def test_controller_handshake_ping_and_shutdown_are_typed() -> None:
    output = io.StringIO()
    run_desktop_controller(
        input_lines=[command("ping", "probe-1"), command("shutdown", "stop-1")],
        output=output,
        process_id=42,
        controller_id="a" * 32,
    )

    events = [
        DESKTOP_CONTROLLER_EVENT_ADAPTER.validate_json(line)
        for line in output.getvalue().splitlines()
    ]
    assert [event.event for event in events] == ["hello", "pong", "stopped"]
    hello = json.loads(output.getvalue().splitlines()[0])
    assert hello["protocol"] == DESKTOP_CONTROLLER_PROTOCOL
    assert hello["process_id"] == 42
    assert hello["capabilities"] == ["ping", "shutdown"]
    assert hello["max_request_bytes"] == MAX_DESKTOP_CONTROLLER_LINE_BYTES
    assert isinstance(events[1], DesktopControllerPong)
    assert events[1].request_id == "probe-1"


def test_controller_rejects_unknown_and_oversized_requests_without_human_stdout() -> None:
    output = io.StringIO()
    run_desktop_controller(
        input_lines=[
            '{"schema_version":1,"command":"open-network","request_id":"bad"}\n',
            "x" * (MAX_DESKTOP_CONTROLLER_LINE_BYTES + 1),
        ],
        output=output,
        process_id=42,
        controller_id="b" * 32,
    )

    payloads = [json.loads(line) for line in output.getvalue().splitlines()]
    assert [payload["event"] for payload in payloads] == ["hello", "error", "error"]
    assert payloads[1]["code"] == "controller.invalid-command"
    assert payloads[2]["code"] == "controller.request-too-large"
    assert all(
        set(payload)
        <= {
            "schema_version",
            "protocol",
            "event",
            "controller_id",
            "process_id",
            "core_version",
            "capabilities",
            "max_request_bytes",
            "request_id",
            "code",
            "retryable",
        }
        for payload in payloads
    )


def test_controller_process_emits_handshake_before_reading_commands() -> None:
    process = subprocess.Popen(
        [sys.executable, "-m", "raster_upscale.desktop.controller"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    assert process.stdin is not None
    assert process.stdout is not None
    try:
        hello = DESKTOP_CONTROLLER_EVENT_ADAPTER.validate_json(process.stdout.readline())
        assert hello.event == "hello"
        process.stdin.write(command("shutdown", "stop-process") + "\n")
        process.stdin.flush()
        stopped = DESKTOP_CONTROLLER_EVENT_ADAPTER.validate_json(process.stdout.readline())
        assert stopped.event == "stopped"
        assert process.wait(timeout=5) == 0
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
