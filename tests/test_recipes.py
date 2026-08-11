from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image
from typer.testing import CliRunner

from raster_upscale.cli import app
from raster_upscale.recipes.artifacts import attach_recipe_artifacts
from raster_upscale.recipes.repository import load_recipe, resolve_recipe
from raster_upscale.recipes.schema import (
    EngineBehavior,
    RecipeDomain,
    UpscaleIntent,
    UpscaleRecipe,
    recipe_sha256,
)
from raster_upscale.runs.orchestrator import RunOrchestrator


def _payload(result) -> dict:
    assert result.exception is None, result.output
    assert result.stderr == ""
    lines = result.stdout.splitlines()
    assert len(lines) == 1
    return json.loads(lines[0])


def test_recipe_resolver_separates_intent_domain_and_engine_risk() -> None:
    faithful = resolve_recipe(
        model_id="lanczos",
        intent=UpscaleIntent.FAITHFUL,
        domain=RecipeDomain.ARCHIVE,
        parameters={},
    )
    creative = resolve_recipe(
        model_id="mflux-seedvr2-3b",
        intent=UpscaleIntent.CREATIVE_EXPERIMENTAL,
        domain=RecipeDomain.PHOTO,
        parameters={},
    )

    assert faithful.engine_behavior is EngineBehavior.DETERMINISTIC
    assert faithful.qualification_status == "unqualified"
    assert faithful.recommendation_status == "not-evaluated"
    assert [item.artifact_role for item in faithful.passes] == ["faithful-output"]
    assert creative.engine_behavior is EngineBehavior.GENERATIVE
    assert creative.qualification_status == "experimental"
    assert [item.artifact_role for item in creative.passes] == [
        "faithful-intermediate",
        "creative-output",
    ]
    assert creative.passes[1].invention_allowed is True
    assert "invent" in creative.warnings[-1].lower()

    with pytest.raises(ValueError, match="requires a deterministic engine"):
        resolve_recipe(
            model_id="mflux-seedvr2-3b",
            intent=UpscaleIntent.FAITHFUL,
            domain=RecipeDomain.PHOTO,
            parameters={},
        )
    with pytest.raises(ValueError, match="creative-experimental"):
        resolve_recipe(
            model_id="mflux-seedvr2-3b",
            intent=UpscaleIntent.RESTORE,
            domain=RecipeDomain.PHOTO,
            parameters={},
        )
    with pytest.raises(ValueError, match="does not declare"):
        resolve_recipe(
            model_id="mflux-seedvr2-3b",
            intent=UpscaleIntent.CREATIVE_EXPERIMENTAL,
            domain=RecipeDomain.PORTRAIT,
            parameters={},
        )


def test_recipe_export_validate_and_batch_import_round_trip(tmp_path: Path) -> None:
    recipe_path = tmp_path / "recipes" / "archive.json"
    base = [
        "recipe",
        "export",
        "--model",
        "lanczos",
        "--intent",
        "faithful",
        "--domain",
        "archive",
        "--output",
        str(recipe_path),
        "--json",
    ]
    runner = CliRunner()
    dry = _payload(runner.invoke(app, [*base, "--dry-run"]))
    assert dry["result"]["dry_run"] is True
    assert not recipe_path.exists()

    exported = _payload(runner.invoke(app, base))
    assert recipe_path.is_file()
    assert exported["result"]["recipe"]["intent"] == "faithful"
    validated = _payload(
        runner.invoke(app, ["recipe", "validate", str(recipe_path), "--json"])
    )
    assert validated["result"]["recipe_hash"] == exported["result"]["recipe"]["recipe_hash"]

    source = tmp_path / "input.png"
    Image.new("RGB", (5, 4), (10, 20, 30)).save(source)
    batch = _payload(
        runner.invoke(
            app,
            [
                "batch",
                "run",
                str(source),
                "--recipe",
                str(recipe_path),
                "--device",
                "cpu",
                "--dtype",
                "uint8",
                "--scale",
                "2",
                "--output-root",
                str(tmp_path / "batch-runs"),
                "--output-dir",
                str(tmp_path / "outputs"),
                "--json",
            ],
        )
    )
    assert batch["result"]["recipe"]["recipe_hash"] == validated["result"]["recipe_hash"]
    record = json.loads(
        Path(batch["result"]["batch_directory"], "batch.json").read_text(encoding="utf-8")
    )
    assert record["model_session"]["recipe"]["domain"] == "archive"


def test_recipe_hash_tampering_is_rejected(tmp_path: Path) -> None:
    recipe = resolve_recipe(
        model_id="lanczos",
        intent=UpscaleIntent.RESTORE,
        domain=RecipeDomain.PHOTO,
        parameters={},
    )
    payload = recipe.model_dump(mode="json")
    payload["parameters"]["reducing_gap"] = 2.0
    path = tmp_path / "tampered.json"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="recipe hash"):
        load_recipe(path)


def test_self_hashed_recipe_cannot_override_canonical_engine_semantics(
    tmp_path: Path,
) -> None:
    recipe = resolve_recipe(
        model_id="mflux-seedvr2-3b",
        intent=UpscaleIntent.CREATIVE_EXPERIMENTAL,
        domain=RecipeDomain.PHOTO,
        parameters={},
    )
    payload = recipe.model_dump(mode="json")
    payload["engine_behavior"] = "deterministic"
    payload["passes"] = [payload["passes"][-1]]
    material = {key: value for key, value in payload.items() if key != "recipe_hash"}
    payload["recipe_hash"] = recipe_sha256(material)
    forged = UpscaleRecipe.model_validate(payload)
    path = tmp_path / "forged.json"
    path.write_text(json.dumps(forged.model_dump(mode="json")), encoding="utf-8")

    result = CliRunner().invoke(app, ["recipe", "validate", str(path), "--json"])

    assert result.exit_code == 2
    failure = json.loads(result.stdout)
    assert failure["error"]["code"] == "recipe.invalid"
    assert "canonical local resolver" in failure["error"]["message"]


def test_generative_recipe_materializes_separate_faithful_intermediate(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source.png"
    Image.new("RGB", (7, 5), (10, 20, 30)).save(source)
    record, run_directory = RunOrchestrator().run(
        model_id="lanczos",
        source_path=source,
        output_root=tmp_path / "runs",
        scale=2,
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        generate_report=False,
    )
    creative = resolve_recipe(
        model_id="mflux-seedvr2-3b",
        intent=UpscaleIntent.CREATIVE_EXPERIMENTAL,
        domain=RecipeDomain.PHOTO,
        parameters={},
    )

    attach_recipe_artifacts(
        record=record,
        run_directory=run_directory,
        recipe=creative,
    )

    faithful = run_directory / record.artifacts["faithful_intermediate"]
    canonical = run_directory / record.artifacts["output"]
    assert faithful.is_file()
    assert faithful != canonical
    stored = json.loads((run_directory / "run.json").read_text(encoding="utf-8"))
    evidence = stored["context"]["recipe"]["faithful_intermediate"]
    assert evidence["sha256"]
    assert evidence["artifact"] == "artifacts/faithful-intermediate.png"
    assert stored["context"]["recipe"]["qualification_status"] == "experimental"
