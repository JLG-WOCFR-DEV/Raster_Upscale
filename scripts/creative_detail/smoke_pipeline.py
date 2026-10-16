"""Exercise the real persistent Lab worker on a deterministic non-portrait fixture."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image

from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.runs.orchestrator import RunOrchestrator
from raster_upscale.storage import write_json_atomic
from scripts.latent_x2.run import worker_interpreter


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--worker-python", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--device", choices=["mps", "cuda"], required=True)
    parser.add_argument("--size", type=int, choices=[256, 384, 512], default=256)
    parser.add_argument(
        "--arm", choices=["sesqui", "bicubic", "sesqui_no_refine"], default="sesqui"
    )
    parser.add_argument("--strength", type=float, choices=[0.2, 0.35], default=0.2)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    yy, xx = np.mgrid[: args.size, : args.size]
    pixels = np.stack(
        [
            (xx * 255 // (args.size - 1)),
            (yy * 255 // (args.size - 1)),
            (((xx // 8) + (yy // 8)) % 2) * 160 + 40,
        ],
        axis=2,
    ).astype(np.uint8)
    source = args.output / "synthetic-input.png"
    Image.fromarray(pixels).save(source)
    os.environ["RASTER_UPSCALE_CREATIVE_DETAIL_PYTHON"] = worker_interpreter(args.worker_python)
    runner = RunOrchestrator(manifests=ManifestRepository([Path(__file__).parent]))
    receipt: dict = {
        "scope": "synthetic technical smoke, no portrait quality assessment",
        "size": args.size,
        "arm": args.arm,
        "strength": args.strength,
        "status": "running",
    }
    write_json_atomic(args.output / "smoke.json", receipt)
    try:
        record, directory = runner.run(
            model_id="sdxl-sesqui-x2",
            source_path=source,
            output_root=args.output / "runs",
            scale=2,
            target_width=None,
            target_height=None,
            device=args.device,
            dtype="fp32",
            seed=2026092505,
            parameters={"arm": args.arm, "strength": args.strength, "steps": 30},
            model_path=args.model_dir / "unet/diffusion_pytorch_model.safetensors",
            generate_report=False,
        )
        receipt.update(status=str(record.status), run_directory=str(directory))
    except Exception as exc:
        receipt.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        write_json_atomic(args.output / "smoke.json", receipt)
        print(json.dumps(receipt), flush=True)


if __name__ == "__main__":
    main()
