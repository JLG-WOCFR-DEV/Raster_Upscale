"""Real MPS E-arm reuse and cancellation checks on synthetic RGB pixels."""

from __future__ import annotations

import argparse
import json
import os
import threading
from pathlib import Path

from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted
from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.runs.orchestrator import RunOrchestrator
from raster_upscale.storage import write_json_atomic
from scripts.creative_detail.plan_campaign import REPO
from scripts.latent_x2.run import worker_interpreter


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    os.environ["RASTER_UPSCALE_CREATIVE_DETAIL_PYTHON"] = worker_interpreter(
        REPO / ".venvs/creative-detail/bin/python"
    )
    runner = RunOrchestrator(manifests=ManifestRepository([REPO / "scripts/creative_detail"]))
    options = dict(
        model_id="sdxl-sesqui-x2",
        device="mps",
        dtype="fp32",
        seed=2026092505,
        parameters={"arm": "sesqui_no_refine", "strength": 0.2, "steps": 30},
        model_path=REPO
        / ".cache/creative-detail/sdxl-sesqui/unet/diffusion_pytorch_model.safetensors",
    )
    report: dict = {"scope": "synthetic only", "runs": [], "cancellation": "pending"}
    token = CancellationToken()
    with runner.open_session(session_directory=args.output / "session", **options) as session:
        for index in (1, 2):
            record, directory = runner.run(
                source_path=args.source,
                output_root=args.output / "runs",
                scale=2,
                target_width=None,
                target_height=None,
                model_session=session,
                generate_report=False,
                **options,
            )
            data = json.loads((directory / "run.json").read_text())
            metrics = data["adapter_metrics"]
            assert str(record.status) == "succeeded"
            assert metrics["persistent_request_index"] == index
            assert metrics["effective_strength"] is None
            assert metrics["effective_steps"] == metrics["noise_additions"] == 0
            assert metrics["phases"]["refine"]["denoiser_loaded"] is False
            report["runs"].append(str(directory.resolve()))

        timers = []

        def progress(update):
            if update.phase == "inference" and update.event == "phase-started":
                timer = threading.Timer(0.15, token.cancel, args=("synthetic lifecycle probe",))
                timers.append(timer)
                timer.start()

        try:
            runner.run(
                source_path=args.source,
                output_root=args.output / "cancelled",
                scale=2,
                target_width=None,
                target_height=None,
                model_session=session,
                generate_report=False,
                cancellation=token,
                progress=progress,
                **options,
            )
        except JobInterrupted:
            report["cancellation"] = "JobInterrupted"
        finally:
            for timer in timers:
                timer.join()
        assert report["cancellation"] == "JobInterrupted"
    failed = list((args.output / "cancelled").glob("*/run.json"))
    assert len(failed) == 1
    interrupted = json.loads(failed[0].read_text())
    assert interrupted["status"] == "failed"
    assert interrupted["error"]["type"] == "JobInterrupted"
    assert interrupted["output"] is None
    report["cancelled_run"] = str(failed[0].parent.resolve())
    report["status"] = "passed"
    write_json_atomic(args.output / "lifecycle.json", report)
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
