"""Fixed same-size finishing pilot, reusing the four verified SeedVR2 outputs."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.runs.orchestrator import RunOrchestrator
from raster_upscale.storage import write_json_atomic
from scripts.creative_detail.build_reader import load_runs
from scripts.creative_detail.plan_campaign import PILOTS, REPO, sha256_file
from scripts.creative_detail.run_pilots import checked_path
from scripts.latent_x2.run import worker_interpreter

MODEL = "sdxl-finish-x1"
PARAMETERS = {"strength": 0.1, "steps": 30}


def pilot_plan(campaign: Path, corpus: Path) -> dict[str, Any]:
    previous, runs = load_runs(campaign, corpus)
    rows = []
    for arm, control in (("F", "refine"), ("V", "vae_roundtrip")):
        for case in PILOTS:
            directory, record = runs[("A", case)]
            assert record.output is not None
            source = checked_path(directory, record.artifacts["output"], record.output["sha256"])
            rows.append(
                {
                    "run_id": f"{arm}/{case}",
                    "arm": arm,
                    "case_id": case,
                    "input_path": str(source),
                    "input_sha256": record.output["sha256"],
                    "parent_run": str(directory / "run.json"),
                    "parent_sha256": sha256_file(directory / "run.json"),
                    "seed": record.request.seed,
                    "parameters": PARAMETERS | {"arm": control},
                    "width": record.output["width"],
                    "height": record.output["height"],
                }
            )
    return {
        "schema": "seedvr2-finish-plan-v1",
        "campaign_id": "seedvr2-finish-pilot-v1",
        "previous_campaign": str(campaign.resolve()),
        "previous_execution_sha256": sha256_file(campaign / "execution.json"),
        "corpus_sha256": previous["corpus_sha256"],
        "worker_sha256": sha256_file(REPO / "src/raster_upscale/workers/sdxl_finish_persistent.py"),
        "manifest_sha256": sha256_file(Path(__file__).with_name("manifest.yaml")),
        "protocol_sha256": sha256_file(REPO / "docs/preregistrations/2026-09-25-seedvr2-finish.md"),
        "runs": rows,
    }


def execute(plan: dict[str, Any], output: Path, device: str) -> dict[str, Any]:
    # Called only after the output directory and immutable plan have been created.
    os.environ["RASTER_UPSCALE_CREATIVE_DETAIL_PYTHON"] = worker_interpreter(
        REPO / ".venvs/creative-detail/bin/python"
    )
    runner = RunOrchestrator(manifests=ManifestRepository([Path(__file__).parent]))
    report: dict[str, Any] = {
        "schema": "seedvr2-finish-execution-v1",
        "status": "running",
        "plan_sha256": sha256_file(output / "plan.json"),
        "quality_assessed": False,
        "runs": [{"run_id": r["run_id"], "status": "pending"} for r in plan["runs"]],
    }
    receipt = output / "execution.json"
    write_json_atomic(receipt, report)
    try:
        for row, item in zip(plan["runs"], report["runs"], strict=True):
            print(row["run_id"], flush=True)
            item["status"] = "running"
            write_json_atomic(receipt, report)
            try:
                source = Path(row["input_path"])
                if sha256_file(source) != row["input_sha256"]:
                    raise ValueError("input changed after plan freeze")
                if (
                    row.get("parent_run")
                    and sha256_file(Path(row["parent_run"])) != row["parent_sha256"]
                ):
                    raise ValueError("SeedVR2 parent record changed")
                record, directory = runner.run(
                    model_id=MODEL,
                    source_path=source,
                    output_root=output / "runs" / row["run_id"],
                    scale=1,
                    target_width=None,
                    target_height=None,
                    device=device,
                    dtype="fp32",
                    seed=row["seed"],
                    parameters=row["parameters"],
                    model_path=REPO
                    / ".cache/creative-detail/sdxl-sesqui/unet/diffusion_pytorch_model.safetensors",
                    generate_report=False,
                    context={
                        "study": plan["campaign_id"],
                        "case_id": row["case_id"],
                        "arm_id": row["arm"],
                        "split": "synthetic" if plan.get("synthetic") else "pilot",
                        "parent_run_sha256": row.get("parent_sha256"),
                        "original_lr_to_final_scale": None if plan.get("synthetic") else 2,
                    },
                )
                item.update(
                    status=str(record.status),
                    run_directory=str(directory.resolve()),
                    run_sha256=sha256_file(directory / "run.json"),
                )
                if str(record.status) != "succeeded":
                    raise RuntimeError("run failed; no automatic retry")
                assert record.output is not None
                if (record.output["width"], record.output["height"]) != (
                    row["width"],
                    row["height"],
                ):
                    raise ValueError("same-size output contract violated")
            except BaseException as exc:
                item.update(status="failed", error=f"{type(exc).__name__}: {exc}")
                failed = getattr(exc, "run_directory", None)
                if failed:
                    item["run_directory"] = str(failed)
                raise
            finally:
                write_json_atomic(receipt, report)
        report["status"] = "succeeded"
    except BaseException:
        report["status"] = "incomplete"
        raise
    finally:
        write_json_atomic(receipt, report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--campaign", type=Path, default=REPO / "output/creative-detail-pilot-v1")
    parser.add_argument(
        "--corpus", type=Path, default=REPO / "corpus/creative-detail-public-v1/corpus.json"
    )
    parser.add_argument("--device", choices=["mps", "cuda"], default="mps")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("output exists; never overwrite or resume implicitly")
    plan: dict[str, Any]
    if args.smoke:
        args.output.mkdir(parents=True)
        y, x = np.mgrid[:1024, :1024]
        pixels = np.stack([x * 255 // 1023, y * 255 // 1023, (x // 8 + y // 8) % 2 * 160 + 40], 2)
        source = args.output.resolve() / "synthetic.png"
        Image.fromarray(pixels.astype(np.uint8)).save(source)
        plan = {
            "campaign_id": "seedvr2-finish-synthetic",
            "synthetic": True,
            "runs": [
                dict(
                    run_id=f"{arm}/synthetic",
                    arm=arm,
                    case_id="synthetic",
                    input_path=str(source),
                    input_sha256=sha256_file(source),
                    seed=2026092508,
                    parameters=PARAMETERS | {"arm": control},
                    width=1024,
                    height=1024,
                )
                for arm, control in (("F", "refine"), ("V", "vae_roundtrip"))
            ],
        }
    else:
        plan = pilot_plan(args.campaign.resolve(), args.corpus.resolve())
        args.output.mkdir(parents=True)
    write_json_atomic(args.output / "plan.json", plan)
    if args.execute:
        execute(plan, args.output.resolve(), args.device)
    else:
        print(json.dumps({"planned_runs": len(plan["runs"]), "gpu_executed": False}))


if __name__ == "__main__":
    main()
