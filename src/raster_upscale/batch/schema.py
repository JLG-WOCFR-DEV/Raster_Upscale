from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from raster_upscale.batch.geometry import (
    BatchGeometryRequest,
    GeometryMode,
    ResolvedBatchGeometry,
    resolve_batch_geometry,
)
from raster_upscale.batch.naming import validate_name_template
from raster_upscale.image.gainmap import GainMapObservation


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
    bit_depth: Literal[8, 16] = 8
    quality: int | None = Field(default=None, ge=1, le=100)
    color_transform: Literal["none"] = "none"
    icc_profile_policy: Literal["preserve"] = "preserve"
    metadata_policy: Literal["safe", "copy-legacy"] = "safe"
    orientation_policy: Literal[
        "require-normalized-strip-tag", "legacy-unverified"
    ] = "require-normalized-strip-tag"
    exif_policy: Literal["strip", "legacy-unverified"] = "strip"
    gps_policy: Literal["strip", "legacy-unverified"] = "strip"
    thumbnail_policy: Literal["strip", "legacy-unverified"] = "strip"
    resolution_policy: Literal[
        "set-requested-only", "legacy-unverified"
    ] = "set-requested-only"
    gain_map_policy: Literal["strip", "legacy-unverified"] = "strip"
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
        if self.bit_depth == 16 and self.format not in {
            DeliveryFormat.PNG,
            DeliveryFormat.TIFF,
        }:
            raise ValueError("16-bit delivery admits PNG and TIFF only")
            raise ValueError("legacy copied delivery can only describe PNG")
        if self.metadata_policy == "safe":
            if (
                self.orientation_policy != "require-normalized-strip-tag"
                or self.exif_policy != "strip"
                or self.gps_policy != "strip"
                or self.thumbnail_policy != "strip"
                or self.resolution_policy != "set-requested-only"
                or self.gain_map_policy != "strip"
            ):
                raise ValueError("safe delivery metadata policies must use the verified contract")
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
                raise ValueError("delivery encoding parameters do not match the delivery contract")
        elif any(
            policy != "legacy-unverified"
            for policy in (
                self.orientation_policy,
                self.exif_policy,
                self.gps_policy,
                self.thumbnail_policy,
                self.resolution_policy,
                self.gain_map_policy,
            )
        ):
            raise ValueError("legacy delivery metadata policies must remain unverified")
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
    bit_depth: Literal[8, 16] | None = None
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
    requested_resolution_ppi: float | None = Field(default=None, gt=0)
    output_resolution_ppi: float | None = Field(default=None, gt=0)
    metadata_policy: Literal["safe", "copy-legacy"]
    exif_present: bool | None
    orientation_policy: Literal[
        "require-normalized-strip-tag", "legacy-unverified"
    ]
    exif_policy: Literal["strip", "legacy-unverified"]
    gps_policy: Literal["strip", "legacy-unverified"]
    thumbnail_policy: Literal["strip", "legacy-unverified"]
    resolution_policy: Literal["set-requested-only", "legacy-unverified"]
    source_bit_depth: int | None = Field(default=None, ge=1)
    source_exif_present: bool | None = None
    source_orientation: int | None = Field(default=None, ge=1, le=8)
    source_gps_present: bool | None = None
    source_thumbnail_present: bool | None = None
    output_orientation: int | None = Field(default=None, ge=1, le=8)
    output_gps_present: bool | None = None
    output_thumbnail_present: bool | None = None
    source_gain_map: GainMapObservation | None = None
    output_gain_map: GainMapObservation | None = None
    metadata_detail_status: Literal["complete", "legacy-unverified"]
    alpha_policy: Literal["preserve", "reject"]
    transformations: list[dict[str, Any]] = Field(default_factory=list)
    encoding_parameters: dict[str, Any] = Field(default_factory=dict)
    verification_status: Literal[
        "verified", "legacy-partial", "legacy-unverified"
    ] = "verified"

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
            if self.mode is None or self.has_alpha is None or self.bit_depth not in {8, 16}:
                raise ValueError("verified delivery requires mode, alpha, and bit depth")
            if self.exif_present is None or self.metadata_policy != "safe":
                raise ValueError("verified delivery requires a checked safe metadata policy")
            if self.metadata_detail_status != "complete":
                raise ValueError("verified delivery requires complete metadata evidence")
            if (
                self.source_bit_depth is None
                or self.source_exif_present is None
                or self.source_gps_present is None
                or self.source_thumbnail_present is None
                or self.output_gps_present is None
                or self.output_thumbnail_present is None
                or self.source_gain_map is None
                or self.output_gain_map is None
            ):
                raise ValueError("verified delivery metadata evidence cannot be unknown")
            if (
                self.exif_present
                or self.output_orientation is not None
                or self.output_gps_present
                or self.output_thumbnail_present
            ):
                raise ValueError("verified safe delivery must strip application EXIF metadata")
            if self.output_gain_map.present or self.output_gain_map.policy != "strip":
                raise ValueError("verified safe delivery must strip gain maps")
            if self.source_icc_profile_sha256 != self.output_icc_profile_sha256:
                raise ValueError("verified delivery must preserve the canonical ICC identity")
            if (self.requested_resolution_ppi is None) != (
                self.output_resolution_ppi is None
            ):
                raise ValueError("verified delivery resolution metadata is incomplete")
        return self


class BatchInputRecord(StrictModel):
    item_id: str = Field(pattern=r"^item-[0-9]{6}$")
    source_path: str
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_width: int = Field(ge=1)
    source_height: int = Field(ge=1)
    source_encoded_width: int | None = Field(default=None, ge=1)
    source_encoded_height: int | None = Field(default=None, ge=1)
    source_has_alpha: bool | None = None
    source_bit_depth: int | None = Field(default=None, ge=1)
    source_exif_present: bool | None = None
    source_orientation: int | None = Field(default=None, ge=1, le=8)
    source_gps_present: bool | None = None
    source_thumbnail_present: bool | None = None
    source_icc_profile_sha256: str | None = Field(
        default=None,
        pattern=r"^[0-9a-f]{64}$",
    )
    source_gain_map: GainMapObservation | None = None
    target_width: int = Field(ge=1)
    target_height: int = Field(ge=1)
    geometry: ResolvedBatchGeometry
    relative_output: str
    destination: str
    conflict_action: Literal["use", "skip", "rename", "overwrite"]

    @field_validator("relative_output", mode="before")
    @classmethod
    def normalize_legacy_relative_output(cls, value: Any) -> Any:
        return value.replace("\\", "/") if isinstance(value, str) else value


class BatchItemAttempt(StrictModel):
    number: int = Field(ge=1)
    status: Literal["succeeded", "failed", "skipped", "interrupted", "invalidated"]
    run_id: str | None = None
    run_directory: str | None = None
    output_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    error: str | None = None

    @field_validator("run_directory", mode="before")
    @classmethod
    def normalize_legacy_run_directory(cls, value: Any) -> Any:
        return value.replace("\\", "/") if isinstance(value, str) else value


class BatchItemExecutionSource(StrEnum):
    INHERIT = "inherit"
    OVERRIDE = "override"


def item_execution_material(
    *,
    model_id: str,
    parameters: dict[str, Any],
    geometry_request: BatchGeometryRequest | dict[str, Any],
    delivery_spec: DeliverySpec | dict[str, Any],
) -> dict[str, Any]:
    geometry = (
        geometry_request.model_dump(mode="json")
        if isinstance(geometry_request, BatchGeometryRequest)
        else geometry_request
    )
    delivery = (
        delivery_spec.model_dump(mode="json")
        if isinstance(delivery_spec, DeliverySpec)
        else delivery_spec
    )
    return {
        "model_id": model_id,
        "parameters": parameters,
        "geometry_request": geometry,
        "delivery_spec": delivery,
    }


def item_execution_sha256(material: dict[str, Any]) -> str:
    encoded = json.dumps(
        material,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class BatchItemExecution(StrictModel):
    source: BatchItemExecutionSource
    model_id: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    geometry_request: BatchGeometryRequest
    delivery_spec: DeliverySpec
    identity_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def validate_identity_hash(self) -> BatchItemExecution:
        expected = item_execution_sha256(
            item_execution_material(
                model_id=self.model_id,
                parameters=self.parameters,
                geometry_request=self.geometry_request,
                delivery_spec=self.delivery_spec,
            )
        )
        if self.identity_sha256 != expected:
            raise ValueError(
                "item execution identity_sha256 does not match its canonical material"
            )
        return self


def build_item_execution(
    *,
    source: BatchItemExecutionSource,
    model_id: str,
    parameters: dict[str, Any],
    geometry_request: BatchGeometryRequest,
    delivery_spec: DeliverySpec,
) -> BatchItemExecution:
    material = item_execution_material(
        model_id=model_id,
        parameters=parameters,
        geometry_request=geometry_request,
        delivery_spec=delivery_spec,
    )
    return BatchItemExecution(
        source=source,
        model_id=model_id,
        parameters=dict(parameters),
        geometry_request=geometry_request.model_copy(deep=True),
        delivery_spec=delivery_spec.model_copy(deep=True),
        identity_sha256=item_execution_sha256(material),
    )


def inherited_execution_payload(batch: dict[str, Any]) -> dict[str, Any]:
    material = item_execution_material(
        model_id=str(batch["model_id"]),
        parameters=dict(batch.get("parameters") or {}),
        geometry_request=batch["geometry_request"],
        delivery_spec=batch["delivery_spec"],
    )
    return {
        "source": BatchItemExecutionSource.INHERIT.value,
        **material,
        "identity_sha256": item_execution_sha256(material),
    }


def _attach_inherited_executions(payload: dict[str, Any]) -> None:
    inherited = inherited_execution_payload(payload)
    for item in payload.get("items", []):
        if not isinstance(item, dict):
            continue
        existing = item.get("execution")
        keep_override = (
            isinstance(existing, dict)
            and existing.get("source") == BatchItemExecutionSource.OVERRIDE.value
        )
        if not keep_override:
            item["execution"] = deepcopy(inherited)
        execution = item["execution"]
        if (
            item.get("status") == "succeeded"
            and item.get("executed_identity_sha256") is None
            and isinstance(execution, dict)
            and isinstance(execution.get("identity_sha256"), str)
        ):
            item["executed_identity_sha256"] = execution["identity_sha256"]


class BatchItemRecord(StrictModel):
    input: BatchInputRecord
    execution: BatchItemExecution
    status: BatchItemStatus = BatchItemStatus.PENDING
    executed_identity_sha256: str | None = Field(
        default=None,
        pattern=r"^[0-9a-f]{64}$",
    )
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

    @field_validator("run_directory", "canonical_output", mode="before")
    @classmethod
    def normalize_legacy_relative_paths(cls, value: Any) -> Any:
        return value.replace("\\", "/") if isinstance(value, str) else value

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
            if self.executed_identity_sha256 is None:
                raise ValueError("a succeeded batch item requires executed_identity_sha256")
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
    schema_version: Literal[7] = 7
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
    scale: float | None = Field(default=None, gt=0)
    geometry_request: BatchGeometryRequest
    parameters: dict[str, Any] = Field(default_factory=dict)
    output_root: str
    output_directory: str
    preserve_tree: bool = False
    name_suffix: str = "-upscaled"
    name_template: str | None = Field(default=None, min_length=1, max_length=200)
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
        version = value.get("schema_version", 6)
        if isinstance(version, bool) or not isinstance(version, int):
            raise ValueError("user-batch schema_version must be an integer")
        if version > 7:
            raise ValueError(f"user-batch schema version {version} is newer than supported 7")
        if version < 1:
            raise ValueError(f"unsupported user-batch schema_version {version}")
        if version == 7:
            return value
        migrated = deepcopy(value)
        if version == 5:
            if value.get("name_template") is not None:
                raise ValueError("filename templates require user-batch schema version 6")
            migrated["schema_version"] = 6
            migrated.setdefault("name_template", None)
            version = 6
        if version == 1:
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
                    "requested_resolution_ppi": None,
                    "output_resolution_ppi": None,
                    "metadata_policy": "copy-legacy",
                    "exif_present": None,
                    "alpha_policy": "preserve",
                    "transformations": [{"operation": "legacy-byte-identical-copy"}],
                    "encoding_parameters": {"legacy": "unverified"},
                    "verification_status": "legacy-unverified",
                }
            version = 2
        if version == 2:
            scale = migrated.get("scale")
            request = BatchGeometryRequest(mode=GeometryMode.SCALE, scale=scale)
            migrated["geometry_request"] = request.model_dump(mode="json")
            for item in migrated.get("items", []):
                source = item["input"]
                geometry = resolve_batch_geometry(
                    request,
                    source_width=source["source_width"],
                    source_height=source["source_height"],
                )
                if (
                    geometry.target_width != source["target_width"]
                    or geometry.target_height != source["target_height"]
                ):
                    raise ValueError("legacy batch geometry does not match its recorded scale")
                source["geometry"] = geometry.model_dump(mode="json")
            migrated["schema_version"] = 3
            version = 3
        if version == 3:
            delivery_spec = migrated.get("delivery_spec")
            metadata_policies = {
                "orientation_policy": "legacy-unverified",
                "exif_policy": "legacy-unverified",
                "gps_policy": "legacy-unverified",
                "thumbnail_policy": "legacy-unverified",
                "resolution_policy": "legacy-unverified",
            }
            if isinstance(delivery_spec, dict):
                policy = delivery_spec.get("metadata_policy")
                metadata_policies = (
                    {
                        "orientation_policy": "require-normalized-strip-tag",
                        "exif_policy": "strip",
                        "gps_policy": "strip",
                        "thumbnail_policy": "strip",
                        "resolution_policy": "set-requested-only",
                    }
                    if policy == "safe"
                    else metadata_policies
                )
                for key, policy_value in metadata_policies.items():
                    delivery_spec.setdefault(key, policy_value)
            for item in migrated.get("items", []):
                source = item.get("input")
                if isinstance(source, dict):
                    source.setdefault("source_bit_depth", None)
                    source.setdefault("source_encoded_width", None)
                    source.setdefault("source_encoded_height", None)
                    source.setdefault("source_exif_present", None)
                    source.setdefault("source_orientation", None)
                    source.setdefault("source_gps_present", None)
                    source.setdefault("source_thumbnail_present", None)
                    source.setdefault("source_icc_profile_sha256", None)
                artifact = item.get("delivery")
                if not isinstance(artifact, dict):
                    continue
                for key, policy_value in metadata_policies.items():
                    artifact.setdefault(key, policy_value)
                artifact.setdefault("source_bit_depth", None)
                artifact.setdefault("source_exif_present", None)
                artifact.setdefault("source_orientation", None)
                artifact.setdefault("source_gps_present", None)
                artifact.setdefault("source_thumbnail_present", None)
                artifact.setdefault("output_orientation", None)
                artifact.setdefault("output_gps_present", None)
                artifact.setdefault("output_thumbnail_present", None)
                artifact.setdefault("metadata_detail_status", "legacy-unverified")
                if artifact.get("verification_status") == "verified":
                    artifact["verification_status"] = "legacy-partial"
            migrated["schema_version"] = 4
            version = 4
        if version == 4:
            delivery_spec = migrated.get("delivery_spec")
            if isinstance(delivery_spec, dict):
                if delivery_spec.get("metadata_policy") == "safe":
                    delivery_spec.setdefault("gain_map_policy", "strip")
                else:
                    delivery_spec.setdefault("gain_map_policy", "legacy-unverified")
            for item in migrated.get("items", []):
                if not isinstance(item, dict):
                    continue
                source = item.get("input")
                if isinstance(source, dict):
                    source.setdefault("source_gain_map", None)
                artifact = item.get("delivery")
                if not isinstance(artifact, dict):
                    continue
                artifact.setdefault("source_gain_map", None)
                artifact.setdefault("output_gain_map", None)
                if artifact.get("verification_status") == "verified":
                    artifact["verification_status"] = "legacy-partial"
            migrated["schema_version"] = 6
            version = 6
        _attach_inherited_executions(migrated)
        migrated["schema_version"] = 7
        return migrated

    @model_validator(mode="after")
    def validate_items(self) -> BatchRecord:
        if self.delivery_spec.bit_depth == 16:
            source_depth = self.items[0].input.source_bit_depth if self.items else None
            if (
                self.model_id != "lanczos"
                or len(self.items) != 1
                or self.delivery_spec.format
                not in {DeliveryFormat.PNG, DeliveryFormat.TIFF}
                or source_depth != 16
                or self.items[0].execution.model_id != "lanczos"
                or self.items[0].execution.delivery_spec.bit_depth != 16
            ):
                raise ValueError(
                    "native16 user-batch admits one Lanczos PNG/TIFF item from a 16-bit source"
                )
        elif self.delivery_spec.bit_depth != 8:
            raise ValueError("user-batch deliveries remain 8-bit")
        if self.name_template is not None:
            validate_name_template(self.name_template)
        identifiers = [item.input.item_id for item in self.items]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("batch item ids must be unique")
        destinations = [item.input.destination for item in self.items]
        if len(destinations) != len(set(destinations)):
            raise ValueError("batch destinations must be unique")
        for item in self.items:
            geometry = item.input.geometry
            request = item.execution.geometry_request
            resolved = resolve_batch_geometry(
                request,
                source_width=item.input.source_width,
                source_height=item.input.source_height,
            )
            if (
                geometry.source_width != item.input.source_width
                or geometry.source_height != item.input.source_height
                or geometry.target_width != item.input.target_width
                or geometry.target_height != item.input.target_height
                or geometry.mode is not request.mode
                or resolved.target_width != item.input.target_width
                or resolved.target_height != item.input.target_height
            ):
                raise ValueError("batch item geometry disagrees with its input or request")
            matches_defaults = (
                item.execution.model_id == self.model_id
                and item.execution.parameters == self.parameters
                and item.execution.geometry_request == self.geometry_request
                and item.execution.delivery_spec == self.delivery_spec
            )
            if (
                item.execution.source is BatchItemExecutionSource.INHERIT
                and not matches_defaults
            ):
                raise ValueError("inherited item execution must match batch defaults")
            if (
                item.execution.source is BatchItemExecutionSource.OVERRIDE
                and matches_defaults
            ):
                raise ValueError("overridden item execution must differ from batch defaults")
            if item.execution.delivery_spec.bit_depth != self.delivery_spec.bit_depth:
                raise ValueError(
                    "item delivery bit depth cannot override the batch native16/8-bit contract"
                )
        if self.geometry_request.mode is GeometryMode.SCALE:
            if self.scale != self.geometry_request.scale:
                raise ValueError("legacy scale alias disagrees with geometry request")
        elif self.scale is not None:
            raise ValueError("non-scale geometry cannot populate the legacy scale alias")
        return self


def sync_inherited_executions(record: BatchRecord) -> None:
    inherited = build_item_execution(
        source=BatchItemExecutionSource.INHERIT,
        model_id=record.model_id,
        parameters=record.parameters,
        geometry_request=record.geometry_request,
        delivery_spec=record.delivery_spec,
    )
    for item in record.items:
        if item.execution.source is BatchItemExecutionSource.INHERIT:
            item.execution = inherited.model_copy(deep=True)
