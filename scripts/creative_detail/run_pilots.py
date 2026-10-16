"""Execute the frozen 28-run Mac pilot locally; never select or retry outputs."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from PIL import Image

from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.runs.orchestrator import RunOrchestrator
from raster_upscale.storage import write_json_atomic
from scripts.creative_detail.plan_campaign import (
    LOCK_REL,
    RECEIPT_REL,
    REPO,
    build,
    load_json,
    sha256_file,
)
from scripts.latent_x2.run import worker_interpreter


def checked_path(root: Path, relative: str, digest: str) -> Path:
    path = (root / relative).resolve(strict=True)
    if not path.is_relative_to(root.resolve()) or sha256_file(path) != digest:
        raise ValueError(f"corpus path/hash mismatch: {relative}")
    return path


def validated_plan(plan_path: Path, corpus_path: Path) -> dict[str, Any]:
    receipt = load_json(REPO / RECEIPT_REL)
    corpus_sha = sha256_file(corpus_path)
    lock_sha = sha256_file(REPO / LOCK_REL)
    if (
        corpus_sha != receipt["corpus_sha256"]
        or lock_sha != receipt["source_lock_sha256"]
        or sha256_file(corpus_path.parent / "source-lock.json") != lock_sha
    ):
        raise ValueError("frozen corpus or source lock changed")
    expected, _ = build(load_json(corpus_path), load_json(REPO / LOCK_REL), corpus_sha, lock_sha)
    supplied = load_json(plan_path)
    if supplied != expected:
        raise ValueError("plan differs from frozen pilot contract")
    for arm in expected["arms"]:
        for row in arm["runs"]:
            for role in ("input", "reference"):
                if row[f"{role}_path"] is None:
                    continue
                path = checked_path(corpus_path.parent, row[f"{role}_path"], row[f"{role}_sha256"])
                with Image.open(path) as image:
                    g = row["geometry"]
                    prefix = "input" if role == "input" else "output"
                    if image.mode != "RGB" or image.size != (
                        g[f"{prefix}_width"],
                        g[f"{prefix}_height"],
                    ):
                        raise ValueError("frozen corpus pixel format/geometry changed")
    return expected


def run_campaign(
    plan: dict[str, Any],
    corpus_path: Path,
    output: Path,
    checkpoints: dict[str, Path | None],
    runner: Any,
) -> dict[str, Any]:
    output.mkdir(parents=True, exist_ok=False)
    write_json_atomic(output / "plan.json", plan)
    rows = [row for arm in plan["arms"] for row in arm["runs"]]
    report: dict[str, Any] = {
        "schema": "creative-detail-pilot-execution-v1",
        "status": "running",
        "plan_sha256": sha256_file(output / "plan.json"),
        "corpus_sha256": plan["corpus_sha256"],
        "research_only": True,
        "quality_assessed": False,
        "intensity_selected": None,
        "runs": [{"run_id": row["run_id"], "status": "pending"} for row in rows],
    }
    receipt = output / "execution.json"
    write_json_atomic(receipt, report)
    try:
        for index, row in enumerate(rows):
            item = report["runs"][index]
            item["status"] = "running"
            write_json_atomic(receipt, report)
            print(f"[{index + 1}/{len(rows)}] {row['run_id']}", flush=True)
            try:
                source = checked_path(corpus_path.parent, row["input_path"], row["input_sha256"])
                reference = (
                    checked_path(corpus_path.parent, row["reference_path"], row["reference_sha256"])
                    if row["reference_path"]
                    else None
                )
                record, directory = runner.run(
                    model_id=row["model"],
                    source_path=source,
                    output_root=output / "runs" / row["arm_id"] / row["case_id"],
                    scale=2,
                    target_width=None,
                    target_height=None,
                    device=row["device"],
                    dtype=row["dtype"],
                    seed=row["seed"],
                    parameters=row["params"],
                    model_path=checkpoints[row["model"]],
                    reference_path=reference,
                    generate_report=False,
                    context={
                        "study": plan["campaign_id"],
                        "case_id": row["case_id"],
                        "arm_id": row["arm_id"],
                        "split": "pilot",
                        "stratum": row["stratum"],
                        "rois": row["rois"],
                    },
                )
                item.update(status=str(record.status), run_directory=str(directory.resolve()))
                item["run_sha256"] = sha256_file(directory / "run.json")
                if str(record.status) != "succeeded":
                    raise RuntimeError(f"run did not succeed: {directory}")
            except Exception as exc:
                item.update(status="failed", error=f"{type(exc).__name__}: {exc}")
                directory = getattr(exc, "run_directory", None)
                if directory:
                    item["run_directory"] = str(Path(directory).resolve())
                # Preserve failures and stop: no automatic retry or replacement seed.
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
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--execute", action="store_true", help="otherwise validate only")
    args = parser.parse_args()
    plan = validated_plan(args.plan, args.corpus)
    if args.output.exists():
        raise ValueError("output already exists; no implicit resume or replacement")
    interpreters = {
        "RASTER_UPSCALE_MFLUX_PYTHON": ".venvs/mflux-seedvr2/bin/python",
        "RASTER_UPSCALE_LATENT_X2_PYTHON": ".venvs/sd-latent-x2/bin/python",
        "RASTER_UPSCALE_CREATIVE_DETAIL_PYTHON": ".venvs/creative-detail/bin/python",
    }
    for name, relative in interpreters.items():
        os.environ[name] = worker_interpreter(REPO / relative)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    checkpoints = {
        "mflux-seedvr2-3b": None,
        "sd-latent-x2": REPO / ".cache/sd-latent-x2/unet/diffusion_pytorch_model.safetensors",
        "sdxl-sesqui-x2": REPO
        / ".cache/creative-detail/sdxl-sesqui/unet/diffusion_pytorch_model.safetensors",
    }
    if any(path is not None and not path.is_file() for path in checkpoints.values()):
        raise ValueError("local checkpoint missing; runner never downloads weights")
    if not args.execute:
        print(
            json.dumps(
                {
                    "validated_runs": 28,
                    "pilots": plan["pilot_case_ids"],
                    "gpu_executed": False,
                    "asset_verification": "at worker load",
                }
            )
        )
        return
    repository = ManifestRepository([REPO / "scripts/creative_detail", REPO / "scripts/latent_x2"])
    run_campaign(
        plan,
        args.corpus.resolve(),
        args.output.resolve(),
        checkpoints,
        RunOrchestrator(manifests=repository),
    )


if __name__ == "__main__":
    main()
