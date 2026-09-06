from __future__ import annotations

from pathlib import Path

import yaml
from PIL import Image

from raster_upscale.batch.delivery import resolve_delivery_spec
from raster_upscale.batch.geometry import build_geometry_request
from raster_upscale.batch.schema import DeliveryFormat
from raster_upscale.benchmark.runner import BenchmarkRunner
from raster_upscale.color.chart import write_color_chart
from raster_upscale.conflicts import ConflictPolicy
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.planning import (
    build_batch_plan,
    build_benchmark_plan,
    build_campaign_judge_plan,
    build_campaign_plan,
    build_judge_plan,
    build_run_plan,
)
from raster_upscale.recipes.repository import resolve_recipe
from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent


def test_run_plan_is_deterministic_and_reports_configuration_failures(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    Image.new("RGB", (10, 8), (1, 2, 3)).save(source)
    arguments = {
        "model_id": "lanczos",
        "source_path": source,
        "output_root": tmp_path / "runs",
        "scale": 2.0,
        "target_width": None,
        "target_height": None,
        "device": "cpu",
        "dtype": "uint8",
        "seed": 42,
        "parameters": {"reducing_gap": 3.0},
        "model_path": None,
        "reference_path": None,
    }

    first = build_run_plan(**arguments)
    second = build_run_plan(**arguments)

    assert first.plan_hash == second.plan_hash
    assert first.can_execute is True
    assert first.intent["input"]["sha256"]
    assert not (tmp_path / "runs").exists()

    invalid = build_run_plan(**{**arguments, "dtype": "fp16"})
    assert invalid.can_execute is False
    assert any(
        check.code == "runtime.dtype" and check.status == "failed"
        for check in invalid.checks
    )

    invalid_pair = build_run_plan(
        **{
            **arguments,
            "model_id": "realplksr-spandrel",
                "device": "mps",
                "dtype": "bf16",
                "parameters": {},
            }
    )
    assert any(
        check.code == "runtime.dtype" and check.status == "failed"
        for check in invalid_pair.checks
    )


def test_run_plan_refuses_implicit_multi_asset_downloads(
    tmp_path: Path,
    monkeypatch,
) -> None:
    source = tmp_path / "source.png"
    Image.new("RGB", (10, 8), (1, 2, 3)).save(source)
    monkeypatch.setenv("RASTER_UPSCALE_MODEL_DIR", str(tmp_path / "empty-cache"))

    plan = build_run_plan(
        model_id="mflux-seedvr2-3b",
        source_path=source,
        output_root=tmp_path / "runs",
        scale=2.0,
        target_width=None,
        target_height=None,
        device="mlx",
        dtype="fp16",
        seed=42,
        parameters={},
        model_path=None,
        reference_path=None,
    )

    asset_check = next(check for check in plan.checks if check.code == "model.asset")
    assert asset_check.status == "failed"
    assert "models install-asset" in asset_check.detail


def test_benchmark_plan_validates_selection_integrity_and_collisions(tmp_path: Path) -> None:
    _, manifest_path = generate_smoke_corpus(
        tmp_path / "corpus", seed=9, cases_per_family=1
    )
    output_file = tmp_path / "occupied"
    output_file.write_text("collision", encoding="utf-8")

    plan = build_benchmark_plan(
        corpus_manifest=manifest_path,
        model_id="lanczos",
        output_root=output_file,
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        model_path=None,
        families=None,
        case_ids=["missing-case"],
        limit=None,
        continue_on_error=True,
    )

    assert plan.can_execute is False
    failed = {check.code for check in plan.checks if check.status == "failed"}
    assert {"corpus.selection", "output.collision"} <= failed


def test_campaign_plan_composes_benchmarks_and_validates_judges(
    tmp_path: Path,
    monkeypatch,
) -> None:
    _, manifest_path = generate_smoke_corpus(
        tmp_path / "corpus-campaign", seed=10, cases_per_family=1
    )
    campaign_path = tmp_path / "campaign.yaml"
    campaign_path.write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "id": "preflight-campaign",
                "title": "Preflight",
                "corpus": str(manifest_path),
                "judges": ["lpips"],
                "benchmarks": [
                    {
                        "id": "baseline",
                        "model": "lanczos",
                        "device": "cpu",
                        "dtype": "uint8",
                        "output_root": str(tmp_path / "benchmarks"),
                        "limit": 1,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    without_judges = build_campaign_plan(
        campaign_path, only=None, skip_judges=True, fail_fast=False
    )
    assert without_judges.can_execute is True
    assert set(without_judges.intent["benchmark_plans"]) == {"baseline"}

    monkeypatch.setattr(
        "raster_upscale.planning.preflight.probe_judge_readiness",
        lambda: {
            "judges": {"lpips": {"ready": False, "detail": "metrics extra missing"}}
        },
    )
    with_judges = build_campaign_plan(
        campaign_path, only=None, skip_judges=False, fail_fast=False
    )
    assert with_judges.can_execute is False
    assert any(
        check.code == "judge.lpips" and check.status == "failed"
        for check in with_judges.checks
    )


def test_judge_plans_pin_exact_sessions_and_protocols(
    tmp_path: Path,
    monkeypatch,
) -> None:
    _, corpus_path = generate_smoke_corpus(
        tmp_path / "judge-corpus", seed=11, cases_per_family=1
    )
    _, session = BenchmarkRunner().run(
        corpus_manifest=corpus_path,
        model_id="lanczos",
        output_root=tmp_path / "judge-benchmarks",
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        limit=1,
    )
    monkeypatch.setattr(
        "raster_upscale.planning.preflight.probe_judge_readiness",
        lambda: {"judges": {"lpips": {"ready": True, "detail": "fixture"}}},
    )

    direct = build_judge_plan(
        session_directories=[session],
        output_root=tmp_path / "judge-output",
        judges=["lpips", "summary"],
    )
    assert direct.can_execute is True
    assert direct.intent["sessions"][0]["session_id"]
    assert direct.intent["protocol_versions"]["job_journal"] == 1
    assert not (tmp_path / "judge-output").exists()

    campaign_path = tmp_path / "judge-campaign.yaml"
    campaign_path.write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "id": "judge-campaign",
                "title": "Judge campaign",
                "corpus": str(corpus_path),
                "judges": ["lpips"],
                "evaluation_output": str(tmp_path / "campaign-evaluation"),
                "benchmarks": [
                    {
                        "id": "baseline",
                        "model": "lanczos",
                        "output_root": str(session.parent),
                        "session_path": str(session),
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    campaign = build_campaign_judge_plan(campaign_path, judges=None)
    assert campaign.can_execute is True
    assert campaign.intent["session_map"] == {"baseline": str(session)}
    assert campaign.intent["judges"] == ["lpips", "matrix_slice", "summary"]


def test_run_plan_admits_sixteen_bit_lanczos_source(tmp_path: Path) -> None:
    source = write_color_chart(
        tmp_path / "sixteen.png",
        profile_name="srgb",
        bit_depth=16,
    ).path
    plan = build_run_plan(
        model_id="lanczos",
        source_path=source,
        output_root=tmp_path / "runs",
        scale=2.0,
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=0,
        parameters={},
        model_path=None,
        reference_path=None,
    )
    assert plan.can_execute is True
    assert any(
        check.code == "input.bit_depth" and check.status == "passed" for check in plan.checks
    )


def test_batch_plan_refuses_sixteen_bit_source(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    write_color_chart(inputs / "sixteen.png", profile_name="srgb", bit_depth=16)
    plan = build_batch_plan(
        input_specifications=[str(inputs)],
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
    assert plan.can_execute is False
    assert any(
        check.code == "input.bit_depth" and check.status == "failed" for check in plan.checks
    )


def _lanczos_batch_plan_args(
    tmp_path: Path,
    source: Path,
    *,
    bit_depth: int,
    output_format: DeliveryFormat = DeliveryFormat.PNG,
) -> dict[str, object]:
    return {
        "input_specifications": [str(source)],
        "model_id": "lanczos",
        "output_root": tmp_path / "batch-runs",
        "output_directory": tmp_path / "outputs",
        "geometry_request": build_geometry_request(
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
        "device": "cpu",
        "dtype": "uint8",
        "seed": 0,
        "parameters": {},
        "model_path": None,
        "preserve_tree": False,
        "name_suffix": "-upscaled",
        "conflict_policy": ConflictPolicy.FAIL,
        "continue_on_error": True,
        "delivery_spec": resolve_delivery_spec(
            output_format=output_format,
            quality=None,
            bit_depth=bit_depth,
        ),
        "recipe": resolve_recipe(
            model_id="lanczos",
            intent=UpscaleIntent.RESTORE,
            domain=RecipeDomain.PHOTO,
            parameters={},
        ),
    }


def test_batch_plan_admits_single_lanczos_native16_png(tmp_path: Path) -> None:
    source = tmp_path / "sixteen.png"
    write_color_chart(source, profile_name="srgb", bit_depth=16)
    plan = build_batch_plan(**_lanczos_batch_plan_args(tmp_path, source, bit_depth=16))
    assert plan.can_execute is True
    assert any(
        check.code == "input.bit_depth"
        and check.status == "passed"
        and check.data.get("limit") == 16
        for check in plan.checks
    )
    assert plan.intent["delivery"]["bit_depth"] == 16
    assert plan.intent["inputs"][0]["source_bit_depth"] == 16
    assert plan.intent["inputs"][0]["source_icc_profile_sha256"]


def test_batch_plan_refuses_native16_for_a_directory_of_sixteen_bit_sources(
    tmp_path: Path,
) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    write_color_chart(inputs / "one.png", profile_name="srgb", bit_depth=16)
    write_color_chart(inputs / "two.png", profile_name="srgb", bit_depth=16)
    plan = build_batch_plan(
        **{
            **_lanczos_batch_plan_args(tmp_path, inputs, bit_depth=16),
            "input_specifications": [str(inputs)],
        }
    )
    assert plan.can_execute is False
    assert any(
        check.code == "input.bit_depth" and check.status == "failed" for check in plan.checks
    )
    assert any(
        check.code == "delivery.bit_depth" and check.status == "failed" for check in plan.checks
    )
