#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

from raster_upscale.evaluation.precision import audit_mflux_precision


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Audit requested vs actual dtype without mutating benchmark evidence."
    )
    parser.add_argument("--benchmarks", type=Path, default=Path("benchmarks"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = audit_mflux_precision(
        args.benchmarks,
        output_path=args.output,
    )
    print(json.dumps(report["summary"], ensure_ascii=False))
    return 0 if report["summary"]["precision_unverified"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
