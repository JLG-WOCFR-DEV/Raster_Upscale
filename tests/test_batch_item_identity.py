from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image
from typer.testing import CliRunner

from raster_upscale.batch.delivery import resolve_delivery_spec
from raster_upscale.batch.geometry import build_geometry_request
from raster_upscale.batch.identity import (
    apply_item_order,
    assign_item_ids,
    canonical_identity_key,
)
from raster_upscale.batch.runner import BatchRunner
from raster_upscale.batch.schema import DeliveryFormat
from raster_upscale.cli import app
from raster_upscale.conflicts import ConflictPolicy
from raster_upscale.jobs.fingerprint import build_job_fingerprint
from raster_upscale.planning import build_batch_plan
from raster_upscale.recipes.repository import resolve_recipe
from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent


def javascript_posix_lowercase(path: str) -> str:
    """ECMAScript-style ToLowerCase on POSIX paths — independent of assign_item_ids."""
    return path.replace("\\", "/").lower()


def test_javascript_lowercase_mapping_diverges_from_python_casefold_on_eszett() -> None:
    paths = ["ß.png", "t.png"]
    js_sorted = sorted(paths, key=javascript_posix_lowercase)
    js_ids = {
        path: f"item-{index:06d}" for index, path in enumerate(js_sorted, start=1)
    }
    python_ids = assign_item_ids(paths)

    assert javascript_posix_lowercase("ß.png") == "ß.png"
    assert canonical_identity_key("ß.png") == "ss.png"
    assert js_sorted[0] == "t.png"
    assert js_ids["t.png"] == "item-000001"
    assert js_ids["ß.png"] == "item-000002"
    assert python_ids["ß.png"] == "item-000001"
    assert python_ids["t.png"] == "item-000002"
    assert js_ids != python_ids


def test_assign_item_ids_is_stable_for_ascii_and_ignores_presentation_order() -> None:
    assert assign_item_ids(["/tmp/Zebra.png", "/tmp/alpha.png"]) == {
        "/tmp/alpha.png": "item-000001",
        "/tmp/Zebra.png": "item-000002",
    }
    assert assign_item_ids(["/tmp/Zebra.png", "/tmp/alpha.png"]) == assign_item_ids(
        ["/tmp/alpha.png", "/tmp/Zebra.png"]
    )


def test_nfc_composed_and_decomposed_share_an_identity_key() -> None:
    composed = "/tmp/\u00e9.png"
    decomposed = "/tmp/e\u0301.png"
    assert canonical_identity_key(composed) == canonical_identity_key(decomposed)
    mapping = assign_item_ids([decomposed, composed])
    assert mapping[composed] != mapping[decomposed]


def test_item_order_is_a_permutation_and_defaults_to_identity() -> None:
    assigned = ["item-000001", "item-000002"]
    assert apply_item_order(assigned, None) == assigned
    assert apply_item_order(assigned, ["item-000002", "item-000001"]) == [
        "item-000002",
        "item-000001",
    ]
    with pytest.raises(ValueError, match="permutation"):
        apply_item_order(assigned, ["item-000001"])


def _png(path: Path, color: tuple[int, int, int]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 6), color).save(path)
    return path


def _plan(tmp_path: Path, sources: list[Path]):
    return build_batch_plan(
        input_specifications=[str(path) for path in sources],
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


def test_overlay_follows_eszett_source_not_javascript_lowercase_id(tmp_path: Path) -> None:
    eszett = _png(tmp_path / "ß.png", (10, 20, 30))
    tee = _png(tmp_path / "t.png", (40, 50, 60))
    plan = _plan(tmp_path, [tee, eszett])
    ids = {item["source_path"]: item["item_id"] for item in plan.intent["inputs"]}
    assert Path(next(path for path, item_id in ids.items() if item_id == "item-000001")).name == "ß.png"
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
        item_geometry_overrides={
            ids[str(eszett.resolve())]: build_geometry_request(
                scale=4,
                width=None,
                height=None,
                long_edge=None,
                megapixels=None,
                physical_width=None,
                physical_height=None,
                physical_unit=None,
                ppi=None,
                restore_1x=False,
            )
        },
        item_order=["item-000002", "item-000001"],
    )
    assert [Path(item.input.source_path).name for item in record.items] == ["t.png", "ß.png"]
    by_name = {Path(item.input.source_path).name: item for item in record.items}
    assert by_name["ß.png"].input.item_id == "item-000001"
    assert by_name["ß.png"].input.target_width == 32
    assert by_name["t.png"].input.target_width == 16


def test_requested_execution_order_does_not_retarget_item_ids(tmp_path: Path) -> None:
    first = _png(tmp_path / "b.png", (10, 20, 30))
    second = _png(tmp_path / "a.png", (200, 30, 40))
    plan = _plan(tmp_path, [first, second])
    ids = {item["source_path"]: item["item_id"] for item in plan.intent["inputs"]}
    assert Path(next(path for path, item_id in ids.items() if item_id == "item-000001")).name == "a.png"
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
        item_parameter_overrides={ids[str(first.resolve())]: {"sharpening": 0.65}},
        item_order=[ids[str(first.resolve())], ids[str(second.resolve())]],
    )
    assert [Path(item.input.source_path).name for item in record.items] == ["b.png", "a.png"]
    overlay = next(item for item in record.items if Path(item.input.source_path).name == "b.png")
    assert overlay.execution.parameters["sharpening"] == 0.65
    inherited = next(item for item in record.items if Path(item.input.source_path).name == "a.png")
    assert inherited.execution.parameters["sharpening"] == 0.0


def test_batch_item_ids_cli_uses_python_casefold_not_javascript_lowercase() -> None:
    result = CliRunner().invoke(app, ["batch", "item-ids", "ß.png", "t.png", "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout.splitlines()[0])
    assert payload["command"] == "batch.item-ids"
    mapping = {item["path"]: item["item_id"] for item in payload["result"]["items"]}
    assert mapping == {"ß.png": "item-000001", "t.png": "item-000002"}
