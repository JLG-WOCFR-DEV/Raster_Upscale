from __future__ import annotations

import argparse
import json
from pathlib import Path

from raster_upscale.color.compare import compare_color_engine_roundtrips


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Compare two to four completed color-engine-roundtrip reports without "
            "ranking engines or emitting a product score."
        )
    )
    parser.add_argument(
        "--report",
        action="append",
        required=True,
        metavar="LABEL=PATH",
        help="Completed color-engine-roundtrip.json, labelled. Repeat 2-4 times.",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if (args.output.exists() or args.output.is_symlink()) and not args.overwrite:
        raise SystemExit(f"output already exists (use --overwrite): {args.output}")
    reports: list[tuple[str, Path]] = []
    for item in args.report:
        if "=" not in item:
            raise SystemExit(f"report must be LABEL=PATH: {item}")
        label, raw = item.split("=", 1)
        reports.append((label, Path(raw).expanduser().resolve()))
    record = compare_color_engine_roundtrips(reports, output_path=args.output)
    if args.json:
        print(json.dumps(record.model_dump(mode="json"), separators=(",", ":"), ensure_ascii=False))
    else:
        engines = ", ".join(f"{item.label}={item.interior_delta_e_2000_mean}" for item in record.candidates)
        print(f"Wrote {args.output}: {record.profile_name} ×{record.scale} {engines}")


if __name__ == "__main__":
    main()
