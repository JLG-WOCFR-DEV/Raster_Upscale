from __future__ import annotations

import os
import sys
import uuid
from collections.abc import Iterable
from typing import TextIO

from pydantic import BaseModel, ValidationError

from raster_upscale import __version__
from raster_upscale.desktop.protocol import (
    MAX_DESKTOP_CONTROLLER_LINE_BYTES,
    DesktopControllerError,
    DesktopControllerHello,
    DesktopControllerPong,
    DesktopControllerStopped,
    decode_desktop_controller_command,
    encode_desktop_controller_message,
)


def run_desktop_controller(
    *,
    input_lines: Iterable[str] | None = None,
    output: TextIO | None = None,
    process_id: int | None = None,
    controller_id: str | None = None,
) -> None:
    """Serve the bounded desktop control plane without filesystem or network access."""
    lines = sys.stdin if input_lines is None else input_lines
    stream = sys.stdout if output is None else output
    identity = controller_id or uuid.uuid4().hex

    def emit(message: BaseModel) -> None:
        stream.write(encode_desktop_controller_message(message) + "\n")
        stream.flush()

    emit(
        DesktopControllerHello(
            controller_id=identity,
            process_id=process_id or os.getpid(),
            core_version=__version__,
            capabilities=["ping", "shutdown"],
            max_request_bytes=MAX_DESKTOP_CONTROLLER_LINE_BYTES,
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

        if command.command == "ping":
            emit(
                DesktopControllerPong(
                    controller_id=identity,
                    request_id=command.request_id,
                )
            )
            continue

        emit(
            DesktopControllerStopped(
                controller_id=identity,
                request_id=command.request_id,
            )
        )
        return


def main() -> int:
    run_desktop_controller()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
