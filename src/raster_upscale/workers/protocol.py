from __future__ import annotations

import json
import sys

if sys.version_info >= (3, 11):  # noqa: UP036 - isolated workers may still use Python 3.10
    from enum import StrEnum
else:  # Python 3.10 worker environments
    from enum import Enum

    class StrEnum(str, Enum):  # noqa: UP042 - worker envs may still use Python 3.10
        pass


from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from raster_upscale.storage import write_json_atomic


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WorkerStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class WorkerGeometry(StrictModel):
    source_width: int
    source_height: int
    target_width: int
    target_height: int
    effective_scale_x: float
    effective_scale_y: float


class WorkerRequest(StrictModel):
    protocol_version: Literal[1, 2] = 1
    request_id: str
    model_id: str
    input_path: str
    output_path: str
    run_directory: str
    device: str
    dtype: str
    seed: int | None = None
    geometry: WorkerGeometry
    parameters: dict[str, Any] = Field(default_factory=dict)
    model_path: str | None = None
    manifest: dict[str, Any] = Field(default_factory=dict)


class WorkerError(StrictModel):
    type: str
    message: str
    traceback: str | None = None


class WorkerResponse(StrictModel):
    protocol_version: Literal[1, 2] = 1
    request_id: str
    status: WorkerStatus
    output_path: str | None = None
    warnings: list[str] = Field(default_factory=list)
    artifacts: dict[str, str] = Field(default_factory=dict)
    metrics: dict[str, Any] = Field(default_factory=dict)
    error: WorkerError | None = None


class PersistentCommand(StrictModel):
    protocol_version: Literal[2] = 2
    event: Literal["load", "run", "shutdown"]
    request_id: str | None = None
    request_path: str | None = None
    response_path: str | None = None
    model_id: str | None = None
    session_directory: str | None = None
    device: str | None = None
    dtype: str | None = None
    seed: int | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    model_path: str | None = None
    manifest: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_event_fields(self) -> PersistentCommand:
        if self.event == "load":
            if not self.model_id or not self.session_directory:
                raise ValueError("load events require model_id and session_directory")
        elif self.event == "run" and (
            not self.request_id or not self.request_path or not self.response_path
        ):
            raise ValueError("run events require request_id, request_path and response_path")
        return self


class PersistentEvent(StrictModel):
    protocol_version: Literal[2] = 2
    event: Literal["ready", "completed", "fatal", "stopped"]
    request_id: str | None = None
    status: WorkerStatus | None = None
    message: str | None = None
    worker_id: str | None = None
    metrics: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_event_fields(self) -> PersistentEvent:
        if self.event == "completed" and (not self.request_id or self.status is None):
            raise ValueError("completed events require request_id and status")
        if self.event == "fatal" and not self.message:
            raise ValueError("fatal events require a message")
        return self


def read_request(path: Path) -> WorkerRequest:
    return WorkerRequest.model_validate_json(path.read_text(encoding="utf-8"))


def read_response(path: Path) -> WorkerResponse:
    return WorkerResponse.model_validate_json(path.read_text(encoding="utf-8"))


def write_request(path: Path, request: WorkerRequest) -> None:
    write_json_atomic(path, request.model_dump(mode="json"))


def write_response(path: Path, response: WorkerResponse) -> None:
    write_json_atomic(path, response.model_dump(mode="json"))


def runtime_resolution_payload(
    manifest: dict[str, Any],
    *,
    provider: str,
    device: str,
    dtype: str,
) -> dict[str, Any]:
    """Report actual load values against the manifest's declared runtime contract."""

    runtime = manifest.get("runtime")
    if not isinstance(runtime, dict):
        raise ValueError("manifest does not contain a runtime contract")
    conversion = runtime.get("conversion")
    cache = runtime.get("cache")
    if not isinstance(conversion, dict) or not isinstance(cache, dict):
        raise ValueError("runtime contract does not declare conversion and cache")
    return {
        "runtime_id": runtime.get("id"),
        "framework": runtime.get("framework"),
        "execution": runtime.get("execution"),
        "provider": provider,
        "device": device,
        "dtype": dtype,
        "conversion": conversion,
        "cache": cache,
    }


def encode_persistent_message(message: PersistentCommand | PersistentEvent) -> str:
    return json.dumps(message.model_dump(mode="json"), ensure_ascii=False, separators=(",", ":"))


def decode_persistent_command(raw: str) -> PersistentCommand:
    return PersistentCommand.model_validate_json(raw)


def decode_persistent_event(raw: str) -> PersistentEvent:
    return PersistentEvent.model_validate_json(raw)
