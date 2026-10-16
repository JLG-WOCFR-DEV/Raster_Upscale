"""Run a fixed x2 corpus through existing evidence contracts, outside the app catalogue."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from raster_upscale.benchmark.runner import BenchmarkRunner
from raster_upscale.benchmark.schema import CaseBenchmarkStatus
from raster_upscale.corpus.repository import load_corpus, validate_corpus_files
from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.runs.orchestrator import RunOrchestrator
from raster_upscale.storage import write_json_atomic


def worker_interpreter(path: Path) -> str:
    # Resolving the venv's python symlink selects the system interpreter and loses its packages.
    absolute = path.expanduser().absolute()
    if not absolute.is_file():
        raise ValueError("worker interpreter does not exist")
    return str(absolute)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--case", action="append", required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--worker-python", type=Path, required=True)
    parser.add_argument("--device", choices=["mps", "cuda"], required=True)
    parser.add_argument("--dtype", choices=["fp32", "fp16"], default="fp32")
    parser.add_argument("--model", choices=["lanczos", "sd-latent-x2", "mflux-seedvr2-3b"],
                        action="append", required=True)
    parser.add_argument("--seed", type=int, default=2026092001)
    parser.add_argument("--steps", type=int, default=20)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    corpus_path = args.corpus.resolve()
    corpus = load_corpus(corpus_path)
    errors = validate_corpus_files(corpus_path, corpus)
    if errors:
        raise ValueError("corpus integrity failed: " + "; ".join(errors))
    cases = {case.id: case for case in corpus.cases}
    for name in args.case:
        case = cases[name]
        if (case.reference_width, case.reference_height) != (2 * case.input_width, 2 * case.input_height):
            raise ValueError(f"not native x2: {name}")
        if min(case.input_width, case.input_height) < 64 or case.input_width % 8 or case.input_height % 8:
            raise ValueError(f"not compatible with exact latent geometry: {name}")
    if not 1 <= args.steps <= 75 or (args.device == "mps" and args.dtype != "fp32"):
        raise ValueError("invalid steps or precision for this experiment")
    if args.device != "mps" and "mflux-seedvr2-3b" in args.model:
        raise ValueError("MLX SeedVR2 is a Mac comparator; Windows comparison is separate")
    plan = {"experiment": "sd-latent-x2-v1", "research_only": True,
            "corpus": str(corpus_path), "cases": args.case, "models": args.model,
            "seed": args.seed, "steps": args.steps, "device": args.device, "dtype": args.dtype,
            "quality_conclusion": "not-assessed", "sessions": []}
    if args.dry_run:
        print(json.dumps(plan, indent=2))
        return
    # Refuse mixing a new comparison with prior sessions/results.
    args.output_root.mkdir(parents=True, exist_ok=False)
    os.environ["RASTER_UPSCALE_LATENT_X2_PYTHON"] = worker_interpreter(args.worker_python)
    repository = ManifestRepository([Path(__file__).parent])
    runner = BenchmarkRunner(RunOrchestrator(manifests=repository))
    report = args.output_root / "comparison.json"
    write_json_atomic(report, plan)
    try:
        for model in args.model:
            latent = model == "sd-latent-x2"
            seedvr = model == "mflux-seedvr2-3b"
            print(f"Running {model}", flush=True)
            session, directory = runner.run(
                corpus_manifest=corpus_path, model_id=model,
                output_root=args.output_root / model,
                device=args.device if latent else ("mlx" if seedvr else "cpu"),
                dtype=args.dtype if latent else ("bf16" if seedvr else "uint8"),
                seed=args.seed,
                parameters={"steps": args.steps} if latent else (
                    {"quantize_bits": 8, "softness": 0.0} if seedvr else {}
                ),
                model_path=(args.model_dir / "unet/diffusion_pytorch_model.safetensors").resolve() if latent else None,
                case_ids=args.case, continue_on_error=False,
            )
            succeeded = not session.error and len(session.results) == len(set(args.case)) and all(
                result.status == CaseBenchmarkStatus.SUCCEEDED for result in session.results
            )
            plan["sessions"].append({"model": model, "path": str(directory),
                                     "status": "succeeded" if succeeded else "failed"})
            write_json_atomic(report, plan)
            if not succeeded:
                raise RuntimeError(f"{model} session did not succeed: {directory}")
    except Exception as exc:
        plan["error"] = f"{type(exc).__name__}: {exc}"
        write_json_atomic(report, plan)
        raise
    print(report)


if __name__ == "__main__":
    main()
