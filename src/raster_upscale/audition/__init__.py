"""Bounded local ROI audition contracts and crop preparation."""

from raster_upscale.audition.crop import prepare_audition_crop
from raster_upscale.audition.schema import (
    AuditionCandidate,
    AuditionCropArtifact,
    AuditionRoiPlan,
    AuditionRuntimeIdentity,
    PixelRect,
    audition_cache_key,
    build_audition_roi_plan,
)

__all__ = [
    "AuditionCandidate",
    "AuditionCropArtifact",
    "AuditionRoiPlan",
    "AuditionRuntimeIdentity",
    "PixelRect",
    "audition_cache_key",
    "build_audition_roi_plan",
    "prepare_audition_crop",
]
