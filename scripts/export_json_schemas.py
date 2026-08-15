from __future__ import annotations

import argparse
import json
from pathlib import Path

from raster_upscale.contracts.json_schema import exported_json_schemas, write_json_schemas


def _stale_schemas(destination: Path) -> list[Path]:
    stale: list[Path] = []
    for filename, schema in exported_json_schemas().items():
        path = destination / filename
        expected = json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        try:
            actual = path.read_text(encoding="utf-8")
        except OSError:
            stale.append(path)
            continue
        if actual != expected:
            stale.append(path)
    return stale


def main() -> int:
    parser = argparse.ArgumentParser(description="Export Raster_Upscale JSON Schemas.")
    parser.add_argument("--output", type=Path, default=Path("schemas"))
    parser.add_argument(
        "--check",
        action="store_true",
        help="Fail without writing when checked-in schemas differ from the models.",
    )
    args = parser.parse_args()
    if args.check:
        stale = _stale_schemas(args.output)
        if stale:
            for path in stale:
                print(f"stale JSON Schema: {path}")
            return 1
        return 0
    for path in write_json_schemas(args.output):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
