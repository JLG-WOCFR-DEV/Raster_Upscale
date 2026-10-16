"""Bounded local ROI audition contracts and crop preparation."""

from importlib import import_module
from typing import TYPE_CHECKING, Any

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

if TYPE_CHECKING:
    from raster_upscale.audition.crop import extract_audition_output, prepare_audition_crop
    from raster_upscale.audition.runner import AuditionRunner


def __getattr__(name: str) -> Any:
    modules = {
        "AuditionRunner": "raster_upscale.audition.runner",
        "extract_audition_output": "raster_upscale.audition.crop",
        "prepare_audition_crop": "raster_upscale.audition.crop",
    }
    if name not in modules:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(modules[name]), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))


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
