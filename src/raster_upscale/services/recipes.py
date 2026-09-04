from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from raster_upscale.conflicts import ConflictPolicy, resolve_destination
from raster_upscale.recipes.repository import load_recipe, resolve_recipe, save_recipe
from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent, UpscaleRecipe


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RecipeExportResult(StrictModel):
    dry_run: bool
    skipped: bool
    path: Path
    recipe: UpscaleRecipe


class RecipeValidationResult(StrictModel):
    path: Path
    recipe_id: str
    recipe_hash: str
    intent: UpscaleIntent
    domain: RecipeDomain
    model_id: str
    parameters: dict[str, Any]
    qualification_status: str
    recommendation_status: str


class RecipeService:
    """Resolve and persist canonical recipes independently of presentation adapters."""

    def export(
        self,
        *,
        model_id: str,
        intent: UpscaleIntent,
        domain: RecipeDomain,
        parameters: dict[str, Any],
        output: Path,
        on_conflict: ConflictPolicy,
        dry_run: bool = False,
    ) -> RecipeExportResult:
        recipe = resolve_recipe(
            model_id=model_id,
            intent=intent,
            domain=domain,
            parameters=parameters,
        )
        resolution = resolve_destination(output, policy=on_conflict)
        destination = resolution.destination.expanduser().resolve()
        if not dry_run and not resolution.skipped:
            save_recipe(destination, recipe)
        return RecipeExportResult(
            dry_run=dry_run,
            skipped=resolution.skipped,
            path=destination,
            recipe=recipe,
        )

    def validate(self, recipe_path: Path) -> RecipeValidationResult:
        recipe = load_recipe(recipe_path)
        resolved = resolve_recipe(
            model_id=recipe.model_id,
            intent=recipe.intent,
            domain=recipe.domain,
            parameters=recipe.parameters,
        )
        if resolved != recipe:
            raise ValueError("recipe differs from the canonical local resolver")
        return RecipeValidationResult(
            path=recipe_path.expanduser().resolve(),
            recipe_id=recipe.recipe_id,
            recipe_hash=recipe.recipe_hash,
            intent=recipe.intent,
            domain=recipe.domain,
            model_id=recipe.model_id,
            parameters=recipe.parameters,
            qualification_status=recipe.qualification_status,
            recommendation_status=recipe.recommendation_status,
        )
