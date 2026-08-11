"""Application services shared by the CLI and future desktop controller."""

from raster_upscale.services.diagnostics import DoctorReport, inspect_environment
from raster_upscale.services.models import ModelAssetService, ModelCatalogService

__all__ = [
    "DoctorReport",
    "ModelAssetService",
    "ModelCatalogService",
    "inspect_environment",
]
