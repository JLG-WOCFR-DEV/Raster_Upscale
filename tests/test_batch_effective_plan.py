from __future__ import annotations

import json
from pathlib import Path

from PIL import Image
from typer.testing import CliRunner

from raster_upscale.cli import app


def _payload(result) -> dict:
    assert result.exception is None, result.output
    assert result.stderr == ""
    lines = result.stdout.splitlines()
    assert len(lines) == 1
    return json.loads(lines[0])


def _failure_payload(result, *, exit_code: int) -> dict:
    assert result.exit_code == exit_code, result.output
    assert result.stderr == ""
    lines = result.stdout.splitlines()
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert payload["status"] in {"failed", "partial"}
    return payload


def _batch_args(tmp_path: Path, *extra: str) -> list[str]:
    inputs = tmp_path / "inputs"
    inputs.mkdir(exist_ok=True)
    return [
        "batch",
        "run",
        str(inputs),
        "--model",
        "lanczos",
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
        *extra,
    ]


def test_dry_run_geometry_overlay_reports_effective_scale_without_changing_plan_hash(
    tmp_path: Path,
) -> None:
    arguments = _batch_args(tmp_path)
    Image.new("RGB", (8, 6), (10, 20, 30)).save(tmp_path / "inputs" / "a.png")
    Image.new("RGB", (8, 6), (40, 50, 60)).save(tmp_path / "inputs" / "b.png")
    overlay = ["--item-geometry", "item-000002:scale=4"]
    runner = CliRunner()

    dry_plain = _payload(runner.invoke(app, [*arguments, "--dry-run"]))
    dry_overlay = _payload(runner.invoke(app, [*arguments, *overlay, "--dry-run"]))

    assert dry_plain["result"]["plan"]["plan_hash"] == dry_overlay["result"]["plan"]["plan_hash"]
    envelope = dry_overlay["result"]["plan"]["intent"]["inputs"]
    assert envelope[0]["target_width"] == 16
    assert envelope[0]["target_height"] == 12
    assert envelope[1]["target_width"] == 16
    assert envelope[1]["target_height"] == 12
    effective = {item["item_id"]: item for item in dry_overlay["result"]["effective_items"]}
    assert effective["item-000001"]["target_width"] == 16
    assert effective["item-000001"]["target_height"] == 12
    assert effective["item-000002"]["target_width"] == 32
    assert effective["item-000002"]["target_height"] == 24
    assert effective["item-000002"]["geometry_request"]["scale"] == 4.0
    assert not (tmp_path / "batch-runs").exists()


def test_dry_run_jpeg_overlay_reports_effective_jpg_name_without_changing_plan_hash(
    tmp_path: Path,
) -> None:
    arguments = _batch_args(tmp_path)
    Image.new("RGB", (8, 6), (10, 20, 30)).save(tmp_path / "inputs" / "a.png")
    Image.new("RGB", (8, 6), (40, 50, 60)).save(tmp_path / "inputs" / "b.png")
    overlay = ["--item-format", "item-000002:format=jpeg"]
    runner = CliRunner()

    dry_plain = _payload(runner.invoke(app, [*arguments, "--dry-run"]))
    dry_overlay = _payload(runner.invoke(app, [*arguments, *overlay, "--dry-run"]))

    assert dry_plain["result"]["plan"]["plan_hash"] == dry_overlay["result"]["plan"]["plan_hash"]
    assert dry_overlay["result"]["plan"]["intent"]["inputs"][1]["relative_output"].endswith(".png")
    assert dry_overlay["result"]["effective_items"][1]["relative_output"].endswith(".jpg")
    assert dry_overlay["result"]["effective_items"][1]["delivery_spec"]["format"] == "jpeg"
    assert not (tmp_path / "batch-runs").exists()


def test_invalid_sharpening_overlay_is_refused_before_journal(tmp_path: Path) -> None:
    arguments = _batch_args(tmp_path)
    Image.new("RGB", (8, 6), (10, 20, 30)).save(tmp_path / "inputs" / "a.png")
    failure = _failure_payload(
        CliRunner().invoke(
            app,
            [*arguments, "--item-param", "item-000001:sharpening=999", "--dry-run"],
        ),
        exit_code=2,
    )
    assert "sharpening" in failure["error"]["message"]
    assert not (tmp_path / "batch-runs").exists()


def test_jpeg_overlay_refuses_alpha_source_before_journal(tmp_path: Path) -> None:
    arguments = _batch_args(tmp_path)
    Image.new("RGBA", (8, 6), (10, 20, 30, 255)).save(tmp_path / "inputs" / "a.png")
    failure = _failure_payload(
        CliRunner().invoke(
            app,
            [*arguments, "--item-format", "item-000001:format=jpeg", "--dry-run"],
        ),
        exit_code=2,
    )
    assert "alpha source" in failure["error"]["message"]
    assert not (tmp_path / "batch-runs").exists()


def test_resume_cli_refuses_new_item_overlays(tmp_path: Path) -> None:
    from raster_upscale.batch.delivery import resolve_delivery_spec
    from raster_upscale.batch.geometry import build_geometry_request
    from raster_upscale.batch.runner import BatchRunner
    from raster_upscale.batch.schema import DeliveryFormat
    from raster_upscale.conflicts import ConflictPolicy
    from raster_upscale.jobs.cancellation import PauseToken
    from raster_upscale.jobs.fingerprint import build_job_fingerprint
    from raster_upscale.planning import build_batch_plan
    from raster_upscale.recipes.repository import resolve_recipe
    from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent

    arguments = _batch_args(tmp_path)
    Image.new("RGB", (8, 6), (10, 20, 30)).save(tmp_path / "inputs" / "a.png")
    Image.new("RGB", (8, 6), (40, 50, 60)).save(tmp_path / "inputs" / "b.png")
    pause = PauseToken()

    def on_progress(update) -> None:
        if update.phase == "batch-files" and update.current == 1:
            pause.pause("pause after first durable item", source="test")

    plan = build_batch_plan(
        input_specifications=[str(tmp_path / "inputs")],
        model_id="lanczos",
        output_root=tmp_path / "batch-runs",
        output_directory=tmp_path / "outputs",
        geometry_request=build_geometry_request(
            scale=2,
            width=None,
            height=None,
            long_edge=None,
            megapixels=None,
            physical_width=None,
            physical_height=None,
            physical_unit=None,
            ppi=None,
            restore_1x=False,
        ),
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        model_path=None,
        preserve_tree=False,
        name_suffix="-upscaled",
        conflict_policy=ConflictPolicy.FAIL,
        continue_on_error=True,
        delivery_spec=resolve_delivery_spec(
            output_format=DeliveryFormat.PNG,
            quality=None,
            bit_depth=8,
        ),
        recipe=resolve_recipe(
            model_id="lanczos",
            intent=UpscaleIntent.RESTORE,
            domain=RecipeDomain.PHOTO,
            parameters={},
        ),
    )
    paused, batch_directory = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
        progress=on_progress,
        pause=pause,
    )
    assert paused.items[0].status.value == "succeeded"
    failure = _failure_payload(
        CliRunner().invoke(
            app,
            [
                *arguments,
                "--resume",
                str(batch_directory),
                "--item-format",
                "item-000001:format=jpeg",
            ],
        ),
        exit_code=2,
    )
    assert "resume refuses" in failure["error"]["message"]
