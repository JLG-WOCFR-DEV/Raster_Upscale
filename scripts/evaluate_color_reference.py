from __future__ import annotations

import argparse
import json
from pathlib import Path

from raster_upscale.color import evaluate_color_reference
from raster_upscale.storage import write_json_atomic


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Run the exploratory ICC matrix-shaper color reference protocol "
            "(float64 Lab D50, 8-bit or 16-bit RGB)."
        )
    )
    parser.add_argument("--output-image", type=Path, required=True)
    parser.add_argument("--reference-image", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if (args.report.exists() or args.report.is_symlink()) and not args.overwrite:
        raise SystemExit(f"report already exists (use --overwrite): {args.report}")
    record = evaluate_color_reference(
        args.output_image.expanduser().resolve(),
        args.reference_image.expanduser().resolve(),
    )
    payload = record.model_dump(mode="json")
    write_json_atomic(args.report, payload)
    if args.json:
        print(json.dumps(payload, separators=(",", ":"), ensure_ascii=False))
    else:
        print(f"Wrote {args.report}: {record.qualification_status}")


if __name__ == "__main__":
    main()
