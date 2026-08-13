from __future__ import annotations

import argparse
import json
from pathlib import Path

from raster_upscale.hallucination.evaluate import evaluate_line_hallucination
from raster_upscale.hallucination.lines import write_line_chart
from raster_upscale.runs.orchestrator import RunOrchestrator
from raster_upscale.storage import write_json_atomic


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Generate a font-free H/V/diagonal line chart with a GT mask, run an engine, "
            "and record exploratory break/addition fractions. Not a product score."
        )
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--model", default="lanczos")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--dtype", default="uint8")
    parser.add_argument("--scale", type=int, default=2)
    parser.add_argument("--seed", type=int, default=0)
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
    chart = write_line_chart(destination / "chart")
    parameters = _parse_params(args.param)
    orchestrator = RunOrchestrator()
    record, run_directory = orchestrator.run(
        model_id=args.model,
        source_path=chart.path,
        output_root=destination / "runs",
        scale=float(args.scale),
        target_width=None,
        target_height=None,
        device=args.device,
        dtype=args.dtype,
        seed=args.seed,
        parameters=parameters,
        model_path=args.model_path,
        generate_report=False,
    )
    if record.output is None:
        raise SystemExit("engine run did not publish an output")
    report = evaluate_line_hallucination(
        run_directory / record.artifacts["output"],
        chart,
        scale=args.scale,
    )
    report.artifacts["run"] = str(run_directory / "run.json")
    primary = destination / "line-hallucination.json"
    write_json_atomic(primary, report.model_dump(mode="json"))
    payload = report.model_dump(mode="json")
    summary = (
        f"Wrote {primary}: far_field_add={report.far_field_addition_fraction} "
        f"stroke_break={report.stroke_break_fraction} "
        f"corridor_add={report.corridor_addition_fraction} "
        f"bead={report.stroke_bead_fraction} "
        f"junction_halo={report.junction_halo_fraction}"
    )
    if args.json:
        print(json.dumps(payload, separators=(",", ":"), ensure_ascii=False))
    else:
        print(summary)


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
