from __future__ import annotations

import importlib.metadata
import os
import sys
import traceback
import uuid
from pathlib import Path

from PIL import Image

from raster_upscale.image.io import save_with_source_metadata
from raster_upscale.manifests.schema import ModelAssetRole
from raster_upscale.models.provenance import fingerprint_path, runtime_provenance_payload
from raster_upscale.workers.protocol import (
    PersistentEvent,
    WorkerError,
    WorkerResponse,
    WorkerStatus,
    decode_persistent_command,
    encode_persistent_message,
    read_request,
    runtime_resolution_payload,
    write_response,
)


def _emit(event: PersistentEvent) -> None:
    print(encode_persistent_message(event), flush=True)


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


def _run_request(
    request_path: Path,
    response_path: Path,
    request_id: str,
    request_index: int,
) -> WorkerStatus:
    try:
        request = read_request(request_path)
        if request.request_id != request_id:
            raise ValueError("worker request_id does not match persistent command")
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
        write_response(
            response_path,
            WorkerResponse(
                protocol_version=2,
                request_id=request_id,
                status=WorkerStatus.SUCCEEDED,
                output_path=str(output_path),
                warnings=["Persistent protocol fixture only; not a learned SR engine."],
                metrics={
                    "worker": "pillow-reference-persistent",
                    "protocol_fixture": True,
                    "worker_pid": os.getpid(),
                    "persistent_request_index": request_index,
                    "model_load_count": 1,
                },
            ),
        )
        return WorkerStatus.SUCCEEDED
    except Exception as exc:
        write_response(
            response_path,
            WorkerResponse(
                protocol_version=2,
                request_id=request_id,
                status=WorkerStatus.FAILED,
                error=WorkerError(
                    type=type(exc).__name__,
                    message=str(exc),
                    traceback=traceback.format_exc(),
                ),
            ),
        )
        return WorkerStatus.FAILED


def main() -> None:
    worker_id = uuid.uuid4().hex
    loaded = False
    request_index = 0
    try:
        for raw_line in sys.stdin:
            if not raw_line.strip():
                continue
            try:
                command = decode_persistent_command(raw_line)
            except Exception as exc:
                _emit(
                    PersistentEvent(
                        event="fatal",
                        message=f"invalid persistent command: {exc}",
                        worker_id=worker_id,
                    )
                )
                return

            if command.event == "load":
                if loaded:
                    _emit(
                        PersistentEvent(
                            event="fatal",
                            message="model was loaded more than once",
                            worker_id=worker_id,
                        )
                    )
                    return
                loaded = True
                runtime_provenance = runtime_provenance_payload(
                    assets=[
                        fingerprint_path(
                            Path(__file__).resolve().parents[1],
                            asset_id="implementation-code",
                            role=ModelAssetRole.CODE,
                            source="raster-upscale-package",
                            revision=(
                                "raster-upscale-"
                                + importlib.metadata.version("raster-upscale")
                            ),
                        )
                    ],
                    packages=("raster-upscale", "Pillow"),
                    extra_environment={"engine": "persistent-reference-fixture"},
                )
                _emit(
                    PersistentEvent(
                        event="ready",
                        worker_id=worker_id,
                        metrics={
                            "worker_pid": os.getpid(),
                            "model_load_count": 1,
                            "protocol_fixture": True,
                            "runtime_provenance": runtime_provenance,
                            "runtime_resolution": runtime_resolution_payload(
                                command.manifest,
                                provider="pillow-cpu",
                                device="cpu",
                                dtype=(
                                    "uint8"
                                    if command.dtype in {None, "auto"}
                                    else command.dtype
                                ),
                            ),
                        },
                    )
                )
                continue

            if command.event == "run":
                if not loaded:
                    _emit(
                        PersistentEvent(
                            event="fatal",
                            message="run received before load",
                            worker_id=worker_id,
                        )
                    )
                    return
                request_index += 1
                status = _run_request(
                    Path(command.request_path or ""),
                    Path(command.response_path or ""),
                    command.request_id or "",
                    request_index,
                )
                _emit(
                    PersistentEvent(
                        event="completed",
                        request_id=command.request_id,
                        status=status,
                        worker_id=worker_id,
                        metrics={"persistent_request_index": request_index},
                    )
                )
                continue

            if command.event == "shutdown":
                _emit(
                    PersistentEvent(
                        event="stopped",
                        worker_id=worker_id,
                        metrics={"requests_completed": request_index},
                    )
                )
                return
    except Exception as exc:  # pragma: no cover - process boundary
        _emit(
            PersistentEvent(
                event="fatal",
                message=f"{type(exc).__name__}: {exc}",
                worker_id=worker_id,
            )
        )
        raise


if __name__ == "__main__":
    main()
