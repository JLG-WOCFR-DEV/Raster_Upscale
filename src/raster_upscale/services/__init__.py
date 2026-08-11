"""Application services shared by the CLI and future desktop controller."""

from raster_upscale.services.backends import BackendCatalogService, BackendInventory
from raster_upscale.services.diagnostics import DoctorReport, inspect_environment
from raster_upscale.services.evaluators import EvaluatorCatalogService, EvaluatorInventory
from raster_upscale.services.models import ModelAssetService, ModelCatalogService
from raster_upscale.services.recipes import RecipeService

__all__ = [
    "BackendCatalogService",
    "BackendInventory",
    "DoctorReport",
    "EvaluatorCatalogService",
    "EvaluatorInventory",
    "ModelAssetService",
    "ModelCatalogService",
    "RecipeService",
    "inspect_environment",
]
