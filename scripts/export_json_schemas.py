from __future__ import annotations

import argparse
from pathlib import Path

from raster_upscale.contracts.json_schema import write_json_schemas


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Raster_Upscale JSON Schemas.")
    parser.add_argument("--output", type=Path, default=Path("schemas"))
    args = parser.parse_args()
    for path in write_json_schemas(args.output):
        print(path)


if __name__ == "__main__":
    main()
