from __future__ import annotations

from pathlib import Path

import typer

from raster_upscale.cli_support import emit_machine_result, exit_with_error, parse_parameters
from raster_upscale.conflicts import ConflictPolicy
from raster_upscale.manifests.repository import ManifestError
from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent
from raster_upscale.services.recipes import RecipeService

recipe_app = typer.Typer(no_args_is_help=True)


@recipe_app.command("export")
def export_recipe(
    model: str = typer.Option(..., "--model", "-m"),
    intent: UpscaleIntent = typer.Option(
        UpscaleIntent.RESTORE,
        "--intent",
        case_sensitive=False,
    ),
    domain: RecipeDomain = typer.Option(
        RecipeDomain.PHOTO,
        "--domain",
        case_sensitive=False,
    ),
    param: list[str] | None = typer.Option(None, "--param"),
    output: Path = typer.Option(..., "--output", "-o"),
    on_conflict: ConflictPolicy = typer.Option(
        ConflictPolicy.FAIL,
        "--on-conflict",
        case_sensitive=False,
    ),
    dry_run: bool = typer.Option(False, "--dry-run"),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Export an explicit, unhashed-by-path processing recipe."""
    try:
        result = RecipeService().export(
            model_id=model,
            intent=intent,
            domain=domain,
            parameters=parse_parameters(param or []),
            output=output,
            on_conflict=on_conflict,
            dry_run=dry_run,
        )
    except (ManifestError, OSError, ValueError) as exc:
        exit_with_error(
            as_json=as_json,
            command="recipe.export",
            code="recipe.configuration",
            message=str(exc),
            exit_code=2,
        )
    if as_json:
        emit_machine_result("recipe.export", result.model_dump(mode="json"))
    else:
        typer.echo(f"Recipe: {result.recipe.recipe_id}")
        typer.echo(f"Hash:   {result.recipe.recipe_hash}")
        typer.echo(f"Path:   {result.path}")
        if result.dry_run:
            typer.echo("Dry-run: no file written")
        elif result.skipped:
            typer.echo("Skipped: destination already exists")


@recipe_app.command("validate")
def validate_recipe(
    recipe_path: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
    ),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Validate the recipe schema, digest, model manifest, domain and parameters."""
    try:
        result = RecipeService().validate(recipe_path)
    except (ManifestError, OSError, ValueError) as exc:
        exit_with_error(
            as_json=as_json,
            command="recipe.validate",
            code="recipe.invalid",
            message=str(exc),
            exit_code=2,
        )
    if as_json:
        emit_machine_result("recipe.validate", result.model_dump(mode="json"))
    else:
        typer.echo(f"Validated recipe {result.recipe_id} ({result.recipe_hash}).")
