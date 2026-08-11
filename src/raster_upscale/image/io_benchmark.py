from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ImageIoBackendProbe(StrictModel):
    backend: Literal["pillow", "libvips"]
    status: Literal["available", "unavailable"]
    version: str | None = None
    reason: str | None = None


class ImageIoSample(StrictModel):
    seconds: float = Field(ge=0)
    peak_rss_bytes: int = Field(ge=0)
    output_bytes: int = Field(ge=0)
    output_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class ImageIoCaseResult(StrictModel):
    case_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    width: int = Field(ge=1)
    height: int = Field(ge=1)
    mode: str
    bit_depth: int | None = Field(default=None, ge=1)
    has_alpha: bool
    icc_profile_sha256: str | None = Field(
        default=None,
        pattern=r"^[0-9a-f]{64}$",
    )
    backend: Literal["pillow", "libvips"]
    status: Literal["succeeded", "failed", "unavailable"]
    samples: list[ImageIoSample] = Field(default_factory=list)
    median_seconds: float | None = Field(default=None, ge=0)
    max_peak_rss_bytes: int | None = Field(default=None, ge=0)
    geometry_preserved: bool | None = None
    alpha_preserved: bool | None = None
    bit_depth_preserved: bool | None = None
    icc_preserved: bool | None = None
    error: str | None = None

    @model_validator(mode="after")
    def validate_outcome(self) -> ImageIoCaseResult:
        if self.status == "succeeded":
            if not self.samples or self.median_seconds is None or self.max_peak_rss_bytes is None:
                raise ValueError("a successful I/O case requires samples and aggregates")
            checks = (
                self.geometry_preserved,
                self.alpha_preserved,
                self.bit_depth_preserved,
                self.icc_preserved,
            )
            if any(check is not True for check in checks):
                raise ValueError("a successful I/O case requires verified transport parity")
            if self.error is not None:
                raise ValueError("a successful I/O case cannot contain an error")
        elif not self.error:
            raise ValueError("an incomplete I/O case requires an explicit reason")
        return self


class ImageIoBenchmarkRecord(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["image-io-benchmark"] = "image-io-benchmark"
    created_at: datetime
    protocol: Literal["large-image-transport-v1"] = "large-image-transport-v1"
    repeat_count: int = Field(ge=1)
    minimum_large_image_pixels: int = Field(ge=1)
    environment: dict[str, Any]
    backends: list[ImageIoBackendProbe]
    cases: list[ImageIoCaseResult]
    coverage: dict[str, bool]
    decision_status: Literal["incomplete", "ready-for-human-review"]
    selected_backend: None = None
    limitations: list[str]

    @model_validator(mode="after")
    def validate_decision_gate(self) -> ImageIoBenchmarkRecord:
        required = {"large_image", "alpha", "icc", "sixteen_bit"}
        if set(self.coverage) != required:
            raise ValueError("I/O benchmark coverage keys do not match the frozen protocol")
        complete = all(self.coverage.values()) and all(
            case.status == "succeeded" for case in self.cases
        )
        expected = "ready-for-human-review" if complete else "incomplete"
        if self.decision_status != expected:
            raise ValueError("I/O benchmark decision status disagrees with its evidence")
        return self
