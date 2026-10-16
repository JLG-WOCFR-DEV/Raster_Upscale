from __future__ import annotations

import argparse
import json
from pathlib import Path

from raster_upscale.campaign.hy14_s6 import HY14_SEEDS, hy14_chart_writers
from raster_upscale.hallucination.evaluate import (
    evaluate_glyph_hallucination,
    summarize_glyph_seed_study,
)
from raster_upscale.runs.orchestrator import RunOrchestrator
from raster_upscale.storage import write_json_atomic


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Generate a font-free digit chart with a GT mask, run an engine, and record "
            "exploratory addition/deletion fractions. Not a product hallucination score."
        )
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--model", default="lanczos")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--dtype", default="uint8")
    parser.add_argument("--scale", type=int, default=2)
    parser.add_argument(
        "--seeds",
        default="0",
        help="Comma-separated seeds, or hy14 for the 11 declared HY-14 seeds. Not best-of-n.",
    )
    parser.add_argument(
        "--chart",
        default="s6-latin-v1",
        choices=["s6-latin-v1", "s6-counters-806", "s6-fr-digits"],
        help="s6-latin-v1 is the unchanged v1 mire. HY-14 adds counters 8/0/6 and French 1/7.",
    )
    parser.add_argument("--model-path", type=Path, default=None)
    parser.add_argument("--param", action="append", default=[], metavar="KEY=VALUE")
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    destination = args.output_dir.expanduser().resolve()
    if destination.exists() and any(destination.iterdir()) and not args.overwrite:
        raise SystemExit(f"output directory is not empty (use --overwrite): {destination}")
    if args.scale < 1:
        raise SystemExit("scale must be a positive integer")
    destination.mkdir(parents=True, exist_ok=True)
    chart = hy14_chart_writers()[args.chart](destination / "chart")
    parameters = _parse_params(args.param)
    seeds = _parse_seeds(args.seeds)
    orchestrator = RunOrchestrator()
    evaluations = []
    last_report = None
    for seed in seeds:
        record, run_directory = orchestrator.run(
            model_id=args.model,
            source_path=chart.path,
            output_root=destination / "runs",
            scale=float(args.scale),
            target_width=None,
            target_height=None,
            device=args.device,
            dtype=args.dtype,
            seed=seed,
            parameters=parameters,
            model_path=args.model_path,
            generate_report=False,
        )
        if record.output is None:
            raise SystemExit(f"engine run did not publish an output for seed {seed}")
        report = evaluate_glyph_hallucination(
            run_directory / record.artifacts["output"],
            chart,
            scale=args.scale,
        )
        report.artifacts["run"] = str(run_directory / "run.json")
        report_path = destination / f"glyph-hallucination-seed-{seed}.json"
        write_json_atomic(report_path, report.model_dump(mode="json"))
        evaluations.append((seed, report_path, report))
        last_report = report
    if last_report is None:
        raise SystemExit("no glyph evaluations were produced")
    primary = destination / "glyph-hallucination.json"
    write_json_atomic(primary, last_report.model_dump(mode="json"))
    if len(evaluations) > 1:
        study = summarize_glyph_seed_study(
            evaluations,
            engine=args.model,
            scale=args.scale,
            output_path=destination / "glyph-hallucination-seed-study.json",
        )
        payload = study.model_dump(mode="json")
        summary = (
            f"Wrote {destination / 'glyph-hallucination-seed-study.json'}: "
            f"n={len(seeds)} far_field_positive_rate={study.far_field_positive_rate} "
            f"far_field_max={study.far_field_max} counter_fill_max={study.counter_fill_max}"
        )
    else:
        payload = last_report.model_dump(mode="json")
        summary = (
            f"Wrote {primary}: far_field_add={last_report.far_field_addition_fraction} "
            f"stroke_del={last_report.stroke_deletion_fraction} "
            f"near_add={last_report.near_field_addition_fraction} "
            f"counter_fill={last_report.counter_fill_fraction}"
        )
    if args.json:
        print(json.dumps(payload, separators=(",", ":"), ensure_ascii=False))
    else:
        print(summary)


def _parse_seeds(raw: str) -> list[int]:
    if raw.strip().lower() == "hy14":
        return list(HY14_SEEDS)
    seeds: list[int] = []
    for part in raw.split(","):
        item = part.strip()
        if not item:
            continue
        seeds.append(int(item))
    if not seeds:
        raise SystemExit("at least one seed is required")
    return seeds


def _parse_params(values: list[str]) -> dict[str, object]:
    parsed: dict[str, object] = {}
    for item in values:
        if "=" not in item:
            raise SystemExit(f"parameter must be KEY=VALUE: {item}")
        key, raw = item.split("=", 1)
        lowered = raw.lower()
        if lowered in {"true", "false"}:
            parsed[key] = lowered == "true"
            continue
        try:
            parsed[key] = float(raw) if "." in raw else int(raw)
        except ValueError:
            parsed[key] = raw
    return parsed


if __name__ == "__main__":
    main()
