from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image, ImageCms

from raster_upscale.batch.delivery import encode_delivery_atomic, resolve_delivery_spec
from raster_upscale.batch.geometry import build_geometry_request
from raster_upscale.batch.inputs import output_relative_path, resolve_batch_inputs
from raster_upscale.batch.runner import BatchRunner
from raster_upscale.batch.schema import BatchItemStatus, BatchRecord, DeliveryFormat, DeliverySpec
from raster_upscale.conflicts import ConflictPolicy
from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted
from raster_upscale.jobs.fingerprint import build_job_fingerprint
from raster_upscale.jobs.journal import load_job_journal
from raster_upscale.jobs.schema import JobState
from raster_upscale.planning import build_batch_plan
from raster_upscale.recipes.repository import resolve_recipe
from raster_upscale.recipes.schema import (
    EngineBehavior,
    RecipeDomain,
    UpscaleIntent,
    UpscaleRecipe,
)


def _image(path: Path, color: tuple[int, int, int]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 6), color).save(path)
    return path


def test_batch_inputs_expand_directories_globs_and_deduplicate_deterministically(
    tmp_path: Path,
) -> None:
    root = tmp_path / "inputs"
    first = _image(root / "a" / "first.png", (1, 2, 3))
    second = _image(root / "b" / "second.jpg", (4, 5, 6))
    (root / "ignored.txt").write_text("not an image", encoding="utf-8")

    resolved = resolve_batch_inputs(
        [str(root), str(root / "**" / "*.png")],
        preserve_tree=True,
    )

    assert [item.source for item in resolved] == sorted(
        [first.resolve(), second.resolve()],
        key=lambda path: path.as_posix().casefold(),
    )
    assert {item.relative_source.as_posix() for item in resolved} == {
        "a/first.png",
        "b/second.jpg",
    }
    assert {output_relative_path(item, name_suffix="-4x").as_posix() for item in resolved} == {
        "a/first-4x.png",
        "b/second-4x.png",
    }


def test_flat_batch_rejects_ambiguous_input_names(tmp_path: Path) -> None:
    first = _image(tmp_path / "one" / "same.png", (1, 2, 3))
    second = _image(tmp_path / "two" / "same.png", (4, 5, 6))

    with pytest.raises(ValueError, match="Input naming collision"):
        resolve_batch_inputs([str(first), str(second)], preserve_tree=False)


def test_batch_plan_freezes_hashes_geometry_destinations_and_conflicts(
    tmp_path: Path,
) -> None:
    source = _image(tmp_path / "inputs" / "photo.png", (10, 20, 30))
    delivery = tmp_path / "outputs"
    delivery.mkdir()
    _image(delivery / "photo-upscaled.png", (0, 0, 0))

    plan = build_batch_plan(
        input_specifications=[str(source)],
        model_id="lanczos",
        output_root=tmp_path / "batch-runs",
        output_directory=delivery,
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
        conflict_policy=ConflictPolicy.RENAME,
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

    assert plan.command == "batch.run"
    assert plan.can_execute is True
    item = plan.intent["inputs"][0]
    assert item["source_path"] == str(source.resolve())
    assert item["target_width"] == 16
    assert item["target_height"] == 12
    assert item["conflict_action"] == "rename"
    assert item["destination"].endswith("photo-upscaled-2.png")
    assert plan.intent["pipeline"] == {
        "decode_capacity": 1,
        "inference_lanes": 1,
        "encode_capacity": 1,
        "backpressure": "sequential",
    }


def test_batch_run_loads_model_once_and_delivers_deterministic_tree(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "one" / "a.png", (10, 20, 30))
    _image(tmp_path / "inputs" / "two" / "b.png", (40, 50, 60))
    plan = _batch_plan(tmp_path, preserve_tree=True)

    record, batch_directory = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
    )

    assert [item.status for item in record.items] == [
        BatchItemStatus.SUCCEEDED,
        BatchItemStatus.SUCCEEDED,
    ]
    assert record.model_session["reuse_count"] == 2
    assert record.pipeline["inference_lanes"] == 1
    assert (tmp_path / "outputs" / "one" / "a-upscaled.png").is_file()
    assert (tmp_path / "outputs" / "two" / "b-upscaled.png").is_file()
    assert (batch_directory / "batch.json").is_file()
    assert load_job_journal(batch_directory / "job.json").state is JobState.SUCCEEDED


def test_batch_skip_conflict_does_not_load_model(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    _image(tmp_path / "outputs" / "a-upscaled.png", (1, 1, 1))
    plan = _batch_plan(tmp_path, conflict_policy=ConflictPolicy.SKIP)
    runner = BatchRunner()

    with patch.object(
        runner.orchestrator,
        "open_session",
        side_effect=AssertionError("skip-only batch must not load a model"),
    ):
        record, batch_directory = runner.run(
            plan=plan,
            job_fingerprint=build_job_fingerprint(plan),
        )

    assert record.items[0].status is BatchItemStatus.SKIPPED
    assert record.items[0].attempts[0].status == "skipped"
    assert load_job_journal(batch_directory / "job.json").state is JobState.SUCCEEDED


def test_batch_resume_reuses_verified_output_and_finishes_remaining_item(
    tmp_path: Path,
) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    _image(tmp_path / "inputs" / "b.png", (40, 50, 60))
    plan = _batch_plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)
    cancellation = CancellationToken()

    def cancel_after_first(update) -> None:
        if update.phase == "batch-files" and update.current == 1:
            cancellation.cancel("stop batch after first", source="test")

    with pytest.raises(JobInterrupted) as raised:
        BatchRunner().run(
            plan=plan,
            job_fingerprint=fingerprint,
            progress=cancel_after_first,
            cancellation=cancellation,
        )
    batch_directory = Path(raised.value.details["batch_directory"])
    interrupted_payload = json.loads((batch_directory / "batch.json").read_text(encoding="utf-8"))
    first_run = interrupted_payload["items"][0]["run_directory"]

    record, resumed_directory = BatchRunner().run(
        plan=plan,
        job_fingerprint=fingerprint,
        resume_batch=batch_directory,
    )

    assert resumed_directory == batch_directory
    assert record.items[0].run_directory == first_run
    assert all(item.status is BatchItemStatus.SUCCEEDED for item in record.items)
    assert [
        attempt.state for attempt in load_job_journal(batch_directory / "job.json").attempts
    ] == [
        JobState.INTERRUPTED,
        JobState.SUCCEEDED,
    ]


def test_batch_resume_invalidates_changed_delivery_hash(tmp_path: Path) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    _image(tmp_path / "inputs" / "b.png", (40, 50, 60))
    plan = _batch_plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)
    cancellation = CancellationToken()

    def cancel_after_first(update) -> None:
        if update.phase == "batch-files" and update.current == 1:
            cancellation.cancel("stop batch after first", source="test")

    with pytest.raises(JobInterrupted) as raised:
        BatchRunner().run(
            plan=plan,
            job_fingerprint=fingerprint,
            progress=cancel_after_first,
            cancellation=cancellation,
        )
    batch_directory = Path(raised.value.details["batch_directory"])
    delivered = tmp_path / "outputs" / "a-upscaled.png"
    delivered.write_bytes(delivered.read_bytes() + b"changed")

    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=fingerprint,
        resume_batch=batch_directory,
    )

    assert [attempt.status for attempt in record.items[0].attempts] == [
        "succeeded",
        "invalidated",
        "succeeded",
    ]


def test_batch_resume_recovers_delivery_published_before_hard_crash(
    tmp_path: Path,
    monkeypatch,
) -> None:
    import raster_upscale.batch.runner as batch_module

    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    plan = _batch_plan(tmp_path)
    fingerprint = build_job_fingerprint(plan)
    original_publish = batch_module.encode_delivery_atomic

    def publish_then_crash(*args, **kwargs) -> None:
        original_publish(*args, **kwargs)
        raise SystemExit("simulated hard crash after atomic delivery")

    monkeypatch.setattr(batch_module, "encode_delivery_atomic", publish_then_crash)
    with pytest.raises(SystemExit, match="simulated hard crash"):
        BatchRunner().run(plan=plan, job_fingerprint=fingerprint)

    batch_directory = next((tmp_path / "batch-runs").iterdir())
    partial = json.loads((batch_directory / "batch.json").read_text(encoding="utf-8"))
    assert partial["items"][0]["status"] == "running"
    assert partial["items"][0]["canonical_output_sha256"] is not None
    assert partial["items"][0]["delivered_output"] is None
    assert load_job_journal(batch_directory / "job.json").state is JobState.RUNNING

    monkeypatch.setattr(batch_module, "encode_delivery_atomic", original_publish)
    resumed_runner = BatchRunner()
    with patch.object(
        resumed_runner.orchestrator,
        "open_session",
        side_effect=AssertionError("durable delivery recovery must not repeat inference"),
    ):
        record, _ = resumed_runner.run(
            plan=plan,
            job_fingerprint=fingerprint,
            resume_batch=batch_directory,
        )

    assert record.items[0].status is BatchItemStatus.SUCCEEDED
    assert [attempt.status for attempt in record.items[0].attempts] == ["succeeded"]
    assert load_job_journal(batch_directory / "job.json").state is JobState.SUCCEEDED


@pytest.mark.parametrize(
    ("output_format", "quality", "suffix", "pillow_format"),
    [
        (DeliveryFormat.PNG, None, ".png", "PNG"),
        (DeliveryFormat.JPEG, 91, ".jpg", "JPEG"),
        (DeliveryFormat.WEBP, 88, ".webp", "WEBP"),
        (DeliveryFormat.TIFF, None, ".tif", "TIFF"),
    ],
)
def test_delivery_encoder_records_format_color_metadata_and_transformations(
    tmp_path: Path,
    output_format: DeliveryFormat,
    quality: int | None,
    suffix: str,
    pillow_format: str,
) -> None:
    canonical = tmp_path / "canonical.png"
    icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    exif = Image.Exif()
    exif[315] = "private author"
    Image.new("RGB", (9, 7), (20, 30, 40)).save(
        canonical,
        format="PNG",
        icc_profile=icc,
        exif=exif,
    )
    destination = tmp_path / f"delivery{suffix}"
    spec = resolve_delivery_spec(
        output_format=output_format,
        quality=quality,
        bit_depth=8,
    )

    artifact = encode_delivery_atomic(canonical, destination, spec)

    with Image.open(destination) as delivered:
        assert delivered.format == pillow_format
        assert delivered.size == (9, 7)
        assert 315 not in delivered.getexif()
    assert artifact.path == str(destination)
    assert artifact.format is output_format
    assert artifact.bit_depth == 8
    assert artifact.quality == quality
    assert artifact.source_icc_profile_sha256 == artifact.output_icc_profile_sha256
    assert artifact.metadata_policy == "safe"
    assert artifact.exif_present is False
    assert [step["operation"] for step in artifact.transformations][-2:] == [
        "encode",
        "metadata",
    ]


def test_jpeg_delivery_is_derived_while_canonical_png_remains_unchanged(
    tmp_path: Path,
) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    delivery_spec = resolve_delivery_spec(
        output_format=DeliveryFormat.JPEG,
        quality=90,
        bit_depth=8,
    )
    plan = _batch_plan(tmp_path, delivery_spec=delivery_spec)

    record, batch_directory = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
    )

    item = record.items[0]
    canonical = batch_directory / str(item.canonical_output)
    delivery = tmp_path / "outputs" / "a-upscaled.jpg"
    with Image.open(canonical) as canonical_image:
        assert canonical_image.format == "PNG"
    with Image.open(delivery) as delivered_image:
        assert delivered_image.format == "JPEG"
    assert item.delivery is not None
    assert item.delivery.format is DeliveryFormat.JPEG
    assert item.delivery.quality == 90
    assert item.canonical_output_sha256 != item.delivered_output_sha256


@pytest.mark.parametrize(
    "output_format",
    [DeliveryFormat.PNG, DeliveryFormat.WEBP, DeliveryFormat.TIFF],
)
def test_lossless_alpha_policy_is_verified_for_supported_formats(
    tmp_path: Path,
    output_format: DeliveryFormat,
) -> None:
    canonical = tmp_path / "alpha.png"
    Image.new("RGBA", (6, 5), (10, 20, 30, 40)).save(canonical)
    spec = resolve_delivery_spec(
        output_format=output_format,
        quality=(90 if output_format is DeliveryFormat.WEBP else None),
        bit_depth=8,
    )
    destination = tmp_path / f"alpha{spec.extension}"

    artifact = encode_delivery_atomic(canonical, destination, spec)

    assert artifact.alpha_policy == "preserve"
    assert artifact.has_alpha is True
    with Image.open(destination) as delivered:
        assert "A" in delivered.getbands()


def test_jpeg_preflight_rejects_alpha_and_unverified_bit_depth(tmp_path: Path) -> None:
    source = tmp_path / "inputs" / "alpha.png"
    source.parent.mkdir(parents=True)
    Image.new("RGBA", (8, 6), (1, 2, 3, 4)).save(source)
    jpeg = resolve_delivery_spec(
        output_format=DeliveryFormat.JPEG,
        quality=None,
        bit_depth=8,
    )

    with pytest.raises(ValueError, match="rejects alpha"):
        _batch_plan(tmp_path, delivery_spec=jpeg)
    with pytest.raises(ValueError, match="16-bit delivery remains gated by S5"):
        resolve_delivery_spec(
            output_format=DeliveryFormat.PNG,
            quality=None,
            bit_depth=16,
        )


def test_user_batch_v1_migrates_without_claiming_delivery_verification(
    tmp_path: Path,
) -> None:
    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    plan = _batch_plan(tmp_path)
    record, _ = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
    )
    legacy = record.model_dump(mode="json")
    legacy["schema_version"] = 1
    legacy.pop("delivery_spec")
    legacy.pop("geometry_request")
    for item in legacy["items"]:
        item["input"].pop("source_has_alpha")
        item["input"].pop("geometry")
        item.pop("delivery")

    migrated = BatchRecord.model_validate(legacy)

    assert migrated.schema_version == 3
    assert migrated.geometry_request.mode.value == "scale"
    assert migrated.delivery_spec.metadata_policy == "copy-legacy"
    assert migrated.items[0].delivery is not None
    assert migrated.items[0].delivery.verification_status == "legacy-unverified"


def test_creative_faithful_intermediate_exists_before_selected_inference(
    tmp_path: Path,
    monkeypatch,
) -> None:
    import raster_upscale.recipes.repository as recipe_module

    _image(tmp_path / "inputs" / "a.png", (10, 20, 30))
    monkeypatch.setitem(
        recipe_module._BEHAVIOR_BY_FAMILY,
        "deterministic-resampler",
        EngineBehavior.GENERATIVE,
    )
    recipe = resolve_recipe(
        model_id="lanczos",
        intent=UpscaleIntent.CREATIVE_EXPERIMENTAL,
        domain=RecipeDomain.PHOTO,
        parameters={},
    )
    plan = _batch_plan(tmp_path, recipe=recipe)
    runner = BatchRunner()
    adapter = runner.orchestrator.adapters.get(
        runner.orchestrator.manifests.get("lanczos").adapter
    )
    original_infer = adapter.infer

    def assert_intermediate_before_infer(*args, **kwargs):
        request = args[-1]
        assert (request.output_path.parent / "faithful-intermediate.png").is_file()
        return original_infer(*args, **kwargs)

    with patch.object(adapter, "infer", side_effect=assert_intermediate_before_infer):
        record, batch_directory = runner.run(
            plan=plan,
            job_fingerprint=build_job_fingerprint(plan),
        )

    run_directory = batch_directory / str(record.items[0].run_directory)
    stored = json.loads((run_directory / "run.json").read_text(encoding="utf-8"))
    assert stored["context"]["recipe"]["intent"] == "creative-experimental"
    assert stored["context"]["recipe"]["faithful_intermediate"]["sha256"]


def _batch_plan(
    tmp_path: Path,
    *,
    preserve_tree: bool = False,
    conflict_policy: ConflictPolicy = ConflictPolicy.FAIL,
    delivery_spec: DeliverySpec | None = None,
    recipe: UpscaleRecipe | None = None,
):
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
        preserve_tree=preserve_tree,
        name_suffix="-upscaled",
        conflict_policy=conflict_policy,
        continue_on_error=True,
        delivery_spec=delivery_spec
        or resolve_delivery_spec(
            output_format=DeliveryFormat.PNG,
            quality=None,
            bit_depth=8,
        ),
        recipe=recipe
        or resolve_recipe(
            model_id="lanczos",
            intent=UpscaleIntent.RESTORE,
            domain=RecipeDomain.PHOTO,
            parameters={},
        ),
    )
