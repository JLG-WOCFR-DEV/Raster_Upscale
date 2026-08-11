from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from raster_upscale.manifests.parameters import resolve_parameters
from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.recipes.schema import (
    EngineBehavior,
    RecipeDomain,
    RecipePass,
    UpscaleIntent,
    UpscaleRecipe,
    recipe_sha256,
)
from raster_upscale.storage import write_json_atomic

_BEHAVIOR_BY_FAMILY = {
    "deterministic-resampler": EngineBehavior.DETERMINISTIC,
    "convolutional-super-resolution": EngineBehavior.RESTORATION,
    "diffusion-mlx": EngineBehavior.GENERATIVE,
    "diffusion-one-step": EngineBehavior.GENERATIVE,
    "diffusion-one-step-dual-lora": EngineBehavior.GENERATIVE,
}


def resolve_recipe(
    *,
    model_id: str,
    intent: UpscaleIntent,
    domain: RecipeDomain,
    parameters: dict[str, Any],
) -> UpscaleRecipe:
    manifest = ManifestRepository().get(model_id)
    if domain.value not in {item.value for item in manifest.model.domains}:
        raise ValueError(
            f"Model {model_id!r} does not declare the {domain.value!r} domain"
        )
    behavior = _BEHAVIOR_BY_FAMILY.get(manifest.model.family, EngineBehavior.UNVERIFIED)
    if intent is UpscaleIntent.FAITHFUL and behavior is not EngineBehavior.DETERMINISTIC:
        raise ValueError(
            f"Intent 'faithful' requires a deterministic engine; {model_id!r} declares "
            f"behavior {behavior.value!r}"
        )
    if intent is UpscaleIntent.RESTORE and behavior not in {
        EngineBehavior.DETERMINISTIC,
        EngineBehavior.RESTORATION,
    }:
        raise ValueError(
            f"Intent 'restore' refuses {behavior.value!r} engine {model_id!r}; "
            "use creative-experimental to authorize invention explicitly"
        )
    resolved_parameters = resolve_parameters(manifest, parameters)
    passes: list[RecipePass] = []
    warnings: list[str] = []
    if behavior in {EngineBehavior.GENERATIVE, EngineBehavior.UNVERIFIED}:
        passes.append(
            RecipePass(
                id="faithful-intermediate",
                operation="lanczos-faithful-intermediate",
                model_id="lanczos",
                artifact_role="faithful-intermediate",
                parameters={"resampling": "Pillow.LANCZOS"},
            )
        )
        warnings.append(
            "A deterministic Lanczos intermediate is retained before the experimental output."
        )
    role = {
        UpscaleIntent.FAITHFUL: "faithful-output",
        UpscaleIntent.RESTORE: "restored-output",
        UpscaleIntent.CREATIVE_EXPERIMENTAL: "creative-output",
    }[intent]
    passes.append(
        RecipePass(
            id="selected-model",
            operation="model-inference",
            model_id=model_id,
            artifact_role=role,
            invention_allowed=intent is UpscaleIntent.CREATIVE_EXPERIMENTAL,
            parameters=resolved_parameters,
        )
    )
    if intent is UpscaleIntent.CREATIVE_EXPERIMENTAL:
        warnings.append(
            "Creative output may invent texture, text, identity, or structure; no recipe "
            "recommendation has been scientifically qualified."
        )
    elif behavior is EngineBehavior.RESTORATION:
        warnings.append(
            "Restoration may alter fine detail; this recipe is explicit but not recommended."
        )
    manifest_hash = hashlib.sha256(
        json.dumps(
            manifest.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()
    provisional = {
        "schema_version": 1,
        "document_type": "upscale-recipe",
        "recipe_id": "pending",
        "intent": intent.value,
        "domain": domain.value,
        "model_id": model_id,
        "model_manifest_sha256": manifest_hash,
        "engine_behavior": behavior.value,
        "parameters": resolved_parameters,
        "passes": [item.model_dump(mode="json") for item in passes],
        "qualification_status": (
            "experimental"
            if intent is UpscaleIntent.CREATIVE_EXPERIMENTAL
            else "unqualified"
        ),
        "recommendation_status": "not-evaluated",
        "warnings": warnings,
    }
    identity_hash = recipe_sha256(provisional)
    provisional["recipe_id"] = f"recipe-{identity_hash[:12]}"
    provisional["recipe_hash"] = recipe_sha256(provisional)
    return UpscaleRecipe.model_validate(provisional)


def load_recipe(path: Path) -> UpscaleRecipe:
    try:
        return UpscaleRecipe.model_validate_json(
            path.expanduser().resolve().read_text(encoding="utf-8")
        )
    except (OSError, ValueError) as exc:
        raise ValueError(f"invalid upscale recipe {path}: {exc}") from exc


def save_recipe(path: Path, recipe: UpscaleRecipe) -> Path:
    destination = path.expanduser().resolve()
    write_json_atomic(destination, recipe.model_dump(mode="json"))
    return destination
