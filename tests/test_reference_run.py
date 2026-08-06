from pathlib import Path

from PIL import Image, ImageDraw

from raster_upscale.runs.orchestrator import RunOrchestrator


def _make_pair(source_path: Path, reference_path: Path) -> None:
    reference = Image.new("RGB", (128, 80), (245, 245, 240))
    draw = ImageDraw.Draw(reference)
    draw.rectangle((8, 8, 58, 70), fill=(20, 20, 20))
    draw.ellipse((65, 12, 118, 68), fill=(190, 45, 55))
    reference.save(reference_path)
    reference.resize((64, 40), Image.Resampling.LANCZOS).save(source_path)


def test_run_with_reference_records_quality_metrics(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    reference = tmp_path / "reference.png"
    _make_pair(source, reference)

    record, run_directory = RunOrchestrator().run(
        model_id="lanczos",
        source_path=source,
        output_root=tmp_path / "runs",
        scale=2,
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        reference_path=reference,
    )

    assert record.quality_metrics["reference_psnr_db"] > 20
    assert record.quality_metrics["reference_mae_rgb"] >= 0
    assert (run_directory / record.artifacts["reference_normalized"]).is_file()
    assert (run_directory / record.artifacts["reference_difference_preview"]).is_file()
