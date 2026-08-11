from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BatchItemStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"


class BatchInputRecord(StrictModel):
    item_id: str = Field(pattern=r"^item-[0-9]{6}$")
    source_path: str
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_width: int = Field(ge=1)
    source_height: int = Field(ge=1)
    target_width: int = Field(ge=1)
    target_height: int = Field(ge=1)
    relative_output: str
    destination: str
    conflict_action: Literal["use", "skip", "rename", "overwrite"]


class BatchItemAttempt(StrictModel):
    number: int = Field(ge=1)
    status: Literal["succeeded", "failed", "skipped", "interrupted", "invalidated"]
    run_id: str | None = None
    run_directory: str | None = None
    output_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    error: str | None = None


class BatchItemRecord(StrictModel):
    input: BatchInputRecord
    status: BatchItemStatus = BatchItemStatus.PENDING
    run_id: str | None = None
    run_directory: str | None = None
    canonical_output: str | None = None
    canonical_output_sha256: str | None = Field(
        default=None,
        pattern=r"^[0-9a-f]{64}$",
    )
    delivered_output: str | None = None
    delivered_output_sha256: str | None = Field(
        default=None,
        pattern=r"^[0-9a-f]{64}$",
    )
    error: str | None = None
    attempts: list[BatchItemAttempt] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_outcome(self) -> BatchItemRecord:
        if self.status is BatchItemStatus.SUCCEEDED:
            required = (
                self.run_id,
                self.run_directory,
                self.canonical_output,
                self.canonical_output_sha256,
                self.delivered_output,
                self.delivered_output_sha256,
            )
            if any(value is None for value in required):
                raise ValueError("a succeeded batch item requires run and output evidence")
            if self.error is not None:
                raise ValueError("a succeeded batch item cannot contain an error")
        if self.status is BatchItemStatus.FAILED and not self.error:
            raise ValueError("a failed batch item requires an error")
        return self


class BatchRecord(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["user-batch"] = "user-batch"
    batch_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    created_at: datetime
    completed_at: datetime | None = None
    plan_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_id: str
    device: str
    dtype: str
    actual_dtype: str | None = None
    seed: int | None
    scale: float = Field(gt=0)
    parameters: dict[str, Any] = Field(default_factory=dict)
    output_root: str
    output_directory: str
    preserve_tree: bool = False
    name_suffix: str = "-upscaled"
    conflict_policy: Literal["fail", "skip", "rename", "overwrite"] = "fail"
    pipeline: dict[str, Any] = Field(
        default_factory=lambda: {
            "decode_capacity": 1,
            "inference_lanes": 1,
            "encode_capacity": 1,
            "backpressure": "sequential",
        }
    )
    model_session: dict[str, Any] = Field(default_factory=dict)
    items: list[BatchItemRecord]
    error: str | None = None

    @model_validator(mode="after")
    def validate_items(self) -> BatchRecord:
        identifiers = [item.input.item_id for item in self.items]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("batch item ids must be unique")
        destinations = [item.input.destination for item in self.items]
        if len(destinations) != len(set(destinations)):
            raise ValueError("batch destinations must be unique")
        return self
