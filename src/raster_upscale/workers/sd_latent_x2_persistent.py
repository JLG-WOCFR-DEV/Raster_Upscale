"""Offline, image-conditioned x2 diffusion prototype (external Lab manifest only)."""
from __future__ import annotations

import importlib.metadata
import os
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from raster_upscale.image.io import save_with_source_metadata, sha256_file
from raster_upscale.manifests.schema import ModelAssetRole, ModelManifest
from raster_upscale.measurement import BackendFamily, ReceiptScope, collect_hardware_receipt
from raster_upscale.models.provenance import fingerprint_path, runtime_provenance_payload
from raster_upscale.models.security import scan_safetensors_file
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


def verify_assets(directory: Path, manifest: ModelManifest) -> list[dict[str, Any]]:
    """Verify configs/tokenizer as well as weights before constructing a pipeline."""
    root = directory.resolve(strict=True)
    if not manifest.assets or not root.is_dir():
        raise ValueError("a pinned multi-asset model directory is required")
    fingerprints = []
    for asset in manifest.assets:
        if not asset.filename or not asset.sha256 or not asset.size_bytes:
            raise ValueError(f"unlocked asset: {asset.id}")
        path = (root / asset.filename).resolve(strict=True)
        if not path.is_relative_to(root):
            raise ValueError(f"asset escapes model directory: {asset.id}")
        if path.stat().st_size != asset.size_bytes or sha256_file(path) != asset.sha256:
            raise ValueError(f"asset integrity mismatch: {asset.id}")
        if asset.serialization == "safetensors":
            scan_safetensors_file(path)
        elif asset.serialization != "other":
            raise ValueError("only safetensors and pinned configuration files are allowed")
        fingerprints.append(fingerprint_path(
            path, asset_id=asset.id, role=asset.role,
            source=asset.source, revision=asset.revision,
        ))
    return fingerprints


def validate_geometry(request: WorkerRequest) -> None:
    g = request.geometry
    if min(g.source_width, g.source_height) < 64 or (
        g.source_width % 8 or g.source_height % 8
    ):
        raise ValueError("latent x2 requires input dimensions >=64 and divisible by 8")
    if (g.target_width, g.target_height) != (2 * g.source_width, 2 * g.source_height):
        raise ValueError("latent x2 requires exact 2x geometry; resizing is forbidden")


def pad_for_unet(image: Image.Image) -> tuple[Image.Image, tuple[int, int]]:
    # VAE /8, latent upscale x2, then three UNet /2 levels require input /32.
    right, bottom = (-image.width) % 32, (-image.height) % 32
    if not (right or bottom):
        return image, (0, 0)
    pixels = np.pad(np.asarray(image), ((0, bottom), (0, right), (0, 0)), mode="edge")
    return Image.fromarray(pixels), (right, bottom)


def resolve_device(torch: Any, device: str | None, dtype: str | None) -> tuple[str, str]:
    if device == "mps" and torch.backends.mps.is_available():
        if dtype not in {None, "auto", "fp32"}:
            raise ValueError("MPS prototype accepts fp32 only")
        return "mps", "fp32"
    if device == "cuda" and torch.cuda.is_available():
        if dtype not in {None, "auto", "fp32", "fp16"}:
            raise ValueError("CUDA prototype accepts fp32 or fp16")
        return "cuda", "fp32" if dtype in {None, "auto"} else dtype
    raise ValueError("explicit available mps or cuda device required; no CPU fallback")


class LatentX2Engine:
    def __init__(self, command: PersistentCommand) -> None:
        if command.model_id != "sd-latent-x2" or not command.model_path:
            raise ValueError("sd-latent-x2 requires its pinned model directory")
        self.manifest = ModelManifest.model_validate(command.manifest)
        checkpoint = Path(command.model_path).resolve(strict=True)
        if checkpoint.name != "diffusion_pytorch_model.safetensors" or checkpoint.parent.name != "unet":
            raise ValueError("model_path must identify the pinned unet checkpoint")
        self.root = checkpoint.parent.parent
        assets = verify_assets(self.root, self.manifest)
        for name, expected in {"diffusers": "0.35.1", "transformers": "4.57.1"}.items():
            if importlib.metadata.version(name) != expected:
                raise ValueError(f"{name}=={expected} required by this experiment")
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
        import torch
        from diffusers import StableDiffusionLatentUpscalePipeline  # type: ignore[import-not-found]

        self.torch = torch
        self.device, self.dtype = resolve_device(torch, command.device, command.dtype)
        self.parameters = dict(command.parameters)
        self.steps = int(self.parameters.get("steps", 20))
        if not 1 <= self.steps <= 75:
            raise ValueError("steps must be in [1, 75]")
        self.seed = command.seed if command.seed is not None else 2026092001
        self.request_count = 0
        self.runtime_resolution = runtime_resolution_payload(
            command.manifest, provider=f"torch-{self.device}",
            device=self.device, dtype=self.dtype,
        )
        self.hardware_receipt = collect_hardware_receipt(
            scope=ReceiptScope.EXECUTION, backend_family=BackendFamily(self.device),
            runtime_id=self.manifest.runtime.id, framework=self.manifest.runtime.framework,
            provider=f"torch-{self.device}", requested_device=command.device or "auto",
            resolved_device=self.device, requested_dtype=command.dtype or "auto",
            resolved_dtype=self.dtype, torch_module=torch,
        )
        started = time.perf_counter()
        self.pipe = StableDiffusionLatentUpscalePipeline.from_pretrained(
            str(self.root), local_files_only=True, use_safetensors=True,
            torch_dtype=torch.float32 if self.dtype == "fp32" else torch.float16,
        ).to(self.device)
        self.pipe.set_progress_bar_config(disable=True)
        self.synchronize()
        self.load_seconds = time.perf_counter() - started
        assets.extend([
            fingerprint_path(
                Path(str(sys.modules["diffusers"].__file__)).parent,
                asset_id="implementation-code", role=ModelAssetRole.CODE,
                source="https://github.com/huggingface/diffusers", revision="v0.35.1",
            ),
            fingerprint_path(
                Path(__file__), asset_id="lab-worker-code", role=ModelAssetRole.CODE,
                source="raster-upscale-package", revision="raster-upscale-0.5.0",
            ),
        ])
        self.provenance = runtime_provenance_payload(
            assets=assets,
            packages=("torch", "diffusers", "transformers", "accelerate", "safetensors"),
            extra_environment={"engine": "sd-latent-x2", "offline": True},
        )

    def synchronize(self) -> None:
        getattr(self.torch, self.device).synchronize()

    def metrics(self) -> dict[str, Any]:
        return {
            "engine": "sd-latent-x2", "research_only": True,
            "model_load_count": 1, "model_load_seconds": self.load_seconds,
            "actual_dtype": self.dtype, "runtime_resolution": self.runtime_resolution,
            "runtime_provenance": self.provenance,
            "hardware_receipt": self.hardware_receipt.model_dump(mode="json"),
        }

    def infer(self, request: WorkerRequest) -> tuple[Path, dict[str, Any], list[str]]:
        validate_geometry(request)
        if request.parameters != self.parameters:
            raise ValueError("parameters differ from the loaded experiment")
        seed = request.seed if request.seed is not None else self.seed
        # CPU generator is supported by Diffusers' randn_tensor on MPS and CUDA.
        generator = self.torch.Generator(device="cpu").manual_seed(seed)
        input_path, output_path = Path(request.input_path), Path(request.output_path)
        with Image.open(input_path) as source:
            if source.mode != "RGB":
                raise ValueError("prototype input must be RGB")
            if source.size != (request.geometry.source_width, request.geometry.source_height):
                raise ValueError("source dimensions differ from request")
            image, padding = pad_for_unet(source.copy())
        self.synchronize()
        if self.device == "cuda":
            self.torch.cuda.reset_peak_memory_stats()
        started = time.perf_counter()
        with self.torch.inference_mode():
            result = self.pipe(
                image=image, prompt="", guidance_scale=0.0,
                num_inference_steps=self.steps, generator=generator,
            ).images[0]
        self.synchronize()
        seconds = time.perf_counter() - started
        if result.size != (2 * image.width, 2 * image.height):
            raise ValueError("pipeline returned unexpected dimensions; output not resized")
        if padding != (0, 0):
            result = result.crop((0, 0, request.geometry.target_width, request.geometry.target_height))
        save_with_source_metadata(result, input_path, output_path)
        self.request_count += 1
        metrics: dict[str, Any] = {
            "worker_inference_seconds": seconds, "steps": self.steps,
            "guidance_scale": 0.0, "prompt": "", "seed": seed,
            "actual_dtype": self.dtype, "persistent_request_index": self.request_count,
            "input_resized": False, "output_resized": False,
            "rng_device": "cpu", "research_only": True,
            "input_edge_padding_right_bottom": list(padding),
            "output_padding_crop_right_bottom": [2 * n for n in padding],
        }
        if self.device == "cuda":
            metrics["gpu_peak_memory_bytes"] = self.torch.cuda.max_memory_allocated()
        else:
            # MPS exposes current allocation, not a peak counter. Never label it a peak.
            metrics["mps_current_allocated_bytes"] = self.torch.mps.current_allocated_memory()
            metrics["mps_driver_allocated_bytes"] = self.torch.mps.driver_allocated_memory()
        return output_path, metrics, [
            "Experimental latent diffusion; details and letters may change. "
            "A seed does not establish cross-device pixel equality."
        ]

    def close(self) -> None:
        del self.pipe
        getattr(self.torch, self.device).empty_cache()


def main() -> None:
    run_persistent_worker(
        PersistentWorkerCallbacks(
            load=LatentX2Engine,
            infer=lambda engine, request, _index: engine.infer(request),
            ready_metrics=lambda engine: engine.metrics(),
            close=lambda engine: engine.close(),
            request_index=lambda engine, _attempts: engine.request_count,
            load_twice_message="latent x2 was asked to load twice",
            run_before_load_message="run before latent x2 load",
        ), input_lines=sys.stdin, emit=emit_persistent_event,
    )


if __name__ == "__main__":
    main()
