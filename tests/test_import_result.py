from pathlib import Path

from PIL import Image

from raster_upscale.runs.importer import ExternalResultImporter


def test_external_result_is_imported_into_common_run_format(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    result = tmp_path / "result.png"
    reference = tmp_path / "reference.png"
    Image.new("RGB", (16, 12), (20, 30, 40)).save(source)
    Image.new("RGB", (64, 48), (20, 30, 40)).save(result)
    Image.new("RGB", (64, 48), (20, 30, 40)).save(reference)

    record, run_directory = ExternalResultImporter().import_result(
        source_path=source,
        result_path=result,
        output_root=tmp_path / "imports",
        label="External fixture",
        reference_path=reference,
        application="fixture-app",
        application_version="1.0",
        model_name="fixture-model",
    )

    assert record.context["external_application"] == "fixture-app"
    assert record.quality_metrics["reference_mse_rgb"] == 0
    assert record.quality_metrics["reference_psnr_db"] == 120
    assert (run_directory / "run.json").is_file()
    assert (run_directory / "report.html").is_file()
