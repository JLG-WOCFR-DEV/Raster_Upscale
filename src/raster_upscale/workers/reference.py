from __future__ import annotations

import argparse
import traceback
from pathlib import Path

from PIL import Image

from raster_upscale.image.io import save_with_source_metadata
from raster_upscale.workers.protocol import (
    WorkerError,
    WorkerResponse,
    WorkerStatus,
    read_request,
    write_response,
)


def run(request_path: Path, response_path: Path) -> int:
    request = read_request(request_path)
    try:
        input_path = Path(request.input_path)
        output_path = Path(request.output_path)
        with Image.open(input_path) as source:
            source.load()
            output = source.resize(
                (request.geometry.target_width, request.geometry.target_height),
                Image.Resampling.LANCZOS,
            )
            save_with_source_metadata(output, input_path, output_path)
        write_response(
            response_path,
            WorkerResponse(
                request_id=request.request_id,
                status=WorkerStatus.SUCCEEDED,
                output_path=str(output_path),
                warnings=["Protocol fixture only; not a learned SR engine."],
                metrics={"worker": "pillow-reference", "protocol_fixture": True},
            ),
        )
        return 0
    except Exception as exc:
        write_response(
            response_path,
            WorkerResponse(
                request_id=request.request_id,
                status=WorkerStatus.FAILED,
                error=WorkerError(
                    type=type(exc).__name__,
                    message=str(exc),
                    traceback=traceback.format_exc(),
                ),
            ),
        )
        return 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Raster_Upscale worker protocol fixture")
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--response", required=True, type=Path)
    args = parser.parse_args()
    raise SystemExit(run(args.request, args.response))


if __name__ == "__main__":
    main()
