from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image
from pydantic import ValidationError

from raster_upscale.audition import (
    AuditionCandidate,
    AuditionRoiPlan,
    AuditionRuntimeIdentity,
    PixelRect,
    audition_cache_key,
    audition_candidate_from_recipe,
    audition_treatment_sha256,
    build_audition_roi_plan,
    prepare_audition_crop,
)
from raster_upscale.image.io import inspect_image, sha256_file
from raster_upscale.recipes.repository import resolve_recipe
from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent


def _candidate(index: int, *, model_id: str | None = None) -> AuditionCandidate:
    return AuditionCandidate(
        candidate_id=f"candidate-{index}",
        label=chr(64 + index),
        model_id=model_id or f"engine-{index}",
        recipe_sha256=f"{index:x}" * 64,
        treatment_sha256=f"{index + 4:x}" * 64,
    )


def _plan(**overrides: object) -> AuditionRoiPlan:
    values: dict[str, object] = {
        "source_sha256": "a" * 64,
        "source_width": 4_000,
        "source_height": 3_000,
        "scale": 2,
        "roi": PixelRect(x=400, y=300, width=512, height=256),
        "candidates": [_candidate(1), _candidate(2)],
    }
    values.update(overrides)
    return build_audition_roi_plan(**values)  # type: ignore[arg-type]


def test_resolves_context_and_exact_output_roi() -> None:
    plan = _plan()

    assert plan.context_pixels == 64
    assert plan.crop == PixelRect(x=336, y=236, width=640, height=384)
    assert plan.output_roi == PixelRect(x=128, y=128, width=1_024, height=512)
    assert len(plan.plan_sha256) == 64


def test_context_clamps_at_source_edges_without_moving_the_roi() -> None:
    plan = _plan(
        source_width=180,
        source_height=120,
        roi=PixelRect(x=0, y=0, width=100, height=64),
        context_pixels=32,
    )

    assert plan.crop == PixelRect(x=0, y=0, width=132, height=96)
    assert plan.output_roi == PixelRect(x=0, y=0, width=200, height=128)


@pytest.mark.parametrize(
    "roi",
    [
        PixelRect(x=0, y=0, width=31, height=64),
        PixelRect(x=0, y=0, width=64, height=1_025),
        PixelRect(x=3_900, y=2_900, width=200, height=100),
    ],
)
def test_rejects_unbounded_or_out_of_source_rois(roi: PixelRect) -> None:
    with pytest.raises(ValidationError, match="audition ROI"):
        _plan(roi=roi)


def test_rejects_duplicate_pixel_treatments_even_if_recipe_labels_differ() -> None:
    first = _candidate(1)
    duplicate = _candidate(2, model_id=first.model_id)
    duplicate = duplicate.model_copy(update={"treatment_sha256": first.treatment_sha256})

    with pytest.raises(ValidationError, match="distinct pixel treatments"):
        _plan(candidates=[first, duplicate])


def test_treatment_identity_ignores_a_domain_label_that_does_not_change_pixels() -> None:
    photo = resolve_recipe(
        model_id="lanczos",
        intent=UpscaleIntent.FAITHFUL,
        domain=RecipeDomain.PHOTO,
        parameters={},
    )
    document = resolve_recipe(
        model_id="lanczos",
        intent=UpscaleIntent.FAITHFUL,
        domain=RecipeDomain.DOCUMENT_TEXT,
        parameters={},
    )

    assert photo.recipe_hash != document.recipe_hash
    assert audition_treatment_sha256(photo) == audition_treatment_sha256(document)
    candidate = audition_candidate_from_recipe(candidate_id="candidate-1", label="A", recipe=photo)
    assert candidate.model_id == "lanczos"
    assert candidate.recipe_sha256 == photo.recipe_hash
    assert candidate.treatment_sha256 == audition_treatment_sha256(photo)

    restore = resolve_recipe(
        model_id="lanczos",
        intent=UpscaleIntent.RESTORE,
        domain=RecipeDomain.PHOTO,
        parameters={},
    )
    assert restore.recipe_hash != photo.recipe_hash
    assert audition_treatment_sha256(restore) == audition_treatment_sha256(photo)


def test_treatment_identity_includes_the_pixel_affecting_seed() -> None:
    recipe = resolve_recipe(
        model_id="lanczos",
        intent=UpscaleIntent.FAITHFUL,
        domain=RecipeDomain.PHOTO,
        parameters={},
    )

    assert audition_treatment_sha256(recipe, seed=41) != audition_treatment_sha256(
        recipe, seed=42
    )


def test_plan_digest_and_output_mapping_fail_closed() -> None:
    payload = _plan().model_dump(mode="json")
    payload["output_roi"]["x"] += 1
    with pytest.raises(ValidationError, match="does not map exactly"):
        AuditionRoiPlan.model_validate(payload)

    payload = _plan().model_dump(mode="json")
    payload["plan_sha256"] = "0" * 64
    with pytest.raises(ValidationError, match="does not match"):
        AuditionRoiPlan.model_validate(payload)


def test_output_cache_key_depends_on_recipe_engine_runtime_source_and_roi() -> None:
    plan = _plan()
    runtime = AuditionRuntimeIdentity(
        runtime_id="core-pillow",
        provider="cpu",
        device="cpu",
        dtype="uint8",
        fingerprint_sha256="f" * 64,
    )
    baseline = audition_cache_key(plan, "candidate-1", runtime)

    assert baseline != audition_cache_key(plan, "candidate-2", runtime)
    assert baseline != audition_cache_key(
        plan,
        "candidate-1",
        runtime.model_copy(update={"fingerprint_sha256": "e" * 64}),
    )
    assert baseline != audition_cache_key(_plan(source_sha256="b" * 64), "candidate-1", runtime)
    assert baseline != audition_cache_key(
        _plan(roi=PixelRect(x=401, y=300, width=512, height=256)),
        "candidate-1",
        runtime,
    )
    with pytest.raises(ValueError, match="unknown audition candidate"):
        audition_cache_key(plan, "candidate-4", runtime)


def test_prepares_an_oriented_alpha_crop_with_icc_only(tmp_path: Path) -> None:
    source = tmp_path / "oriented-alpha.png"
    raw = Image.new("RGBA", (60, 80), (12, 34, 56, 90))
    exif = Image.Exif()
    exif[274] = 6
    raw.save(source, exif=exif, icc_profile=b"test-icc-profile")
    metadata = inspect_image(source)
    plan = build_audition_roi_plan(
        source_sha256=metadata.sha256,
        source_width=metadata.display_width,
        source_height=metadata.display_height,
        scale=4,
        roi=PixelRect(x=20, y=14, width=32, height=32),
        context_pixels=16,
        candidates=[_candidate(1), _candidate(2)],
    )
    destination = (tmp_path / "private" / "crop.png").resolve()

    artifact = prepare_audition_crop(source, destination, plan)

    assert (artifact.width, artifact.height) == (64, 60)
    assert artifact.has_alpha is True
    assert artifact.orientation_applied is True
    assert artifact.metadata_policy == "icc-only-exif-stripped"
    assert artifact.crop_sha256 == sha256_file(destination)
    assert Path(artifact.source_roi_path).name == "source-roi.png"
    assert artifact.source_roi_sha256 == sha256_file(Path(artifact.source_roi_path))
    assert inspect_image(Path(artifact.source_roi_path)).width == 32
    assert inspect_image(Path(artifact.source_roi_path)).height == 32
    crop_metadata = inspect_image(destination)
    assert crop_metadata.exif_present is False
    assert crop_metadata.icc_profile_sha256 == metadata.icc_profile_sha256
    if hasattr(destination.stat(), "st_mode"):
        assert destination.stat().st_mode & 0o777 == 0o600


def test_crop_rejects_changed_source_and_existing_destination(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    Image.new("RGB", (80, 80), (10, 20, 30)).save(source)
    metadata = inspect_image(source)
    plan = build_audition_roi_plan(
        source_sha256=metadata.sha256,
        source_width=80,
        source_height=80,
        scale=2,
        roi=PixelRect(x=16, y=16, width=32, height=32),
        context_pixels=16,
        candidates=[_candidate(1), _candidate(2)],
    )
    destination = (tmp_path / "crop.png").resolve()
    destination.write_bytes(b"already here")
    with pytest.raises(FileExistsError):
        prepare_audition_crop(source, destination, plan)

    destination.unlink()
    Image.new("RGB", (80, 80), (40, 50, 60)).save(source)
    with pytest.raises(ValueError, match="SHA-256 changed"):
        prepare_audition_crop(source, destination, plan)
