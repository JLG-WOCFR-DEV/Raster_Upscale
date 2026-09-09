from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from raster_upscale.batch.delivery import resolve_delivery_spec
from raster_upscale.batch.geometry import build_geometry_request
from raster_upscale.batch.runner import BatchRunner
from raster_upscale.batch.schema import BatchItemStatus, DeliveryFormat
from raster_upscale.conflicts import ConflictPolicy
from raster_upscale.jobs.fingerprint import build_job_fingerprint
from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.planning import build_batch_plan
from raster_upscale.recipes.repository import resolve_recipe
from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent
from raster_upscale.runs.orchestrator import RunOrchestrator
from raster_upscale.runs.session import load_identity_parameters, model_session_key


def _image(path: Path, color: tuple[int, int, int]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 6), color).save(path)
    return path


def _batch_plan(tmp_path: Path):
    return build_batch_plan(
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


def install_lanczos_fixtures(monkeypatch: pytest.MonkeyPatch) -> None:
    lanczos = ManifestRepository().get("lanczos")
    fixtures = {
        "fixture-a": lanczos.model_copy(update={"id": "fixture-a"}),
        "fixture-b": lanczos.model_copy(update={"id": "fixture-b"}),
    }
    original = ManifestRepository.get

    def get(self, model_id: str):
        cloned = fixtures.get(model_id)
        if cloned is not None:
            return cloned
        return original(self, model_id)

    monkeypatch.setattr(ManifestRepository, "get", get)


def test_lanczos_sharpening_is_inference_only_in_the_session_key() -> None:
    sharp = {"reducing_gap": 3.0, "sharpening": 0.65}
    plain = {"reducing_gap": 3.0, "sharpening": 0.0}
    assert load_identity_parameters("lanczos", sharp) == {}
    assert load_identity_parameters("lanczos", sharp) == load_identity_parameters("lanczos", plain)
    assert load_identity_parameters("fixture-a", sharp) == sharp
    shared = model_session_key(
        model_id="lanczos",
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters=sharp,
        model_path=None,
        model_path_sha256=None,
    )
    other = model_session_key(
        model_id="lanczos",
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters=plain,
        model_path=None,
        model_path_sha256=None,
    )
    assert shared == other


def test_fixture_a_b_a_reloads_three_times_without_neural_weights(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_lanczos_fixtures(monkeypatch)
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    _image(tmp_path / "inputs" / "b.png", (40, 50, 60))
    _image(tmp_path / "inputs" / "c.png", (70, 80, 90))
    plan = _batch_plan(tmp_path)
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
        item_model_overrides={
            "item-000001": "fixture-a",
            "item-000002": "fixture-b",
            "item-000003": "fixture-a",
        },
    )

    assert [item.status for item in record.items] == [
        BatchItemStatus.SUCCEEDED,
        BatchItemStatus.SUCCEEDED,
        BatchItemStatus.SUCCEEDED,
    ]
    assert [item.execution.model_id for item in record.items] == [
        "fixture-a",
        "fixture-b",
        "fixture-a",
    ]
    assert record.model_session["session_loads"] == [
        "fixture-a",
        "fixture-b",
        "fixture-a",
    ]
    assert all(Path(item.delivered_output).is_file() for item in record.items)


def test_load_failure_of_fixture_b_fails_only_that_item(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_lanczos_fixtures(monkeypatch)
    original = RunOrchestrator.open_session

    def open_session(self, **kwargs):
        if kwargs["model_id"] == "fixture-b":
            raise RuntimeError("fixture-b unavailable")
        return original(self, **kwargs)

    monkeypatch.setattr(RunOrchestrator, "open_session", open_session)
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    _image(tmp_path / "inputs" / "b.png", (40, 50, 60))
    _image(tmp_path / "inputs" / "c.png", (70, 80, 90))
    plan = _batch_plan(tmp_path)
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
        item_model_overrides={
            "item-000001": "fixture-a",
            "item-000002": "fixture-b",
            "item-000003": "fixture-a",
        },
    )

    assert [item.status for item in record.items] == [
        BatchItemStatus.SUCCEEDED,
        BatchItemStatus.FAILED,
        BatchItemStatus.SUCCEEDED,
    ]
    assert "fixture-b unavailable" in (record.items[1].error or "")
    assert record.items[1].delivered_output is None
    assert record.model_session["session_loads"] == ["fixture-a", "fixture-a"]


def test_lanczos_parameter_overlay_reuses_one_session(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    _image(tmp_path / "inputs" / "b.png", (40, 50, 60))
    plan = _batch_plan(tmp_path)
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
        item_parameter_overrides={"item-000002": {"sharpening": 0.65}},
    )

    assert all(item.status is BatchItemStatus.SUCCEEDED for item in record.items)
    assert record.model_session["session_loads"] == ["lanczos"]
    assert record.model_session["reuse_count"] == 2
