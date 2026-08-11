from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from raster_upscale.metrics.evaluators import (
    EvaluatorCatalog,
    EvaluatorSnapshot,
    default_evaluator_registry,
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EvaluatorInventory(StrictModel):
    catalog: EvaluatorCatalog
    snapshot: EvaluatorSnapshot


class EvaluatorCatalogService:
    def inspect(self) -> EvaluatorInventory:
        registry = default_evaluator_registry()
        return EvaluatorInventory(catalog=registry.catalog, snapshot=registry.snapshot())
