from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from raster_upscale.audition import (
    AuditionExecutionCandidate,
    AuditionResult,
    AuditionRunner,
    PixelRect,
)
from raster_upscale.image.io import sha256_file
from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted
from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent


def _source(path: Path) -> Path:
    image = Image.new("RGBA", (96, 80), (18, 24, 30, 210))
    draw = ImageDraw.Draw(image)
    draw.rectangle((12, 10, 70, 60), fill=(220, 90, 30, 150))
    draw.line((0, 79, 95, 0), fill=(245, 235, 215, 255), width=3)
    image.save(path, icc_profile=b"audition-test-icc")
    return path


def _lanczos_candidates() -> list[AuditionExecutionCandidate]:
    return [
        AuditionExecutionCandidate(
            candidate_id="candidate-1",
            label="A",
            model_id="lanczos",
            intent=UpscaleIntent.FAITHFUL,
            domain=RecipeDomain.PHOTO,
            device="cpu",
            dtype="uint8",
            parameters={"reducing_gap": 3.0},
        ),
        AuditionExecutionCandidate(
            candidate_id="candidate-2",
            label="B",
            model_id="lanczos",
            intent=UpscaleIntent.FAITHFUL,
            domain=RecipeDomain.PHOTO,
            device="cpu",
            dtype="uint8",
            parameters={"reducing_gap": 3.0, "sharpening": 0.65},
        ),
    ]


def _run(tmp_path: Path) -> AuditionResult:
    return AuditionRunner().run(
        source=_source(tmp_path / "source.png"),
        cache_root=tmp_path / "cache",
        scale=2,
        roi=PixelRect(x=16, y=12, width=48, height=40),
        candidates=_lanczos_candidates(),
        context_pixels=16,
        operation_id="audition-test",
    )


def test_runs_two_distinct_local_treatments_and_reuses_verified_outputs(
    tmp_path: Path,
) -> None:
    first = _run(tmp_path)

    assert first.status == "succeeded"
    assert first.crop_cache_hit is False
    assert [item.status for item in first.candidates] == ["succeeded", "succeeded"]
    assert [item.cache_hit for item in first.candidates] == [False, False]
    assert len({item.treatment_sha256 for item in first.candidates}) == 2
    assert all(
        item.runtime and item.runtime.runtime_id == "pillow-lanczos" for item in first.candidates
    )
    for item in first.candidates:
        output = Path(item.output_path or "")
        assert output.is_file()
        assert item.output_sha256 == sha256_file(output)
        with Image.open(output) as image:
            assert image.size == (96, 80)
            assert image.mode == "RGBA"
            assert image.info["icc_profile"] == b"audition-test-icc"
        run_record = json.loads((Path(item.run_directory or "") / "run.json").read_text())
        assert run_record["context"]["audition_plan_sha256"] == first.plan.plan_sha256
        assert run_record["context"]["audition_crop_sha256"] == first.crop.crop_sha256
    assert first.candidates[0].output_sha256 != first.candidates[1].output_sha256

    second = AuditionRunner().run(
        source=tmp_path / "source.png",
        cache_root=tmp_path / "cache",
        scale=2,
        roi=PixelRect(x=16, y=12, width=48, height=40),
        candidates=_lanczos_candidates(),
        context_pixels=16,
    )

    assert second.plan.plan_sha256 == first.plan.plan_sha256
    assert second.crop_cache_hit is True
    assert [item.cache_hit for item in second.candidates] == [True, True]
    stored = AuditionResult.model_validate_json(
        (Path(second.audition_directory) / "audition.json").read_text()
    )
    assert stored.status == "succeeded"


def test_preserves_a_success_when_an_unavailable_candidate_fails(tmp_path: Path) -> None:
    source = _source(tmp_path / "source.png")
    candidates = [
        _lanczos_candidates()[0],
        AuditionExecutionCandidate(
            candidate_id="candidate-2",
            label="B",
            model_id="osediff",
            intent=UpscaleIntent.CREATIVE_EXPERIMENTAL,
            domain=RecipeDomain.PHOTO,
            device="cuda",
            dtype="fp16",
            parameters={"color_fix": "wavelet"},
        ),
    ]

    result = AuditionRunner().run(
        source=source,
        cache_root=tmp_path / "cache",
        scale=4,
        roi=PixelRect(x=24, y=16, width=40, height=40),
        candidates=candidates,
        context_pixels=16,
    )

    assert result.status == "partial"
    assert result.candidates[0].status == "succeeded"
    assert result.candidates[0].output_path is not None
    assert result.candidates[1].status == "failed"
    assert result.candidates[1].output_path is None
    assert result.candidates[1].error
    assert "unavailable" in result.candidates[1].error.lower()


def test_invalidates_a_tampered_cached_output_and_recalculates(tmp_path: Path) -> None:
    first = _run(tmp_path)
    output = Path(first.candidates[0].output_path or "")
    output.write_bytes(output.read_bytes() + b"tampered")

    second = AuditionRunner().run(
        source=tmp_path / "source.png",
        cache_root=tmp_path / "cache",
        scale=2,
        roi=PixelRect(x=16, y=12, width=48, height=40),
        candidates=_lanczos_candidates(),
        context_pixels=16,
    )

    assert second.status == "succeeded"
    assert second.candidates[0].cache_hit is False
    assert second.candidates[0].output_sha256 == sha256_file(
        Path(second.candidates[0].output_path or "")
    )
    assert second.candidates[1].cache_hit is True


def test_invalidates_a_tampered_source_roi_preview(tmp_path: Path) -> None:
    first = _run(tmp_path)
    source_roi = Path(first.crop.source_roi_path)
    source_roi.write_bytes(source_roi.read_bytes() + b"tampered")

    second = AuditionRunner().run(
        source=tmp_path / "source.png",
        cache_root=tmp_path / "cache",
        scale=2,
        roi=PixelRect(x=16, y=12, width=48, height=40),
        candidates=_lanczos_candidates(),
        context_pixels=16,
    )

    assert second.crop_cache_hit is False
    assert second.crop.source_roi_sha256 == sha256_file(Path(second.crop.source_roi_path))
    with Image.open(second.crop.source_roi_path) as image:
        assert image.size == (48, 40)
        assert image.info["icc_profile"] == b"audition-test-icc"


def test_cancellation_before_planning_does_not_create_a_cache(tmp_path: Path) -> None:
    token = CancellationToken()
    token.cancel("user cancelled audition")
    cache = tmp_path / "cache"

    with pytest.raises(JobInterrupted, match="user cancelled audition"):
        AuditionRunner().run(
            source=_source(tmp_path / "source.png"),
            cache_root=cache,
            scale=2,
            roi=PixelRect(x=16, y=12, width=48, height=40),
            candidates=_lanczos_candidates(),
            cancellation=token,
        )

    assert not cache.exists()


def test_prunes_only_verified_old_auditions_outside_the_active_workspace(
    tmp_path: Path,
) -> None:
    source = _source(tmp_path / "source.png")
    runner = AuditionRunner(max_cache_entries=1)
    first = runner.run(
        source=source,
        cache_root=tmp_path / "cache",
        scale=2,
        roi=PixelRect(x=8, y=8, width=40, height=32),
        candidates=_lanczos_candidates(),
        context_pixels=16,
    )
    second = runner.run(
        source=source,
        cache_root=tmp_path / "cache",
        scale=2,
        roi=PixelRect(x=16, y=12, width=48, height=40),
        candidates=_lanczos_candidates(),
        context_pixels=16,
    )

    assert not Path(first.audition_directory).exists()
    assert Path(second.audition_directory).is_dir()
