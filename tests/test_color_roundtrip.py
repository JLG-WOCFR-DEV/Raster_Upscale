from __future__ import annotations

from pathlib import Path
from typing import Literal

import pytest
from PIL import Image

from raster_upscale.color.chart import ColorProfileName, load_color_chart, write_color_chart
from raster_upscale.color.compare import compare_color_engine_roundtrips
from raster_upscale.color.roundtrip import build_color_engine_roundtrip
from raster_upscale.color.schema import ColorEngineRoundtrip, ColorEngineRoundtripComparison
from raster_upscale.image.io import inspect_image, prepare_input
from raster_upscale.runs.orchestrator import RunExecutionError, RunOrchestrator


def _lanczos_roundtrip(
    work_directory: Path,
    *,
    profile_name: ColorProfileName = "srgb",
    bit_depth: Literal[8, 16] = 8,
    scale: int = 2,
) -> ColorEngineRoundtrip:
    work_directory.mkdir(parents=True, exist_ok=True)
    chart = write_color_chart(
        work_directory / f"chart-{profile_name}-{bit_depth}.png",
        profile_name=profile_name,
        bit_depth=bit_depth,
    )
    record, run_directory = RunOrchestrator().run(
        model_id="lanczos",
        source_path=chart.path,
        output_root=work_directory / "runs",
        scale=float(scale),
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=0,
        parameters={},
        generate_report=False,
    )
    assert record.output is not None
    normalized = record.input.get("normalized") if record.input else None
    normalized_bit_depth = (
        int(normalized["bit_depth"])
        if isinstance(normalized, dict) and normalized.get("bit_depth") is not None
        else None
    )
    return build_color_engine_roundtrip(
        work_directory=work_directory,
        chart=chart,
        output_path=run_directory / record.artifacts["output"],
        run_id=record.run_id,
        engine="lanczos",
        scale=scale,
        normalized_bit_depth=normalized_bit_depth,
        extra_artifacts={"run": str(run_directory / "run.json")},
    )


def test_lanczos_srgb_scale2_preserves_patch_interiors_and_icc(tmp_path: Path) -> None:
    report = _lanczos_roundtrip(tmp_path / "srgb8", profile_name="srgb", bit_depth=8, scale=2)

    assert report.qualification_status == "exploratory"
    assert report.calibration == "uncalibrated"
    assert report.engine == "lanczos"
    assert report.transport.icc_preserved is True
    assert report.transport.bit_depth_preserved is True
    assert report.transport.quantization_16_to_8 is False
    assert report.interior_delta_e_2000_mean == 0
    assert report.interior_delta_e_2000_max == 0
    assert report.interior_xyz_d50_mae == 0
    assert {patch.patch_id for patch in report.patches} == {
        "black",
        "white",
        "red",
        "green",
        "blue",
        "gray",
        "yellow",
        "cyan",
    }
    assert all(patch.delta_e_2000_max == 0 for patch in report.patches)
    output_meta = inspect_image(Path(report.artifacts["output"]))
    assert output_meta.bit_depth == 8
    assert output_meta.icc_profile_sha256 == report.transport.source_icc_sha256


def test_lanczos_display_p3_scale2_preserves_interiors(tmp_path: Path) -> None:
    report = _lanczos_roundtrip(tmp_path / "p3", profile_name="display-p3", bit_depth=8, scale=2)
    assert report.transport.icc_preserved is True
    assert report.interior_delta_e_2000_max == 0
    source = inspect_image(Path(report.artifacts["source"]))
    assert source.icc_profile_sha256 == report.transport.source_icc_sha256


def test_lanczos_adobe_rgb_scale2_preserves_interiors(tmp_path: Path) -> None:
    report = _lanczos_roundtrip(tmp_path / "adobe", profile_name="adobe-rgb", bit_depth=8, scale=2)
    assert report.transport.icc_preserved is True
    assert report.interior_delta_e_2000_max == 0


def test_prepare_input_and_lanczos_run_refuse_sixteen_bit_sources(tmp_path: Path) -> None:
    chart = write_color_chart(tmp_path / "sixteen.png", profile_name="srgb", bit_depth=16)
    with pytest.raises(ValueError, match="16-bit source pixels are not accepted"):
        prepare_input(chart.path, tmp_path / "normalized.png")
    gray = tmp_path / "gray16.tif"
    Image.new("I;16", (4, 3), 32768).save(gray)
    with pytest.raises(ValueError, match="16-bit source pixels are not accepted"):
        prepare_input(gray, tmp_path / "gray-normalized.png")
    with pytest.raises(RunExecutionError, match="16-bit source pixels are not accepted"):
        _lanczos_roundtrip(tmp_path / "srgb16", profile_name="srgb", bit_depth=16, scale=2)


def test_lanczos_scale1_patch_interiors_are_stable(tmp_path: Path) -> None:
    report = _lanczos_roundtrip(tmp_path / "srgb1", profile_name="srgb", bit_depth=8, scale=1)
    assert report.scale == 1
    assert report.interior_delta_e_2000_max == 0
    assert report.transport.icc_preserved is True


def test_generated_color_charts_are_hash_stable(tmp_path: Path) -> None:
    first = write_color_chart(tmp_path / "a.png", profile_name="srgb", bit_depth=8)
    second = write_color_chart(tmp_path / "b.png", profile_name="srgb", bit_depth=8)
    assert first.path.read_bytes() == second.path.read_bytes()
    assert first.icc_profile == second.icc_profile
    assert inspect_image(first.path).sha256 == inspect_image(second.path).sha256


def test_generated_sixteen_bit_color_charts_are_hash_stable(tmp_path: Path) -> None:
    first = write_color_chart(tmp_path / "a16.png", profile_name="srgb", bit_depth=16)
    second = write_color_chart(tmp_path / "b16.png", profile_name="srgb", bit_depth=16)
    assert first.path.read_bytes() == second.path.read_bytes()
    assert inspect_image(first.path).bit_depth == 16


def test_color_chart_sidecar_round_trips(tmp_path: Path) -> None:
    written = write_color_chart(tmp_path / "chart.png", profile_name="display-p3", bit_depth=8)
    loaded = load_color_chart(written.path)
    assert loaded.profile_name == "display-p3"
    assert loaded.bit_depth == 8
    assert loaded.patches == written.patches
    assert loaded.icc_profile == written.icc_profile


def test_existing_lanczos_run_can_be_rescored_from_sidecar(tmp_path: Path) -> None:
    first = _lanczos_roundtrip(tmp_path / "live", profile_name="srgb", bit_depth=8, scale=2)
    run_path = Path(first.artifacts["run"]).parent
    rescored = build_color_engine_roundtrip(
        work_directory=tmp_path / "rescored",
        chart=load_color_chart(Path(first.artifacts["source"])),
        output_path=Path(first.artifacts["output"]),
        run_id=first.run_id,
        engine="lanczos",
        scale=2,
        normalized_bit_depth=8,
    )
    assert Path(first.artifacts["run"]).is_file()
    assert run_path.is_dir()
    assert rescored.interior_delta_e_2000_max == 0
    assert rescored.transport.icc_preserved is True


def test_color_roundtrip_comparison_joins_shared_patches_without_ranking(
    tmp_path: Path,
) -> None:
    first = _lanczos_roundtrip(tmp_path / "left", profile_name="srgb", bit_depth=8, scale=2)
    second = _lanczos_roundtrip(tmp_path / "right", profile_name="srgb", bit_depth=8, scale=2)
    left = tmp_path / "left.json"
    right = tmp_path / "right.json"
    left.write_text(first.model_dump_json(), encoding="utf-8")
    right.write_text(second.model_dump_json(), encoding="utf-8")

    comparison = compare_color_engine_roundtrips(
        [("lanczos-a", left), ("lanczos-b", right)],
        output_path=tmp_path / "compare.json",
    )

    assert comparison.qualification_status == "exploratory"
    assert comparison.profile_name == "srgb"
    assert [item.label for item in comparison.candidates] == ["lanczos-a", "lanczos-b"]
    assert all(value == 0 for patch in comparison.patches for value in patch.delta_e_2000_mean)
    payload = comparison.model_dump(mode="json")
    assert "winner" not in payload
    assert "overall_score" not in payload


def test_color_roundtrip_comparison_refuses_divergent_charts(tmp_path: Path) -> None:
    srgb = _lanczos_roundtrip(tmp_path / "srgb", profile_name="srgb", bit_depth=8, scale=2)
    p3 = _lanczos_roundtrip(tmp_path / "p3", profile_name="display-p3", bit_depth=8, scale=2)
    left = tmp_path / "srgb.json"
    right = tmp_path / "p3.json"
    left.write_text(srgb.model_dump_json(), encoding="utf-8")
    right.write_text(p3.model_dump_json(), encoding="utf-8")
    with pytest.raises(ValueError, match="profile"):
        compare_color_engine_roundtrips([("srgb", left), ("p3", right)])


def test_future_roundtrip_version_fails_closed() -> None:
    with pytest.raises(ValueError, match="newer than supported"):
        ColorEngineRoundtrip.model_validate({"schema_version": 999})
    with pytest.raises(ValueError, match="newer than supported"):
        ColorEngineRoundtripComparison.model_validate({"schema_version": 999})
