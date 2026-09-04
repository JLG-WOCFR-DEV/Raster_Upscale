"""Bounded local ROI audition contracts and crop preparation."""

from raster_upscale.audition.crop import extract_audition_output, prepare_audition_crop
from raster_upscale.audition.runner import AuditionRunner
from raster_upscale.audition.schema import (
    AuditionCandidate,
    AuditionCandidateResult,
    AuditionCropArtifact,
    AuditionExecutionCandidate,
    AuditionResult,
    AuditionRoiPlan,
    AuditionRuntimeIdentity,
    PixelRect,
    audition_cache_key,
    audition_candidate_from_recipe,
    audition_treatment_sha256,
    build_audition_roi_plan,
)

__all__ = [
    "AuditionCandidate",
    "AuditionCandidateResult",
    "AuditionCropArtifact",
    "AuditionExecutionCandidate",
    "AuditionResult",
    "AuditionRoiPlan",
    "AuditionRunner",
    "AuditionRuntimeIdentity",
    "PixelRect",
    "audition_cache_key",
    "audition_candidate_from_recipe",
    "audition_treatment_sha256",
    "build_audition_roi_plan",
    "extract_audition_output",
    "prepare_audition_crop",
]
