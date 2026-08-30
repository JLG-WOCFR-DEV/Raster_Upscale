from __future__ import annotations

import json
from typing import Annotated, Final, Literal, TypeAlias

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

DESKTOP_CONTROLLER_PROTOCOL: Final = "raster-upscale-desktop-controller"
DESKTOP_CONTROLLER_SCHEMA_VERSION: Final = 1
MAX_DESKTOP_CONTROLLER_LINE_BYTES: Final = 64 * 1024


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DesktopControllerCommand(StrictModel):
    schema_version: Literal[1] = DESKTOP_CONTROLLER_SCHEMA_VERSION
    command: Literal["ping", "shutdown"]
    request_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9._-]+$")


class DesktopControllerHello(StrictModel):
    schema_version: Literal[1] = DESKTOP_CONTROLLER_SCHEMA_VERSION
    protocol: Literal["raster-upscale-desktop-controller"] = DESKTOP_CONTROLLER_PROTOCOL
    event: Literal["hello"] = "hello"
    controller_id: str = Field(min_length=32, max_length=32, pattern=r"^[0-9a-f]{32}$")
    process_id: int = Field(gt=0)
    core_version: str = Field(min_length=1, max_length=80)
    capabilities: list[Literal["ping", "shutdown"]]
    max_request_bytes: int = Field(gt=0, le=MAX_DESKTOP_CONTROLLER_LINE_BYTES)


class DesktopControllerPong(StrictModel):
    schema_version: Literal[1] = DESKTOP_CONTROLLER_SCHEMA_VERSION
    protocol: Literal["raster-upscale-desktop-controller"] = DESKTOP_CONTROLLER_PROTOCOL
    event: Literal["pong"] = "pong"
    controller_id: str = Field(min_length=32, max_length=32, pattern=r"^[0-9a-f]{32}$")
    request_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9._-]+$")


class DesktopControllerStopped(StrictModel):
    schema_version: Literal[1] = DESKTOP_CONTROLLER_SCHEMA_VERSION
    protocol: Literal["raster-upscale-desktop-controller"] = DESKTOP_CONTROLLER_PROTOCOL
    event: Literal["stopped"] = "stopped"
    controller_id: str = Field(min_length=32, max_length=32, pattern=r"^[0-9a-f]{32}$")
    request_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9._-]+$")


class DesktopControllerError(StrictModel):
    schema_version: Literal[1] = DESKTOP_CONTROLLER_SCHEMA_VERSION
    protocol: Literal["raster-upscale-desktop-controller"] = DESKTOP_CONTROLLER_PROTOCOL
    event: Literal["error"] = "error"
    controller_id: str = Field(min_length=32, max_length=32, pattern=r"^[0-9a-f]{32}$")
    request_id: str | None = Field(default=None, max_length=80)
    code: Literal["controller.invalid-command", "controller.request-too-large"]
    retryable: bool = False


DesktopControllerEvent: TypeAlias = Annotated[
    DesktopControllerHello
    | DesktopControllerPong
    | DesktopControllerStopped
    | DesktopControllerError,
    Field(discriminator="event"),
]
DESKTOP_CONTROLLER_EVENT_ADAPTER: TypeAdapter[DesktopControllerEvent] = TypeAdapter(
    DesktopControllerEvent
)


def encode_desktop_controller_message(message: BaseModel) -> str:
    return json.dumps(
        message.model_dump(mode="json"),
        ensure_ascii=False,
        separators=(",", ":"),
    )


def decode_desktop_controller_command(raw: str) -> DesktopControllerCommand:
    if len(raw.encode("utf-8")) > MAX_DESKTOP_CONTROLLER_LINE_BYTES:
        raise ValueError("desktop controller request exceeds its byte limit")
    return DesktopControllerCommand.model_validate_json(raw)
