from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from raster_upscale.jobs.schema import fingerprint_sha256
from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent, UpscaleRecipe

MIN_AUDITION_ROI_EDGE = 32
MAX_AUDITION_ROI_EDGE = 1_024
MIN_AUDITION_CONTEXT_PIXELS = 16
MAX_AUDITION_CONTEXT_PIXELS = 128
MAX_AUDITION_SOURCE_EDGE = 100_000


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PixelRect(StrictModel):
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height


class AuditionCandidate(StrictModel):
    candidate_id: str = Field(pattern=r"^candidate-[1-4]$")
    label: str = Field(min_length=1, max_length=40)
    model_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")
    seed: int | None = 42
    recipe_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    treatment_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @field_validator("label")
    @classmethod
    def require_trimmed_label(cls, value: str) -> str:
        if value != value.strip():
            raise ValueError("audition candidate label must be trimmed")
        return value


class AuditionRuntimeIdentity(StrictModel):
    runtime_id: str = Field(min_length=1, max_length=120)
    provider: str = Field(min_length=1, max_length=80)
    device: str = Field(min_length=1, max_length=80)
    dtype: str = Field(min_length=1, max_length=40)
    fingerprint_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class AuditionExecutionCandidate(StrictModel):
    candidate_id: str = Field(pattern=r"^candidate-[1-4]$")
    label: str = Field(min_length=1, max_length=40)
    model_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")
    intent: UpscaleIntent
    domain: RecipeDomain
    device: str = Field(min_length=1, max_length=80)
    dtype: str = Field(min_length=1, max_length=40)
    seed: int | None = 42
    parameters: dict[str, Any] = Field(default_factory=dict)
    model_path: Path | None = None

    @field_validator("label")
    @classmethod
    def require_trimmed_execution_label(cls, value: str) -> str:
        if value != value.strip():
            raise ValueError("audition execution label must be trimmed")
        return value


class AuditionRoiPlan(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["audition-roi-plan"] = "audition-roi-plan"
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_width: int = Field(gt=0, le=MAX_AUDITION_SOURCE_EDGE)
    source_height: int = Field(gt=0, le=MAX_AUDITION_SOURCE_EDGE)
    scale: Literal[2, 4]
    roi: PixelRect
    context_pixels: int = Field(
        ge=MIN_AUDITION_CONTEXT_PIXELS,
        le=MAX_AUDITION_CONTEXT_PIXELS,
    )
    crop: PixelRect
    output_roi: PixelRect
    candidates: list[AuditionCandidate] = Field(min_length=2, max_length=4)
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def validate_geometry_and_identity(self) -> AuditionRoiPlan:
        if not (
            MIN_AUDITION_ROI_EDGE <= self.roi.width <= MAX_AUDITION_ROI_EDGE
            and MIN_AUDITION_ROI_EDGE <= self.roi.height <= MAX_AUDITION_ROI_EDGE
        ):
            raise ValueError(
                "audition ROI edges must be between "
                f"{MIN_AUDITION_ROI_EDGE} and {MAX_AUDITION_ROI_EDGE} source pixels"
            )
        for name, rectangle in (("ROI", self.roi), ("context crop", self.crop)):
            if rectangle.right > self.source_width or rectangle.bottom > self.source_height:
                raise ValueError(f"audition {name} exceeds the oriented source bounds")
        if not (
            self.crop.x <= self.roi.x
            and self.crop.y <= self.roi.y
            and self.crop.right >= self.roi.right
            and self.crop.bottom >= self.roi.bottom
        ):
            raise ValueError("audition context crop must contain the ROI")
        expected_output = PixelRect(
            x=(self.roi.x - self.crop.x) * self.scale,
            y=(self.roi.y - self.crop.y) * self.scale,
            width=self.roi.width * self.scale,
            height=self.roi.height * self.scale,
        )
        if self.output_roi != expected_output:
            raise ValueError("audition output ROI does not map exactly to the source ROI")
        ids = [candidate.candidate_id for candidate in self.candidates]
        identities = [candidate.treatment_sha256 for candidate in self.candidates]
        if len(ids) != len(set(ids)):
            raise ValueError("audition candidate identifiers must be unique")
        if len(identities) != len(set(identities)):
            raise ValueError("audition candidates must resolve to distinct pixel treatments")
        expected_hash = fingerprint_sha256(self.model_dump(mode="json", exclude={"plan_sha256"}))
        if self.plan_sha256 != expected_hash:
            raise ValueError("audition plan SHA-256 does not match its canonical material")
        return self


class AuditionCropArtifact(StrictModel):
    path: str = Field(min_length=1)
    source_roi_path: str = Field(min_length=1)
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    crop_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_roi_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    has_alpha: bool
    icc_profile_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    orientation_applied: bool
    metadata_policy: Literal["icc-only-exif-stripped"] = "icc-only-exif-stripped"


class AuditionCandidateResult(StrictModel):
    candidate_id: str = Field(pattern=r"^candidate-[1-4]$")
    label: str = Field(min_length=1, max_length=40)
    model_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")
    recipe_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    treatment_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: Literal["succeeded", "failed"]
    cache_hit: bool = False
    cache_key: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    output_path: str | None = None
    output_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    output_width: int | None = Field(default=None, gt=0)
    output_height: int | None = Field(default=None, gt=0)
    run_directory: str | None = None
    runtime: AuditionRuntimeIdentity | None = None
    reproducibility_status: Literal["qualified", "unqualified"] | None = None
    duration_ms: int = Field(ge=0)
    error: str | None = Field(default=None, max_length=2_048)

    @model_validator(mode="after")
    def validate_outcome(self) -> AuditionCandidateResult:
        output_fields = (
            self.cache_key,
            self.output_path,
            self.output_sha256,
            self.output_width,
            self.output_height,
            self.run_directory,
            self.runtime,
            self.reproducibility_status,
        )
        if self.status == "succeeded":
            if any(value is None for value in output_fields) or self.error is not None:
                raise ValueError("successful audition candidate requires a complete output")
        elif any(value is not None for value in output_fields) or self.error is None:
            raise ValueError("failed audition candidate may contain only its bounded error")
        return self


class AuditionResult(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["audition-roi-result"] = "audition-roi-result"
    audition_id: str = Field(pattern=r"^audition-[0-9a-f]{16}$")
    audition_directory: str = Field(min_length=1)
    status: Literal["succeeded", "partial", "failed"]
    plan: AuditionRoiPlan
    crop: AuditionCropArtifact
    crop_cache_hit: bool = False
    candidates: list[AuditionCandidateResult] = Field(min_length=2, max_length=4)
    duration_ms: int = Field(ge=0)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_status(self) -> AuditionResult:
        if [item.candidate_id for item in self.candidates] != [
            item.candidate_id for item in self.plan.candidates
        ]:
            raise ValueError("audition result candidate order differs from the plan")
        succeeded = sum(item.status == "succeeded" for item in self.candidates)
        expected = (
            "succeeded"
            if succeeded == len(self.candidates)
            else "partial"
            if succeeded
            else "failed"
        )
        if self.status != expected:
            raise ValueError("audition result status contradicts its candidate outcomes")
        return self


def build_audition_roi_plan(
    *,
    source_sha256: str,
    source_width: int,
    source_height: int,
    scale: Literal[2, 4],
    roi: PixelRect,
    candidates: Sequence[AuditionCandidate],
    context_pixels: int | None = None,
) -> AuditionRoiPlan:
    context = context_pixels
    if context is None:
        context = min(
            MAX_AUDITION_CONTEXT_PIXELS,
            max(
                MIN_AUDITION_CONTEXT_PIXELS,
                (max(roi.width, roi.height) + 7) // 8,
            ),
        )
    crop_x = max(0, roi.x - context)
    crop_y = max(0, roi.y - context)
    crop_right = min(source_width, roi.right + context)
    crop_bottom = min(source_height, roi.bottom + context)
    crop = PixelRect(
        x=crop_x,
        y=crop_y,
        width=crop_right - crop_x,
        height=crop_bottom - crop_y,
    )
    output_roi = PixelRect(
        x=(roi.x - crop.x) * scale,
        y=(roi.y - crop.y) * scale,
        width=roi.width * scale,
        height=roi.height * scale,
    )
    material = {
        "schema_version": 1,
        "document_type": "audition-roi-plan",
        "source_sha256": source_sha256,
        "source_width": source_width,
        "source_height": source_height,
        "scale": scale,
        "roi": roi.model_dump(mode="json"),
        "context_pixels": context,
        "crop": crop.model_dump(mode="json"),
        "output_roi": output_roi.model_dump(mode="json"),
        "candidates": [candidate.model_dump(mode="json") for candidate in candidates],
    }
    return AuditionRoiPlan(
        source_sha256=source_sha256,
        source_width=source_width,
        source_height=source_height,
        scale=scale,
        roi=roi,
        context_pixels=context,
        crop=crop,
        output_roi=output_roi,
        candidates=list(candidates),
        plan_sha256=fingerprint_sha256(material),
    )


def audition_treatment_sha256(recipe: UpscaleRecipe, *, seed: int | None = 42) -> str:
    """Hash only recipe fields that can change computed pixels."""
    material = {
        "protocol": "audition-pixel-treatment-v1",
        "model_id": recipe.model_id,
        "seed": seed,
        "parameters": recipe.parameters,
        "passes": [
            {
                "operation": item.operation,
                "model_id": item.model_id,
                "parameters": item.parameters,
            }
            for item in recipe.passes
        ],
    }
    return fingerprint_sha256(material)


def audition_candidate_from_recipe(
    *,
    candidate_id: str,
    label: str,
    recipe: UpscaleRecipe,
    seed: int | None = 42,
) -> AuditionCandidate:
    return AuditionCandidate(
        candidate_id=candidate_id,
        label=label,
        model_id=recipe.model_id,
        seed=seed,
        recipe_sha256=recipe.recipe_hash,
        treatment_sha256=audition_treatment_sha256(recipe, seed=seed),
    )


def audition_cache_key(
    plan: AuditionRoiPlan,
    candidate_id: str,
    runtime: AuditionRuntimeIdentity,
) -> str:
    candidate = next(
        (value for value in plan.candidates if value.candidate_id == candidate_id),
        None,
    )
    if candidate is None:
        raise ValueError(f"unknown audition candidate: {candidate_id}")
    material = {
        "protocol": "audition-output-cache-v1",
        "source_sha256": plan.source_sha256,
        "source_width": plan.source_width,
        "source_height": plan.source_height,
        "scale": plan.scale,
        "roi": plan.roi.model_dump(mode="json"),
        "crop": plan.crop.model_dump(mode="json"),
        "output_roi": plan.output_roi.model_dump(mode="json"),
        "candidate": {
            "model_id": candidate.model_id,
            "recipe_sha256": candidate.recipe_sha256,
            "treatment_sha256": candidate.treatment_sha256,
        },
        "runtime": runtime.model_dump(mode="json"),
    }
    return fingerprint_sha256(material)
