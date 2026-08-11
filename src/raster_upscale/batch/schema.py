from __future__ import annotations

from copy import deepcopy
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


class DeliveryFormat(StrEnum):
    PNG = "png"
    JPEG = "jpeg"
    WEBP = "webp"
    TIFF = "tiff"


class DeliverySpec(StrictModel):
    format: DeliveryFormat = DeliveryFormat.PNG
    extension: Literal[".png", ".jpg", ".webp", ".tif"] = ".png"
    media_type: Literal["image/png", "image/jpeg", "image/webp", "image/tiff"] = "image/png"
    bit_depth: Literal[8] = 8
    quality: int | None = Field(default=None, ge=1, le=100)
    color_transform: Literal["none"] = "none"
    icc_profile_policy: Literal["preserve"] = "preserve"
    metadata_policy: Literal["safe", "copy-legacy"] = "safe"
    alpha_policy: Literal["preserve", "reject"] = "preserve"
    encoding_parameters: dict[str, Any] = Field(
        default_factory=lambda: {"compress_level": 9, "optimize": False}
    )

    @model_validator(mode="after")
    def validate_format_contract(self) -> DeliverySpec:
        expected = {
            DeliveryFormat.PNG: (".png", "image/png", False, "preserve"),
            DeliveryFormat.JPEG: (".jpg", "image/jpeg", True, "reject"),
            DeliveryFormat.WEBP: (".webp", "image/webp", True, "preserve"),
            DeliveryFormat.TIFF: (".tif", "image/tiff", False, "preserve"),
        }[self.format]
        extension, media_type, needs_quality, alpha_policy = expected
        if self.extension != extension or self.media_type != media_type:
            raise ValueError("delivery extension/media type does not match its format")
        if (self.quality is not None) is not needs_quality:
            raise ValueError("delivery quality does not match its format contract")
        if self.alpha_policy != alpha_policy:
            raise ValueError("delivery alpha policy does not match its format contract")
        if self.metadata_policy == "copy-legacy" and self.format is not DeliveryFormat.PNG:
            raise ValueError("legacy copied delivery can only describe PNG")
        if self.metadata_policy == "safe":
            encoding = {
                DeliveryFormat.PNG: {"compress_level": 9, "optimize": False},
                DeliveryFormat.JPEG: {
                    "quality": self.quality,
                    "subsampling": 0,
                    "optimize": False,
                    "progressive": False,
                },
                DeliveryFormat.WEBP: {
                    "quality": self.quality,
                    "lossless": False,
                    "method": 6,
                    "exact": True,
                },
                DeliveryFormat.TIFF: {"compression": "tiff_deflate"},
            }[self.format]
            if self.encoding_parameters != encoding:
                raise ValueError("delivery encoding parameters do not match the v2 contract")
        return self


class DeliveryArtifact(StrictModel):
    path: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    format: DeliveryFormat
    media_type: Literal["image/png", "image/jpeg", "image/webp", "image/tiff"]
    width: int = Field(ge=1)
    height: int = Field(ge=1)
    mode: str | None = None
    has_alpha: bool | None = None
    bit_depth: Literal[8] | None = None
    quality: int | None = Field(default=None, ge=1, le=100)
    color_transform: Literal["none"] = "none"
    icc_profile_policy: Literal["preserve"] = "preserve"
    source_icc_profile_sha256: str | None = Field(
        default=None,
        pattern=r"^[0-9a-f]{64}$",
    )
    output_icc_profile_sha256: str | None = Field(
        default=None,
        pattern=r"^[0-9a-f]{64}$",
    )
    output_icc_profile_bytes: int = Field(ge=0)
    metadata_policy: Literal["safe", "copy-legacy"]
    exif_present: bool | None
    alpha_policy: Literal["preserve", "reject"]
    transformations: list[dict[str, Any]] = Field(default_factory=list)
    encoding_parameters: dict[str, Any] = Field(default_factory=dict)
    verification_status: Literal["verified", "legacy-unverified"] = "verified"

    @model_validator(mode="after")
    def validate_verified_artifact(self) -> DeliveryArtifact:
        media_type = {
            DeliveryFormat.PNG: "image/png",
            DeliveryFormat.JPEG: "image/jpeg",
            DeliveryFormat.WEBP: "image/webp",
            DeliveryFormat.TIFF: "image/tiff",
        }[self.format]
        if self.media_type != media_type:
            raise ValueError("delivery artifact media type does not match its format")
        if self.verification_status == "verified":
            if self.mode is None or self.has_alpha is None or self.bit_depth != 8:
                raise ValueError("verified delivery requires mode, alpha, and bit depth")
            if self.exif_present is None or self.metadata_policy != "safe":
                raise ValueError("verified delivery requires a checked safe metadata policy")
            if self.source_icc_profile_sha256 != self.output_icc_profile_sha256:
                raise ValueError("verified delivery must preserve the canonical ICC identity")
        return self


class BatchInputRecord(StrictModel):
    item_id: str = Field(pattern=r"^item-[0-9]{6}$")
    source_path: str
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_width: int = Field(ge=1)
    source_height: int = Field(ge=1)
    source_has_alpha: bool | None = None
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
    delivery: DeliveryArtifact | None = None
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
                self.delivery,
            )
            if any(value is None for value in required):
                raise ValueError("a succeeded batch item requires run and output evidence")
            if self.error is not None:
                raise ValueError("a succeeded batch item cannot contain an error")
            assert self.delivery is not None
            if (
                self.delivery.path != self.delivered_output
                or self.delivery.sha256 != self.delivered_output_sha256
            ):
                raise ValueError("delivery artifact and compatibility fields disagree")
        if self.status is BatchItemStatus.FAILED and not self.error:
            raise ValueError("a failed batch item requires an error")
        return self


class BatchRecord(StrictModel):
    schema_version: Literal[2] = 2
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
    delivery_spec: DeliverySpec = Field(default_factory=DeliverySpec)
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

    @model_validator(mode="before")
    @classmethod
    def migrate_legacy_schema(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        version = value.get("schema_version", 2)
        if isinstance(version, bool) or not isinstance(version, int):
            raise ValueError("user-batch schema_version must be an integer")
        if version > 2:
            raise ValueError(f"user-batch schema version {version} is newer than supported 2")
        if version < 1:
            raise ValueError(f"unsupported user-batch schema_version {version}")
        if version == 2:
            return value
        migrated = deepcopy(value)
        migrated["schema_version"] = 2
        migrated["delivery_spec"] = {
            "format": "png",
            "extension": ".png",
            "media_type": "image/png",
            "bit_depth": 8,
            "quality": None,
            "color_transform": "none",
            "icc_profile_policy": "preserve",
            "metadata_policy": "copy-legacy",
            "alpha_policy": "preserve",
            "encoding_parameters": {"legacy": "byte-identical-copy"},
        }
        for item in migrated.get("items", []):
            source = item.get("input")
            if isinstance(source, dict):
                source.setdefault("source_has_alpha", None)
            if item.get("status") != "succeeded":
                item["delivery"] = None
                continue
            item["delivery"] = {
                "path": item["delivered_output"],
                "sha256": item["delivered_output_sha256"],
                "format": "png",
                "media_type": "image/png",
                "width": item["input"]["target_width"],
                "height": item["input"]["target_height"],
                "mode": None,
                "has_alpha": None,
                "bit_depth": None,
                "quality": None,
                "color_transform": "none",
                "icc_profile_policy": "preserve",
                "source_icc_profile_sha256": None,
                "output_icc_profile_sha256": None,
                "output_icc_profile_bytes": 0,
                "metadata_policy": "copy-legacy",
                "exif_present": None,
                "alpha_policy": "preserve",
                "transformations": [{"operation": "legacy-byte-identical-copy"}],
                "encoding_parameters": {"legacy": "unverified"},
                "verification_status": "legacy-unverified",
            }
        return migrated

    @model_validator(mode="after")
    def validate_items(self) -> BatchRecord:
        identifiers = [item.input.item_id for item in self.items]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("batch item ids must be unique")
        destinations = [item.input.destination for item in self.items]
        if len(destinations) != len(set(destinations)):
            raise ValueError("batch destinations must be unique")
        return self
