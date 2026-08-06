from pathlib import Path

from PIL import Image

from raster_upscale.runs.orchestrator import RunOrchestrator


def test_external_worker_protocol_runs_in_subprocess(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    Image.new("RGB", (24, 16), (100, 120, 140)).save(source)

    record, run_directory = RunOrchestrator().run(
        model_id="worker-reference",
        source_path=source,
        output_root=tmp_path / "runs",
        scale=2,
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=7,
        parameters={},
    )

    assert record.adapter_metrics["worker_protocol_version"] == 1
    assert record.adapter_metrics["protocol_fixture"] is True
    assert (run_directory / record.artifacts["worker_request"]).is_file()
    assert (run_directory / record.artifacts["worker_response"]).is_file()
    assert (run_directory / record.artifacts["worker_stdout"]).is_file()
    assert (run_directory / record.artifacts["worker_stderr"]).is_file()
