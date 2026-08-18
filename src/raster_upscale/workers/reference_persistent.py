from __future__ import annotations

import importlib.metadata
import os
import sys
from pathlib import Path
from typing import Any

from PIL import Image

from raster_upscale.image.io import save_with_source_metadata
from raster_upscale.manifests.schema import ModelAssetRole
from raster_upscale.measurement import BackendFamily, ReceiptScope, collect_hardware_receipt
from raster_upscale.models.provenance import fingerprint_path, runtime_provenance_payload
from raster_upscale.workers.persistent import (
    PersistentWorkerCallbacks,
    emit_persistent_event,
    run_persistent_worker,
)
from raster_upscale.workers.protocol import (
    PersistentCommand,
    WorkerRequest,
    runtime_resolution_payload,
)

_emit = emit_persistent_event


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


class ReferencePersistentEngine:
    def __init__(self, command: PersistentCommand) -> None:
        self.command = command
        self.request_count = 0
        resolved_dtype = "uint8" if command.dtype in {None, "auto"} else command.dtype
        self.runtime_resolution = runtime_resolution_payload(
            command.manifest,
            provider="pillow-cpu",
            device="cpu",
            dtype=resolved_dtype,
        )
        self.hardware_receipt = collect_hardware_receipt(
            scope=ReceiptScope.EXECUTION,
            backend_family=BackendFamily.CPU,
            runtime_id=str(self.runtime_resolution["runtime_id"]),
            framework=str(self.runtime_resolution["framework"]),
            provider=str(self.runtime_resolution["provider"]),
            requested_device=command.device or "auto",
            resolved_device="cpu",
            requested_dtype=command.dtype or "auto",
            resolved_dtype=resolved_dtype,
        )
        self.runtime_provenance = runtime_provenance_payload(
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

    def metrics(self) -> dict[str, Any]:
        return {
            "worker_pid": os.getpid(),
            "model_load_count": 1,
            "protocol_fixture": True,
            "runtime_provenance": self.runtime_provenance,
            "runtime_resolution": self.runtime_resolution,
            "hardware_receipt": self.hardware_receipt.model_dump(mode="json"),
        }

    def infer(
        self,
        request: WorkerRequest,
        request_index: int,
    ) -> tuple[Path, dict[str, Any], list[str]]:
        self.request_count = request_index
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
        return (
            output_path,
            {
                "worker": "pillow-reference-persistent",
                "protocol_fixture": True,
                "worker_pid": os.getpid(),
                "persistent_request_index": request_index,
                "model_load_count": 1,
            },
            ["Persistent protocol fixture only; not a learned SR engine."],
        )

    def close(self) -> None:
        return None


def _infer(
    engine: ReferencePersistentEngine,
    request: WorkerRequest,
    request_index: int,
) -> tuple[Path, dict[str, Any], list[str]]:
    return engine.infer(request, request_index)


def main() -> None:
    run_persistent_worker(
        PersistentWorkerCallbacks(
            load=ReferencePersistentEngine,
            infer=_infer,
            ready_metrics=lambda engine: engine.metrics(),
            close=lambda engine: engine.close(),
            request_index=lambda _engine, attempts: attempts,
            load_twice_message="model was loaded more than once",
            run_before_load_message="run received before load",
        ),
        input_lines=sys.stdin,
        emit=_emit,
    )


if __name__ == "__main__":
    main()
