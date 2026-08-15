from __future__ import annotations

from pathlib import Path

from PIL import Image

from raster_upscale.image.io import inspect_image, save_with_source_metadata
from raster_upscale.recipes.schema import UpscaleRecipe
from raster_upscale.runs.schema import RunRecord
from raster_upscale.storage import write_json_atomic


def attach_recipe_artifacts(
    *,
    record: RunRecord,
    run_directory: Path,
    recipe: UpscaleRecipe,
) -> None:
    record.context["recipe"] = {
        "recipe_id": recipe.recipe_id,
        "recipe_hash": recipe.recipe_hash,
        "intent": recipe.intent.value,
        "domain": recipe.domain.value,
        "engine_behavior": recipe.engine_behavior.value,
        "qualification_status": recipe.qualification_status,
        "recommendation_status": recipe.recommendation_status,
        "passes": [item.model_dump(mode="json") for item in recipe.passes],
    }
    faithful_pass = next(
        (
            item
            for item in recipe.passes
            if item.operation == "lanczos-faithful-intermediate"
        ),
        None,
    )
    if faithful_pass is not None:
        source = run_directory / record.artifacts["input_normalized"]
        destination = run_directory / "artifacts" / "faithful-intermediate.png"
        assert record.geometry is not None
        with Image.open(source) as image:
            image.load()
            faithful = image.resize(
                (record.geometry.target_width, record.geometry.target_height),
                Image.Resampling.LANCZOS,
            )
            save_with_source_metadata(faithful, source, destination)
        metadata = inspect_image(destination)
        record.artifacts["faithful_intermediate"] = destination.relative_to(
            run_directory
        ).as_posix()
        record.context["recipe"]["faithful_intermediate"] = {
            "pass_id": faithful_pass.id,
            "artifact": record.artifacts["faithful_intermediate"],
            "sha256": metadata.sha256,
            "width": metadata.width,
            "height": metadata.height,
            "icc_profile_sha256": metadata.icc_profile_sha256,
        }
    write_json_atomic(run_directory / "run.json", record.model_dump(mode="json"))
