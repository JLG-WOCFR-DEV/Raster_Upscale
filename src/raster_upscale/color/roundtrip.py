from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from raster_upscale.color.chart import (
    PATCH_MARGIN,
    ColorChart,
    crop_profiled_rgb,
    write_interior_mosaic,
    write_nearest_reference,
)
from raster_upscale.color.evaluation import evaluate_color_reference
from raster_upscale.color.schema import (
    ColorEngineRoundtrip,
    ColorPatchObservation,
    ColorTransportObservation,
)
from raster_upscale.image.io import inspect_image
from raster_upscale.storage import write_json_atomic


def build_color_engine_roundtrip(
    *,
    work_directory: Path,
    chart: ColorChart,
    output_path: Path,
    run_id: str,
    engine: str,
    scale: int,
    normalized_bit_depth: int | None,
    extra_artifacts: dict[str, str] | None = None,
) -> ColorEngineRoundtrip:
    if scale < 1:
        raise ValueError("color roundtrip scale must be a positive integer")
    work_directory.mkdir(parents=True, exist_ok=True)
    reference_path = write_nearest_reference(
        work_directory / f"reference-{chart.profile_name}-s{scale}.png",
        chart,
        scale=scale,
        bit_depth=8,
    )
    interiors = work_directory / "interiors"
    interiors.mkdir(exist_ok=True)
    output_mosaic = write_interior_mosaic(
        output_path,
        interiors / "output-mosaic.png",
        chart.patches,
        scale=scale,
    )
    reference_mosaic = write_interior_mosaic(
        reference_path,
        interiors / "reference-mosaic.png",
        chart.patches,
        scale=scale,
    )
    mosaic = evaluate_color_reference(output_mosaic, reference_mosaic)
    patches = [
        _observe_patch(chart, output_path, reference_path, interiors, scale, index)
        for index in range(len(chart.patches))
    ]
    source_meta = inspect_image(chart.path)
    output_meta = inspect_image(output_path)
    source_depth = _require_depth(source_meta.bit_depth, "source")
    output_depth = _require_depth(output_meta.bit_depth, "output")
    source_icc = source_meta.icc_profile_sha256
    output_icc = output_meta.icc_profile_sha256
    if source_icc is None:
        raise ValueError("color roundtrip source lost its ICC profile")
    report = ColorEngineRoundtrip(
        created_at=datetime.now(UTC),
        engine=engine,
        run_id=run_id,
        profile_name=chart.profile_name,
        source_bit_depth=source_depth,
        scale=scale,
        transport=ColorTransportObservation(
            source_bit_depth=source_depth,
            normalized_bit_depth=normalized_bit_depth,
            output_bit_depth=output_depth,
            source_icc_sha256=source_icc,
            output_icc_sha256=output_icc,
            icc_preserved=output_icc == source_icc,
            bit_depth_preserved=source_depth == output_depth,
            quantization_16_to_8=source_depth == 16 and output_depth == 8,
        ),
        interior_delta_e_2000_mean=mosaic.metrics.delta_e_2000_mean,
        interior_delta_e_2000_max=mosaic.metrics.delta_e_2000_max,
        interior_xyz_d50_mae=mosaic.metrics.xyz_d50_mae,
        patches=patches,
        artifacts={
            "source": str(chart.path),
            "output": str(output_path),
            "reference": str(reference_path),
            "output_interior_mosaic": str(output_mosaic),
            "reference_interior_mosaic": str(reference_mosaic),
            **(extra_artifacts or {}),
        },
        limitations=[
            "Patch interiors exclude a margin so resample kernels at patch edges are not scored.",
            "The reference is a nearest-neighbor reconstruction of the same encoded patch "
            "colors, not a photograph or a scene-linear render.",
            "The engine resizes encoded RGB; this is not a scene-linear colour pipeline.",
            "16-bit sources are refused on the execution path; compare them with the "
            "color-reference protocol instead of running an engine.",
            "Delta-E remains uncalibrated. No 16-bit delivery or --color option is enabled.",
            "Only the adapter that produced the supplied output is measured.",
        ],
    )
    write_json_atomic(work_directory / "color-engine-roundtrip.json", report.model_dump(mode="json"))
    return report


def _observe_patch(
    chart: ColorChart,
    output_path: Path,
    reference_path: Path,
    interiors: Path,
    scale: int,
    index: int,
) -> ColorPatchObservation:
    patch = chart.patches[index]
    interior = patch.scaled(scale).interior(PATCH_MARGIN * scale)
    output_crop = crop_profiled_rgb(
        output_path,
        interiors / f"{patch.patch_id}-output.png",
        interior,
    )
    reference_crop = crop_profiled_rgb(
        reference_path,
        interiors / f"{patch.patch_id}-reference.png",
        interior,
    )
    evaluation = evaluate_color_reference(output_crop, reference_crop)
    return ColorPatchObservation(
        patch_id=patch.patch_id,
        encoded_rgb=patch.encoded_rgb,
        x=interior.x,
        y=interior.y,
        width=interior.width,
        height=interior.height,
        delta_e_2000_mean=evaluation.metrics.delta_e_2000_mean,
        delta_e_2000_max=evaluation.metrics.delta_e_2000_max,
        xyz_d50_mae=evaluation.metrics.xyz_d50_mae,
    )


def _require_depth(value: int | None, role: str) -> Literal[8, 16]:
    if value == 8:
        return 8
    if value == 16:
        return 16
    raise ValueError(f"color roundtrip {role} bit depth must be 8 or 16, got {value!r}")
