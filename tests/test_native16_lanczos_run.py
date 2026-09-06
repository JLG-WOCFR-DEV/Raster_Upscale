from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from raster_upscale.contracts.precision import (
    PixelEncoding,
    PrecisionPath,
    historical_run_pixel_encoding,
)
from raster_upscale.deliveries.schema import DeliverySetRequest
from raster_upscale.deliveries.service import build_delivery_plan, execute_delivery_plan
from raster_upscale.image.native import MAX_NATIVE_PIXELS
from raster_upscale.image.png16 import read_png16, write_png16
from raster_upscale.image.tiff16 import read_tiff16
from raster_upscale.planning import build_run_plan
from raster_upscale.runs.orchestrator import RunExecutionError, RunOrchestrator
from raster_upscale.runs.schema import RunStatus


def _rgb16(path: Path, width: int = 8, height: int = 6) -> Path:
    pixels = np.zeros((height, width, 3), dtype=np.uint16)
    pixels[..., 0] = 257
    pixels[..., 1] = 32768
    pixels[..., 2] = 65534
    write_png16(path, pixels)
    return path


def test_lanczos_native16_run_publishes_verified_png_and_tiff_masters(tmp_path: Path) -> None:
    source = _rgb16(tmp_path / "source.png")
    before = source.read_bytes()
    record, run_directory = RunOrchestrator().run(
        model_id="lanczos",
        source_path=source,
        output_root=tmp_path / "runs",
        scale=2,
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=0,
        parameters={},
        generate_report=False,
    )
    assert record.status is RunStatus.SUCCEEDED
    assert record.schema_version == 7
    assert record.pixel_precision is not None
    assert record.pixel_precision.path is PrecisionPath.LANCZOS_NATIVE16
    assert record.pixel_precision.source_encoding is PixelEncoding.UINT16
    assert record.output is not None
    assert record.output["bit_depth"] == 16
    assert record.output["width"] == 16
    assert record.output["height"] == 12
    assert record.request.actual_dtype == "uint8"
    output_png = run_directory / record.artifacts["output"]
    output_tiff = run_directory / record.artifacts["output_tiff"]
    native_png = read_png16(output_png)
    native_tiff = read_tiff16(output_tiff)
    assert native_png.pixels.shape == (12, 16, 3)
    assert native_png.pixels.dtype == np.uint16
    assert np.array_equal(native_png.pixels, native_tiff.pixels)
    assert int(native_png.pixels.min()) >= 0
    assert source.read_bytes() == before
    stored = json.loads((run_directory / "run.json").read_text(encoding="utf-8"))
    assert historical_run_pixel_encoding(stored) is PixelEncoding.UINT16
    assert stored["runtime_cache"]["status"] == "disabled"


def test_lanczos_native16_refuses_grayscale_and_workers(tmp_path: Path) -> None:
    gray = np.full((4, 6, 1), 40000, dtype=np.uint16)
    source = tmp_path / "gray.png"
    write_png16(source, gray)
    with pytest.raises(RunExecutionError, match="RGB/RGBA only"):
        RunOrchestrator().run(
            model_id="lanczos",
            source_path=source,
            output_root=tmp_path / "runs-gray",
            scale=2,
            target_width=None,
            target_height=None,
            device="cpu",
            dtype="uint8",
            seed=0,
            parameters={},
            generate_report=False,
        )
    rgb = _rgb16(tmp_path / "worker.png")
    plan = build_run_plan(
        model_id="mflux-seedvr2-3b",
        source_path=rgb,
        output_root=tmp_path / "runs-worker",
        scale=2.0,
        target_width=None,
        target_height=None,
        device="mlx",
        dtype="fp16",
        seed=0,
        parameters={},
        model_path=None,
        reference_path=None,
    )
    assert plan.can_execute is False
    assert any(
        check.code == "input.bit_depth" and check.status == "failed" for check in plan.checks
    )


def test_lanczos_native16_refuses_geometry_beyond_native_limit(tmp_path: Path) -> None:
    source = _rgb16(tmp_path / "small.png")
    side = int(MAX_NATIVE_PIXELS**0.5) + 1
    with pytest.raises(RunExecutionError, match="16,777,216"):
        RunOrchestrator().run(
            model_id="lanczos",
            source_path=source,
            output_root=tmp_path / "runs-limit",
            scale=None,
            target_width=side,
            target_height=side,
            device="cpu",
            dtype="uint8",
            seed=0,
            parameters={},
            generate_report=False,
        )


def test_native16_deliveries_admit_png_tiff_and_refuse_jpeg(tmp_path: Path) -> None:
    source = _rgb16(tmp_path / "source.png")
    record, run_directory = RunOrchestrator().run(
        model_id="lanczos",
        source_path=source,
        output_root=tmp_path / "runs",
        scale=2,
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=0,
        parameters={},
        generate_report=False,
    )
    run = run_directory / "run.json"
    with pytest.raises(ValidationError, match="PNG and TIFF only"):
        DeliverySetRequest.model_validate(
            {
                "schema_version": 2,
                "source_run": str(run),
                "output_directory": str(tmp_path / "jpeg"),
                "targets": [{"id": "web", "format": "jpeg", "bit_depth": 16}],
            }
        )
    with pytest.raises(ValidationError, match="schema_version 2"):
        DeliverySetRequest.model_validate(
            {
                "source_run": str(run),
                "output_directory": str(tmp_path / "v1"),
                "targets": [{"id": "master", "format": "png", "bit_depth": 16}],
            }
        )
    eight_bit = DeliverySetRequest.model_validate(
        {
            "source_run": str(run),
            "output_directory": str(tmp_path / "eight"),
            "targets": [{"id": "web", "format": "png", "bit_depth": 8}],
        }
    )
    with pytest.raises(ValueError, match="silent conversion"):
        build_delivery_plan(eight_bit)
    request = DeliverySetRequest.model_validate(
        {
            "schema_version": 2,
            "source_run": str(run),
            "output_directory": str(tmp_path / "deliveries"),
            "targets": [
                {"id": "master", "format": "png", "bit_depth": 16, "name_template": "{name}-16"},
                {
                    "id": "archive",
                    "format": "tiff",
                    "bit_depth": 16,
                    "name_template": "{name}-16",
                    "geometry": {
                        "mode": "dimensions",
                        "width": 8,
                        "height": 6,
                    },
                },
            ],
        }
    )
    plan = build_delivery_plan(request)
    assert plan.schema_version == 2
    assert plan.intent.master.bit_depth == 16
    assert plan.intent.resampler == "native16-planar-lanczos-v1"
    result, _directory = execute_delivery_plan(request, expected_plan_hash=plan.plan_hash)
    assert result.status == "succeeded", [item.error for item in result.items]
    png = Path(result.items[0].delivery.path)  # type: ignore[union-attr]
    tiff = Path(result.items[1].delivery.path)  # type: ignore[union-attr]
    assert read_png16(png).pixels.dtype == np.uint16
    assert read_tiff16(tiff).pixels.shape == (6, 8, 3)
    assert record.output is not None


def test_native16_megapixel_smoke_records_time_and_rss(tmp_path: Path) -> None:
    source = _rgb16(tmp_path / "mega.png", width=1024, height=1024)
    record, run_directory = RunOrchestrator().run(
        model_id="lanczos",
        source_path=source,
        output_root=tmp_path / "runs",
        scale=1,
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=0,
        parameters={},
        generate_report=False,
    )
    assert record.status is RunStatus.SUCCEEDED
    assert record.timings is not None
    assert record.timings.total_seconds > 0
    assert record.memory.rss_peak_mb is not None and record.memory.rss_peak_mb > 0
    native = read_png16(run_directory / record.artifacts["output"])
    assert native.pixels.shape == (1024, 1024, 3)
    assert native.pixels.dtype == np.uint16


def test_single_item_lanczos_native16_batch_delivers_verified_png16(tmp_path: Path) -> None:
    from raster_upscale.batch.delivery import resolve_delivery_spec
    from raster_upscale.batch.geometry import build_geometry_request
    from raster_upscale.batch.runner import BatchRunner
    from raster_upscale.batch.schema import BatchItemStatus, DeliveryFormat
    from raster_upscale.conflicts import ConflictPolicy
    from raster_upscale.jobs.fingerprint import build_job_fingerprint
    from raster_upscale.planning import build_batch_plan
    from raster_upscale.recipes.repository import resolve_recipe
    from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent

    source = _rgb16(tmp_path / "source.png")
    before = source.read_bytes()
    plan = build_batch_plan(
        input_specifications=[str(source)],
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
        seed=0,
        parameters={},
        model_path=None,
        preserve_tree=False,
        name_suffix="-upscaled",
        conflict_policy=ConflictPolicy.FAIL,
        continue_on_error=False,
        delivery_spec=resolve_delivery_spec(
            output_format=DeliveryFormat.PNG,
            quality=None,
            bit_depth=16,
        ),
        recipe=resolve_recipe(
            model_id="lanczos",
            intent=UpscaleIntent.RESTORE,
            domain=RecipeDomain.PHOTO,
            parameters={},
        ),
    )
    assert plan.can_execute is True
    record, batch_directory = BatchRunner().run(
        plan=plan,
        job_fingerprint=build_job_fingerprint(plan),
    )
    assert record.delivery_spec.bit_depth == 16
    assert record.items[0].status is BatchItemStatus.SUCCEEDED
    delivered = Path(record.items[0].delivery.path)  # type: ignore[union-attr]
    native = read_png16(delivered)
    assert native.pixels.dtype == np.uint16
    assert native.pixels.shape == (12, 16, 3)
    assert source.read_bytes() == before
    run = json.loads(
        (batch_directory / record.items[0].run_directory / "run.json").read_text(encoding="utf-8")
    )
    assert run["schema_version"] == 7
    assert run["pixel_precision"]["path"] == "lanczos-native16"
