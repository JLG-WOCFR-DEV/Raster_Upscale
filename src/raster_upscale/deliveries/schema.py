from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from raster_upscale.batch.delivery import resolve_delivery_spec
from raster_upscale.batch.geometry import (
    BatchGeometryRequest,
    GeometryMode,
    ResolvedBatchGeometry,
    resolve_batch_geometry,
)
from raster_upscale.batch.naming import portable_name_key, validate_name_template
from raster_upscale.batch.schema import DeliveryArtifact, DeliveryFormat, DeliverySpec
from raster_upscale.image.native import MAX_NATIVE_PIXELS

MAX_DELIVERY_TARGETS = 8
MAX_DELIVERY_PIXELS = 100_000_000
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
TargetId = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")]
LocalPath = Annotated[str, Field(min_length=1, max_length=4096)]
DeliveryWarning = Literal["larger-than-master", "aspect-ratio-changed"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class DeliveryTarget(StrictModel):
    id: TargetId
    format: DeliveryFormat
    geometry: BatchGeometryRequest = Field(
        default_factory=lambda: BatchGeometryRequest(mode=GeometryMode.RESTORE_1X)
    )
    name_template: str = Field(default="{name}-{width}x{height}", min_length=1, max_length=200)
    quality: int | None = Field(default=None, ge=1, le=100, strict=True)
    bit_depth: Literal[8, 16] = 8

    @field_validator("name_template")
    @classmethod
    def validate_template(cls, value: str) -> str:
        return validate_name_template(value)

    @model_validator(mode="after")
    def lossless_when_sixteen_bit(self) -> DeliveryTarget:
        if self.bit_depth == 16 and self.format not in {
            DeliveryFormat.PNG,
            DeliveryFormat.TIFF,
        }:
            raise ValueError("16-bit deliveries admit PNG and TIFF only")
        return self


class DeliverySetRequest(StrictModel):
    schema_version: Literal[1, 2] = 1
    document_type: Literal["delivery-set-request"] = "delivery-set-request"
    source_run: LocalPath
    output_directory: LocalPath
    conflict_policy: Literal["fail", "rename"] = "rename"
    targets: list[DeliveryTarget] = Field(min_length=1, max_length=MAX_DELIVERY_TARGETS)

    @model_validator(mode="after")
    def unique_targets(self) -> DeliverySetRequest:
        identities = [portable_name_key(target.id) for target in self.targets]
        if len(identities) != len(set(identities)):
            raise ValueError("delivery target ids must be distinct")
        native16 = any(target.bit_depth == 16 for target in self.targets)
        if native16 and self.schema_version != 2:
            raise ValueError("16-bit deliveries require delivery-set-request schema_version 2")
        return self


class MasterIdentity(StrictModel):
    run_path: LocalPath
    run_sha256: Digest
    run_id: str = Field(min_length=1, max_length=160)
    path: LocalPath
    sha256: Digest
    source_name: str = Field(min_length=1, max_length=255)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    mode: Literal["L", "LA", "RGB", "RGBA"]
    bit_depth: Literal[8, 16] = 8
    has_alpha: bool
    icc_profile_sha256: Digest | None = None
    bytes: int = Field(gt=0)

    @model_validator(mode="after")
    def verify_pixels(self) -> MasterIdentity:
        if self.has_alpha != (self.mode in {"LA", "RGBA"}):
            raise ValueError("master alpha differs from its mode")
        pixel_limit = MAX_NATIVE_PIXELS if self.bit_depth == 16 else MAX_DELIVERY_PIXELS
        if self.width * self.height > pixel_limit:
            raise ValueError(
                "native16 master exceeds 16,777,216 pixels"
                if self.bit_depth == 16
                else "master exceeds the current 100 MP local delivery budget"
            )
        return self


class PlannedDelivery(StrictModel):
    id: TargetId
    destination: LocalPath
    geometry: ResolvedBatchGeometry
    delivery_spec: DeliverySpec
    transform: Literal["unchanged-pixels", "lanczos-resample"]
    warnings: list[DeliveryWarning] = Field(default_factory=list)


class DeliveryIntent(StrictModel):
    request: DeliverySetRequest
    master: MasterIdentity
    targets: list[PlannedDelivery] = Field(min_length=1, max_length=MAX_DELIVERY_TARGETS)
    pixel_memory_floor_bytes: int = Field(gt=0)
    disk_floor_bytes: int = Field(gt=0)
    inference: Literal["none"] = "none"
    resampler: Literal[
        "pillow-lanczos-no-reducing-gap-v1",
        "native16-planar-lanczos-v1",
    ] = "pillow-lanczos-no-reducing-gap-v1"
    pillow_version: str = Field(min_length=1, max_length=80)


def intent_hash(intent: DeliveryIntent) -> str:
    payload = json.dumps(
        intent.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def master_transformation(intent: DeliveryIntent, target: PlannedDelivery) -> dict[str, Any]:
    return {
        "operation": target.transform,
        "parameters": {
            "master_sha256": intent.master.sha256,
            "source_width": intent.master.width,
            "source_height": intent.master.height,
            "target_width": target.geometry.target_width,
            "target_height": target.geometry.target_height,
            "resampler": intent.resampler if target.transform == "lanczos-resample" else None,
        },
    }


class DeliveryPlan(StrictModel):
    schema_version: Literal[1, 2] = 1
    document_type: Literal["delivery-set-plan"] = "delivery-set-plan"
    plan_hash: Digest
    intent: DeliveryIntent

    @model_validator(mode="after")
    def verify_hash(self) -> DeliveryPlan:
        if self.plan_hash != intent_hash(self.intent):
            raise ValueError("delivery plan hash differs from its intent")
        if [item.id for item in self.intent.targets] != [
            item.id for item in self.intent.request.targets
        ]:
            raise ValueError("delivery plan targets differ from its request")
        master = self.intent.master
        request = self.intent.request
        if self.schema_version != request.schema_version:
            raise ValueError("delivery plan schema_version differs from its request")
        expected_resampler = (
            "native16-planar-lanczos-v1"
            if master.bit_depth == 16
            else "pillow-lanczos-no-reducing-gap-v1"
        )
        if self.intent.resampler != expected_resampler:
            raise ValueError("delivery resampler does not match the master bit depth")
        root = Path(request.output_directory)
        if not root.is_absolute() or request.source_run != master.run_path:
            raise ValueError("delivery plan requires canonical local paths")
        if root.is_relative_to(Path(master.run_path).parent):
            raise ValueError("delivery destination must be outside the canonical run directory")
        names: set[str] = set()
        for target, asked in zip(self.intent.targets, request.targets, strict=True):
            geometry = resolve_batch_geometry(
                asked.geometry, source_width=master.width, source_height=master.height
            )
            spec = resolve_delivery_spec(
                output_format=asked.format, quality=asked.quality, bit_depth=asked.bit_depth
            )
            if target.geometry != geometry or target.delivery_spec != spec:
                raise ValueError("delivery plan geometry/encoding differs from its request")
            if spec.bit_depth != master.bit_depth:
                raise ValueError(
                    "delivery bit depth must match the verified master; silent conversion is refused"
                )
            pixel_limit = MAX_NATIVE_PIXELS if master.bit_depth == 16 else MAX_DELIVERY_PIXELS
            if geometry.target_width * geometry.target_height > pixel_limit:
                raise ValueError(
                    "native16 target exceeds 16,777,216 pixels"
                    if master.bit_depth == 16
                    else "target exceeds the current 100 MP local delivery budget"
                )
            if (master.has_alpha and spec.alpha_policy == "reject") or (
                geometry.physical_output and spec.format is DeliveryFormat.WEBP
            ):
                raise ValueError("delivery plan requests incompatible alpha or PPI metadata")
            path = Path(target.destination)
            name = portable_name_key(path.name)
            if path.parent != root or path.suffix != spec.extension or name in names:
                raise ValueError(
                    "delivery destination must be a distinct direct child of the approved folder"
                )
            names.add(name)
            resized = (geometry.target_width, geometry.target_height) != (
                master.width,
                master.height,
            )
            expected_transform = "lanczos-resample" if resized else "unchanged-pixels"
            warnings: list[DeliveryWarning] = []
            if geometry.target_width > master.width or geometry.target_height > master.height:
                warnings.append("larger-than-master")
            if geometry.aspect_ratio_changed:
                warnings.append("aspect-ratio-changed")
            if target.transform != expected_transform or target.warnings != warnings:
                raise ValueError("delivery transform/warnings differ from the approved geometry")
        return self


class DeliveryItem(StrictModel):
    id: TargetId
    status: Literal["pending", "succeeded", "failed", "cancelled"] = "pending"
    delivery: DeliveryArtifact | None = None
    error: str | None = Field(default=None, max_length=2048)

    @model_validator(mode="after")
    def verify_outcome(self) -> DeliveryItem:
        if (self.status == "succeeded") != (self.delivery is not None):
            raise ValueError("only successful delivery items have an artifact")
        if self.status in {"failed", "cancelled"} and not self.error:
            raise ValueError("unsuccessful delivery items require an explanation")
        if self.status in {"pending", "succeeded"} and self.error:
            raise ValueError("pending/successful delivery items cannot have an error")
        return self


class DeliverySetRecord(StrictModel):
    schema_version: Literal[1, 2] = 1
    document_type: Literal["delivery-set"] = "delivery-set"
    set_id: str = Field(pattern=r"^delivery-[0-9a-f]{32}$")
    created_at: AwareDatetime
    completed_at: AwareDatetime | None = None
    status: Literal["running", "succeeded", "partial", "failed", "cancelled"] = "running"
    plan: DeliveryPlan
    items: list[DeliveryItem] = Field(min_length=1, max_length=MAX_DELIVERY_TARGETS)
    master_snapshot: Literal["artifacts/master.png"] = "artifacts/master.png"
    run_snapshot: Literal["artifacts/source-run.json"] = "artifacts/source-run.json"
    snapshot_status: Literal["pending", "verified", "failed"] = "pending"
    error: str | None = Field(default=None, max_length=2048)

    @model_validator(mode="after")
    def verify_outcomes(self) -> DeliverySetRecord:
        targets = self.plan.intent.targets
        if [item.id for item in self.items] != [item.id for item in targets]:
            raise ValueError("delivery record targets differ from the approved plan")
        for item, target in zip(self.items, targets, strict=True):
            if item.delivery and (
                item.delivery.path != target.destination
                or item.delivery.width != target.geometry.target_width
                or item.delivery.height != target.geometry.target_height
                or item.delivery.format != target.delivery_spec.format
                or item.delivery.encoding_parameters != target.delivery_spec.encoding_parameters
                or item.delivery.verification_status != "verified"
                or item.delivery.bit_depth != target.delivery_spec.bit_depth
                or item.delivery.quality != target.delivery_spec.quality
                or item.delivery.has_alpha != self.plan.intent.master.has_alpha
                or item.delivery.transformations[:1]
                != [master_transformation(self.plan.intent, target)]
                or item.delivery.source_icc_profile_sha256
                != self.plan.intent.master.icc_profile_sha256
                or item.delivery.output_icc_profile_sha256
                != self.plan.intent.master.icc_profile_sha256
                or item.delivery.requested_resolution_ppi
                != (
                    target.geometry.physical_output.get("ppi")
                    if target.geometry.physical_output
                    else None
                )
            ):
                raise ValueError("delivery artifact differs from the approved target")
        successes = sum(item.status == "succeeded" for item in self.items)
        if successes and self.snapshot_status != "verified":
            raise ValueError("delivery outputs require verified source snapshots")
        if self.snapshot_status == "failed" and not self.error:
            raise ValueError("failed snapshots require an explanation")
        if self.status != "running" and (
            any(item.status == "pending" for item in self.items)
            or self.snapshot_status == "pending"
        ):
            raise ValueError("terminal delivery sets cannot contain pending work")
        if self.status == "succeeded" and successes != len(self.items):
            raise ValueError("successful delivery sets require every output")
        if self.status == "partial" and not 0 < successes < len(self.items):
            raise ValueError("partial delivery sets require some but not all outputs")
        if self.status in {"failed", "cancelled"} and successes:
            raise ValueError("sets containing outputs must report a partial result")
        if (self.status == "running") != (self.completed_at is None):
            raise ValueError("delivery completion timestamp differs from its status")
        if self.completed_at and self.completed_at < self.created_at:
            raise ValueError("delivery completion precedes its creation")
        return self
