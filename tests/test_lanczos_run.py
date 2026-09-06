import json
from pathlib import Path

from PIL import Image, ImageDraw

from raster_upscale.runs.orchestrator import RunOrchestrator
from raster_upscale.runs.schema import RunStatus


def _create_source(path: Path) -> None:
    image = Image.new("RGBA", (64, 40), (245, 245, 240, 255))
    draw = ImageDraw.Draw(image)
    draw.rectangle((4, 4, 28, 35), fill=(20, 20, 20, 255))
    draw.ellipse((32, 6, 59, 33), fill=(190, 45, 55, 210))
    image.save(path)


def test_lanczos_run_is_self_contained(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    _create_source(source)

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
        parameters={"reducing_gap": 3.0},
        generate_report=True,
    )

    assert record.status is RunStatus.SUCCEEDED
    assert record.geometry is not None
    assert record.geometry.target_width == 128
    assert record.geometry.target_height == 80
    assert (run_directory / "run.json").is_file()
    assert (run_directory / "model-manifest.yaml").is_file()
    assert (run_directory / record.artifacts["input_normalized"]).is_file()
    assert (run_directory / record.artifacts["output"]).is_file()
    assert (run_directory / record.artifacts["report"]).is_file()

    stored = json.loads((run_directory / "run.json").read_text(encoding="utf-8"))
    assert all("\\" not in relative for relative in stored["artifacts"].values())
    assert stored["status"] == "succeeded"
    assert stored["schema_version"] == 7
    assert stored["pixel_precision"]["path"] == "production-eight-bit"
    assert stored["pixel_precision"]["source_encoding"] == "uint8"
    assert stored["runtime_cache"]["status"] == "disabled"
    assert stored["input"]["source"]["sha256"]
    assert stored["input"]["normalized"]["sha256"]
    assert stored["input"]["source"]["path"] != stored["input"]["normalized"]["path"]
    assert stored["output"]["sha256"]
    assert stored["request"]["parameters"]["reducing_gap"] == 3.0
    assert stored["request"]["requested_dtype"] == "uint8"
    assert stored["request"]["actual_dtype"] == "uint8"
    assert stored["precision_status"] == "verified"
    assert stored["timings"]["infer_seconds"] >= 0
    assert stored["memory"]["rss_peak_mb"] > 0


def test_lanczos_sharpening_changes_rgb_but_preserves_alpha(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    _create_source(source)
    outputs: list[Image.Image] = []
    for sharpening in (0.0, 0.65):
        record, run_directory = RunOrchestrator().run(
            model_id="lanczos",
            source_path=source,
            output_root=tmp_path / f"runs-{sharpening}",
            scale=2,
            target_width=None,
            target_height=None,
            device="cpu",
            dtype="uint8",
            seed=42,
            parameters={"reducing_gap": 3.0, "sharpening": sharpening},
            generate_report=False,
        )
        with Image.open(run_directory / record.artifacts["output"]) as image:
            outputs.append(image.copy())

    assert outputs[0].getchannel("A").tobytes() == outputs[1].getchannel("A").tobytes()
    assert outputs[0].convert("RGB").tobytes() != outputs[1].convert("RGB").tobytes()
