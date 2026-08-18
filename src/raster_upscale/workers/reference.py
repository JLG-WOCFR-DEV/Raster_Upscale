from __future__ import annotations

import argparse
import os
import sys
import traceback
from pathlib import Path

from PIL import Image

from raster_upscale.image.io import save_with_source_metadata
from raster_upscale.measurement import BackendFamily, ReceiptScope, collect_hardware_receipt
from raster_upscale.workers.protocol import (
    WorkerError,
    WorkerResponse,
    WorkerStatus,
    read_request,
    runtime_resolution_payload,
    write_response,
)


def _emit_diagnostics(byte_count: int) -> None:
    chunk = b"x" * (64 * 1024)
    remaining = byte_count
    while remaining > 0:
        payload = chunk[:remaining]
        sys.stdout.buffer.write(payload)
        sys.stderr.buffer.write(payload)
        remaining -= len(payload)
    if byte_count:
        sys.stdout.buffer.write(b"\n")
        sys.stderr.buffer.write(b"\n")
        sys.stdout.buffer.flush()
        sys.stderr.buffer.flush()


def run(request_path: Path, response_path: Path) -> int:
    request = read_request(request_path)
    try:
        _emit_diagnostics(int(request.parameters.get("_diagnostic_bytes", 0)))
        input_path = Path(request.input_path)
        output_path = Path(request.output_path)
        with Image.open(input_path) as source:
            source.load()
            output = source.resize(
                (request.geometry.target_width, request.geometry.target_height),
                Image.Resampling.LANCZOS,
            )
            save_with_source_metadata(output, input_path, output_path)
        resolved_dtype = "uint8" if request.dtype == "auto" else request.dtype
        runtime_resolution = runtime_resolution_payload(
            request.manifest,
            provider="pillow-cpu",
            device="cpu",
            dtype=resolved_dtype,
        )
        hardware_receipt = collect_hardware_receipt(
            scope=ReceiptScope.EXECUTION,
            backend_family=BackendFamily.CPU,
            runtime_id=str(runtime_resolution["runtime_id"]),
            framework=str(runtime_resolution["framework"]),
            provider=str(runtime_resolution["provider"]),
            requested_device=request.device,
            resolved_device="cpu",
            requested_dtype=request.dtype,
            resolved_dtype=resolved_dtype,
        )
        write_response(
            response_path,
            WorkerResponse(
                request_id=request.request_id,
                status=WorkerStatus.SUCCEEDED,
                output_path=str(output_path),
                warnings=["Protocol fixture only; not a learned SR engine."],
                metrics={
                    "worker": "pillow-reference",
                    "protocol_fixture": True,
                    "reported_environment": {
                        name: os.environ.get(name)
                        for name in request.parameters.get("_report_environment", [])
                    },
                    "runtime_resolution": runtime_resolution,
                    "hardware_receipt": hardware_receipt.model_dump(mode="json"),
                },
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
