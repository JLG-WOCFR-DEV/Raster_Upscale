from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Literal, cast

from raster_upscale.color.chart import (
    ColorChart,
    ColorProfileName,
    load_color_chart,
    write_color_chart,
)
from raster_upscale.color.roundtrip import build_color_engine_roundtrip
from raster_upscale.color.schema import ColorEngineRoundtrip
from raster_upscale.runs.orchestrator import RunOrchestrator
from raster_upscale.runs.schema import RunRecord


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Run the exploratory engine color roundtrip: a profiled patch chart through "
            "a real run pipeline, then Delta-E on patch interiors."
        )
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--model", default="lanczos")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--dtype", default="uint8")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument(
        "--model-path",
        type=Path,
        help="Local checkpoint file or verified multi-asset directory.",
    )
    parser.add_argument(
        "--param",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="Engine parameter, repeatable. Example: quantize_bits=8",
    )
    parser.add_argument(
        "--profile",
        choices=("srgb", "display-p3", "adobe-rgb"),
        default="srgb",
    )
    parser.add_argument("--bit-depth", type=int, choices=(8, 16), default=8)
    parser.add_argument("--scale", type=int, default=2)
    parser.add_argument(
        "--from-run",
        type=Path,
        help="Score an existing run directory instead of launching a new engine.",
    )
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    destination = args.output_dir.expanduser().resolve()
    report_path = destination / "color-engine-roundtrip.json"
    if destination.exists() and any(destination.iterdir()) and not args.overwrite:
        raise SystemExit(f"output directory is not empty (use --overwrite): {destination}")
    if args.scale < 1:
        raise SystemExit("scale must be a positive integer")
    if args.from_run is not None:
        record = score_existing_run(
            destination,
            run_directory=args.from_run.expanduser().resolve(),
            scale=args.scale,
        )
    else:
        record = run_engine_color_roundtrip(
            destination,
            model_id=args.model,
            device=args.device,
            dtype=args.dtype,
            seed=args.seed,
            parameters=_parse_params(args.param),
            model_path=args.model_path,
            profile_name=cast(ColorProfileName, args.profile),
            bit_depth=cast(Literal[8, 16], args.bit_depth),
            scale=args.scale,
        )
    if args.json:
        print(json.dumps(record.model_dump(mode="json"), separators=(",", ":"), ensure_ascii=False))
    else:
        print(
            f"Wrote {report_path}: {record.engine} {record.qualification_status} "
            f"interior ΔE00 mean={record.interior_delta_e_2000_mean} "
            f"icc_preserved={record.transport.icc_preserved}"
        )


def run_engine_color_roundtrip(
    work_directory: Path,
    *,
    model_id: str,
    device: str,
    dtype: str,
    seed: int,
    parameters: dict[str, object],
    profile_name: ColorProfileName,
    bit_depth: Literal[8, 16],
    scale: int,
    model_path: Path | None = None,
) -> ColorEngineRoundtrip:
    work_directory.mkdir(parents=True, exist_ok=True)
    chart = write_color_chart(
        work_directory / f"chart-{profile_name}-{bit_depth}.png",
        profile_name=profile_name,
        bit_depth=bit_depth,
    )
    record, run_directory = RunOrchestrator().run(
        model_id=model_id,
        source_path=chart.path,
        output_root=work_directory / "runs",
        scale=float(scale),
        target_width=None,
        target_height=None,
        device=device,
        dtype=dtype,
        seed=seed,
        parameters=parameters,
        model_path=model_path,
        generate_report=False,
    )
    return _score_run(work_directory, chart, record, run_directory, scale)


def score_existing_run(
    work_directory: Path,
    *,
    run_directory: Path,
    scale: int,
) -> ColorEngineRoundtrip:
    record = RunRecord.model_validate_json((run_directory / "run.json").read_text(encoding="utf-8"))
    if record.input is None:
        raise ValueError("existing run is missing input metadata")
    source = record.input.get("source")
    if not isinstance(source, dict) or not source.get("path"):
        raise ValueError("existing run does not record a source path")
    chart = load_color_chart(Path(str(source["path"])))
    work_directory.mkdir(parents=True, exist_ok=True)
    return _score_run(work_directory, chart, record, run_directory, scale)


def run_lanczos_color_roundtrip(
    work_directory: Path,
    *,
    profile_name: ColorProfileName,
    bit_depth: Literal[8, 16],
    scale: int,
) -> ColorEngineRoundtrip:
    return run_engine_color_roundtrip(
        work_directory,
        model_id="lanczos",
        device="cpu",
        dtype="uint8",
        seed=0,
        parameters={},
        profile_name=profile_name,
        bit_depth=bit_depth,
        scale=scale,
    )


def _score_run(
    work_directory: Path,
    chart: ColorChart,
    record: RunRecord,
    run_directory: Path,
    scale: int,
) -> ColorEngineRoundtrip:
    if record.output is None or "output" not in record.artifacts:
        raise RuntimeError("color roundtrip run did not publish an output artifact")
    normalized = record.input.get("normalized") if record.input else None
    normalized_bit_depth = (
        int(normalized["bit_depth"])
        if isinstance(normalized, dict) and normalized.get("bit_depth") is not None
        else None
    )
    extra = {"run": str(run_directory / "run.json")}
    resize = (record.adapter_metrics or {}).get("exact_target_resize_applied")
    if resize is not None:
        extra["exact_target_resize_applied"] = str(resize).lower()
    return build_color_engine_roundtrip(
        work_directory=work_directory,
        chart=chart,
        output_path=run_directory / record.artifacts["output"],
        run_id=record.run_id,
        engine=record.request.model_id,
        scale=scale,
        normalized_bit_depth=normalized_bit_depth,
        extra_artifacts=extra,
    )


def _parse_params(values: list[str]) -> dict[str, object]:
    parsed: dict[str, object] = {}
    for item in values:
        if "=" not in item:
            raise SystemExit(f"parameter must be KEY=VALUE: {item}")
        key, raw = item.split("=", 1)
        parsed[key] = _coerce_param(raw)
    return parsed


def _coerce_param(raw: str) -> object:
    lowered = raw.lower()
    if lowered in {"true", "false"}:
        return lowered == "true"
    try:
        if "." in raw:
            return float(raw)
        return int(raw)
    except ValueError:
        return raw


if __name__ == "__main__":
    main()
