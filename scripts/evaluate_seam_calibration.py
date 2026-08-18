#!/usr/bin/env python3
"""Run the frozen seam-calibration-v1 instrument study. Not a quality gate."""

from __future__ import annotations

import argparse
from pathlib import Path

from raster_upscale.metrics.seam_charts import output_tile_boundaries
from raster_upscale.metrics.seam_study import (
    observe_external_seams,
    run_seam_calibration_study,
)
from raster_upscale.storage import write_json_atomic


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("evaluations/seam-calibration-v1"),
        help="Directory for charts and seam-calibration-study.json",
    )
    parser.add_argument(
        "--observe-output",
        type=Path,
        default=None,
        help="Optional external output PNG to observe without using it for thresholds.",
    )
    parser.add_argument("--observe-reference", type=Path, default=None)
    parser.add_argument("--observe-source-width", type=int, default=None)
    parser.add_argument("--observe-source-height", type=int, default=None)
    parser.add_argument("--observe-tile-size", type=int, default=None)
    parser.add_argument("--observe-tile-overlap", type=int, default=0)
    parser.add_argument("--observe-scale", type=int, default=4)
    parser.add_argument("--observe-label", type=str, default="external")
    args = parser.parse_args()
    study = run_seam_calibration_study(args.output)
    print(args.output / "seam-calibration-study.json")
    print(f"protocol={study.protocol} decision={study.decision_status}")
    print(f"calibration={len(study.calibration_case_ids)} holdout={len(study.holdout_case_ids)}")
    print("holdout_used_for_threshold=", study.holdout_used_for_threshold)
    if args.observe_output is not None:
        if args.observe_source_width is None or args.observe_source_height is None:
            raise SystemExit("external observation requires source width and height")
        if args.observe_tile_size is None:
            raise SystemExit("external observation requires a tile size")
        vertical, horizontal = output_tile_boundaries(
            source_width=args.observe_source_width,
            source_height=args.observe_source_height,
            tile_size=args.observe_tile_size,
            overlap=args.observe_tile_overlap,
            scale=args.observe_scale,
        )
        observation = observe_external_seams(
            output_path=args.observe_output,
            reference_path=args.observe_reference,
            vertical_boundaries=vertical,
            horizontal_boundaries=horizontal,
            source_label=args.observe_label,
        )
        destination = args.output / "external-observation.json"
        write_json_atomic(destination, observation)
        print(destination)
        print("used_for_threshold=", observation["used_for_threshold"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
