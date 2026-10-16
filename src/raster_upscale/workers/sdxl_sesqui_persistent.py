"""Pinned, offline SDXL/Sesqui experiment. No product registration or CPU fallback."""

from __future__ import annotations

import gc
import hashlib
import importlib.metadata
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from raster_upscale.image.io import sha256_file
from raster_upscale.manifests.schema import ModelAssetRole, ModelManifest
from raster_upscale.measurement import BackendFamily, ReceiptScope, collect_hardware_receipt
from raster_upscale.models.provenance import fingerprint_path, runtime_provenance_payload
from raster_upscale.workers.persistent import PersistentWorkerCallbacks, run_persistent_worker
from raster_upscale.workers.protocol import (
    PersistentCommand,
    WorkerRequest,
    runtime_resolution_payload,
)
from raster_upscale.workers.sd_latent_x2_persistent import verify_assets

MODEL_ID = "sdxl-sesqui-x2"
SCALE = 0.13025
VERSIONS = {
    "torch": "2.13.0",
    "diffusers": "0.35.1",
    "transformers": "4.57.1",
    "accelerate": "1.10.1",
    "safetensors": "0.6.2",
    "huggingface-hub": "0.36.0",
}


def validate_parameters(parameters: dict[str, Any]) -> tuple[str, float | None]:
    if set(parameters) != {"arm", "strength", "steps"}:
        raise ValueError("exactly arm, strength and steps are required")
    arm, strength, steps = (parameters[k] for k in ("arm", "strength", "steps"))
    if arm not in {"sesqui", "bicubic", "sesqui_no_refine"}:
        raise ValueError("unknown creative-detail arm")
    if isinstance(steps, bool) or not isinstance(steps, int) or steps != 30:
        raise ValueError("exactly 30 nominal steps required")
    if isinstance(strength, bool) or strength not in (0.2, 0.35):
        raise ValueError("strength must be 0.20 or 0.35")
    return arm, None if arm == "sesqui_no_refine" else float(strength)


def validate_vae(config: Any) -> None:
    def value(name: str, default: Any = None) -> Any:
        return (
            config.get(name, default)
            if isinstance(config, dict)
            else getattr(config, name, default)
        )

    if (
        value("latent_channels") != 4
        or value("scaling_factor") != SCALE
        or len(value("block_out_channels", [])) != 4
        or value("force_upcast", True) is not True
        or value("latents_mean") is not None
        or value("latents_std") is not None
    ):
        raise ValueError("incompatible SDXL VAE normalization or geometry")


def resolve_device(torch: Any, device: str | None, dtype: str | None) -> str:
    if dtype != "fp32":
        raise ValueError("creative-detail requires explicit fp32")
    available = (device == "mps" and torch.backends.mps.is_available()) or (
        device == "cuda" and torch.cuda.is_available()
    )
    if not available:
        raise ValueError("explicit available mps or cuda required; no CPU fallback")
    return str(device)


def validate_request(request: WorkerRequest) -> tuple[Image.Image, Path]:
    g = request.geometry
    if (
        not 256 <= g.source_width <= 512
        or not 256 <= g.source_height <= 512
        or g.source_width % 32
        or g.source_height % 32
        or (g.target_width, g.target_height) != (2 * g.source_width, 2 * g.source_height)
        or (g.effective_scale_x, g.effective_scale_y) != (2, 2)
    ):
        raise ValueError("requires 256..512 input multiples of 32 and exact 2x; no resize/padding")
    if request.seed is None or isinstance(request.seed, bool) or not 0 <= request.seed < 2**32:
        raise ValueError("explicit uint32 case seed required")
    root = Path(request.run_directory).resolve(strict=True)
    output = Path(request.output_path).resolve()
    source = Path(request.input_path).resolve(strict=True)
    if not output.is_relative_to(root) or output == source or output.suffix.lower() != ".png":
        raise ValueError("output must be a new PNG inside the run directory")
    if output.exists():
        raise ValueError("output already exists")
    with Image.open(source) as image:
        if image.mode != "RGB" or getattr(image, "n_frames", 1) != 1:
            raise ValueError("only single-frame RGB8 sources are supported; no alpha/16-bit")
        if image.size != (g.source_width, g.source_height):
            raise ValueError("source dimensions differ from request")
        if image.getexif().get(274, 1) != 1:
            raise ValueError("source orientation must be normalized in corpus preparation")
        return image.copy(), output


def enlarge_latent(torch: Any, raw: Any, resizer: Any, arm: str) -> Any:
    scaled = raw * SCALE
    target = (raw.shape[-2] * 2, raw.shape[-1] * 2)
    if arm == "bicubic":
        return torch.nn.functional.interpolate(
            scaled, size=target, mode="bicubic", align_corners=False
        )
    return resizer(scaled, target)


def tensor_hash(tensor: Any) -> str:
    return hashlib.sha256(tensor.detach().float().cpu().contiguous().numpy().tobytes()).hexdigest()


class CreativeDetailEngine:
    def __init__(self, command: PersistentCommand) -> None:
        self.parameters = dict(command.parameters)
        self.arm, self.strength = validate_parameters(self.parameters)
        if command.model_id != MODEL_ID or not command.model_path:
            raise ValueError("pinned SDXL/Sesqui model path required")
        self.manifest = ModelManifest.model_validate(command.manifest)
        if self.manifest.id != MODEL_ID:
            raise ValueError("manifest id mismatch")
        checkpoint = Path(command.model_path).resolve(strict=True)
        if (
            checkpoint.name != "diffusion_pytorch_model.safetensors"
            or checkpoint.parent.name != "unet"
        ):
            raise ValueError("model_path must identify the locked unet checkpoint")
        self.root = checkpoint.parent.parent
        assets = verify_assets(self.root, self.manifest)
        validate_vae(json.loads((self.root / "vae/config.json").read_text()))
        for name, expected in VERSIONS.items():
            if importlib.metadata.version(name) != expected:
                raise ValueError(f"{name}=={expected} required")
        if os.environ.get("PYTORCH_ENABLE_MPS_FALLBACK", "0") != "0":
            raise ValueError("MPS CPU fallback must be disabled before torch import")
        os.environ.update(
            PYTORCH_ENABLE_MPS_FALLBACK="0",
            HF_HUB_OFFLINE="1",
            TRANSFORMERS_OFFLINE="1",
            HF_HUB_DISABLE_TELEMETRY="1",
        )
        import torch

        self.torch = torch
        self.device = resolve_device(torch, command.device, command.dtype)
        self.pipe: Any = None
        self.vae: Any = None
        self.resizer: Any = None
        self.embeddings: Any = None
        self.request_count = 0
        self.weights_loaded = False
        self.load_seconds = 0.0
        self.runtime_resolution = runtime_resolution_payload(
            command.manifest, provider=f"torch-{self.device}", device=self.device, dtype="fp32"
        )
        self.hardware_receipt = collect_hardware_receipt(
            scope=ReceiptScope.EXECUTION,
            backend_family=BackendFamily(self.device),
            runtime_id=self.manifest.runtime.id,
            framework=self.manifest.runtime.framework,
            provider=f"torch-{self.device}",
            requested_device=self.device,
            resolved_device=self.device,
            requested_dtype="fp32",
            resolved_dtype="fp32",
            torch_module=torch,
        )
        distribution = importlib.metadata.distribution("diffusers")
        assets.append(
            fingerprint_path(
                Path(str(distribution.locate_file("diffusers"))),
                asset_id="implementation-code",
                role=ModelAssetRole.CODE,
                source="https://github.com/huggingface/diffusers",
                revision="v0.35.1",
            )
        )
        assets.append(
            fingerprint_path(
                Path(__file__),
                asset_id="lab-worker-code",
                role=ModelAssetRole.CODE,
                source="raster-upscale-package",
                revision="0.5.0",
            )
        )
        self.provenance = runtime_provenance_payload(
            assets=assets,
            packages=tuple(VERSIONS),
            extra_environment={
                "engine": MODEL_ID,
                "offline": True,
                "phase_storage": "cpu",
                "inference_device": self.device,
            },
        )

    def synchronize(self) -> None:
        getattr(self.torch, self.device).synchronize()

    def release(self, module: Any) -> None:
        module.to("cpu")
        self.synchronize()
        gc.collect()
        getattr(self.torch, self.device).empty_cache()

    def load_weights(self) -> None:
        if self.weights_loaded:
            return
        from diffusers import (  # type: ignore[import-not-found]
            AutoencoderKL,
            EulerDiscreteScheduler,
            StableDiffusionXLImg2ImgPipeline,
        )
        from safetensors.torch import load_file

        started = time.perf_counter()
        # All Python sources in this package were fingerprinted before import.
        package_root = self.root / "sesqui"
        sys.path.insert(0, str(package_root))
        try:
            import sesqui_lsr  # type: ignore[import-not-found]

            if not Path(sesqui_lsr.__file__).resolve().is_relative_to(package_root):
                raise ValueError("unexpected cached Sesqui import")
            self.resizer = sesqui_lsr.LatentUpscaler(in_channels=4).eval().requires_grad_(False)
            self.resizer.load_state_dict(
                load_file(str(package_root / "models/upscaler_SDXL.safetensors"))
            )
        finally:
            sys.path.pop(0)
        options = {
            "local_files_only": True,
            "use_safetensors": True,
            "torch_dtype": self.torch.float32,
        }
        if self.strength is None:
            # E must never instantiate UNet or text encoders.
            self.vae = AutoencoderKL.from_pretrained(str(self.root), subfolder="vae", **options)
        else:
            execution_device = self.torch.device(self.device)

            class PhasePipeline(StableDiffusionXLImg2ImgPipeline):  # type: ignore[misc]
                @property
                def _execution_device(self) -> Any:
                    # Modules deliberately live on CPU between GPU phases.
                    return execution_device

            self.pipe = PhasePipeline.from_pretrained(
                str(self.root), add_watermarker=False, **options
            )
            self.pipe.scheduler = EulerDiscreteScheduler.from_pretrained(
                str(self.root), subfolder="scheduler", local_files_only=True
            )
            self.pipe.set_progress_bar_config(disable=True)
            self.pipe.enable_attention_slicing("auto")
            self.pipe.text_encoder.to(self.device)
            self.pipe.text_encoder_2.to(self.device)
            with self.torch.inference_mode():
                prompt, _, pooled, _ = self.pipe.encode_prompt(
                    prompt="", device=execution_device, do_classifier_free_guidance=False
                )
                self.embeddings = (prompt.cpu(), pooled.cpu())
            self.synchronize()
            # The prompt is fixed for the entire study; these modules are no longer needed.
            self.pipe.register_modules(text_encoder=None, text_encoder_2=None)
            gc.collect()
            getattr(self.torch, self.device).empty_cache()
            self.vae = self.pipe.vae
        validate_vae(self.vae.config)
        self.vae.eval().requires_grad_(False)
        self.synchronize()
        self.load_seconds = time.perf_counter() - started
        self.weights_loaded = True

    def metrics(self) -> dict[str, Any]:
        return {
            "engine": MODEL_ID,
            "research_only": True,
            "actual_dtype": "fp32",
            "runtime_resolution": self.runtime_resolution,
            "runtime_provenance": self.provenance,
            "hardware_receipt": self.hardware_receipt.model_dump(mode="json"),
            "weights_loaded": self.weights_loaded,
            "model_load_seconds": self.load_seconds,
        }

    def refine(self, latent: Any, seed: int, size: tuple[int, int], metrics: dict[str, Any]) -> Any:
        if self.strength is None:
            metrics.update(noise_sha256=None, noise_additions=0, timesteps=[], effective_steps=0)
            return latent
        self.pipe.unet.to(self.device)
        original_add_noise = self.pipe.scheduler.add_noise
        noises: list[str] = []
        times: list[float] = []

        def observe_noise(original: Any, noise: Any, timesteps: Any) -> Any:
            noises.append(tensor_hash(noise))
            return original_add_noise(original, noise, timesteps)

        def step_end(
            _pipe: Any, _index: int, timestep: Any, values: dict[str, Any]
        ) -> dict[str, Any]:
            times.append(float(timestep))
            return values

        self.pipe.scheduler.add_noise = observe_noise
        try:
            prompt, pooled = (value.to(self.device) for value in self.embeddings)
            result = self.pipe(
                image=latent,
                prompt_embeds=prompt,
                pooled_prompt_embeds=pooled,
                guidance_scale=1.0,
                strength=self.strength,
                num_inference_steps=30,
                generator=self.torch.Generator(device="cpu").manual_seed(seed),
                original_size=size,
                target_size=size,
                crops_coords_top_left=(0, 0),
                output_type="latent",
                callback_on_step_end=step_end,
            ).images
            expected_steps = 6 if self.strength == 0.2 else 10
            if len(times) != expected_steps or len(noises) != 1:
                raise ValueError("unexpected noise additions or effective denoising steps")
            metrics.update(
                noise_sha256=noises[0],
                noise_additions=1,
                timesteps=times,
                effective_steps=len(times),
            )
            return result
        finally:
            self.pipe.scheduler.add_noise = original_add_noise
            self.release(self.pipe.unet)

    def infer(self, request: WorkerRequest) -> tuple[Path, dict[str, Any], list[str]]:
        if (
            request.model_id != MODEL_ID
            or request.parameters != self.parameters
            or request.device != self.device
            or request.dtype != "fp32"
        ):
            raise ValueError("request differs from loaded engine contract")
        image, output = validate_request(request)
        assert request.seed is not None
        source_hash = sha256_file(Path(request.input_path))
        self.load_weights()  # Geometry and format have already passed; no heavy load for bad input.
        torch = self.torch
        started = time.perf_counter()
        metrics: dict[str, Any] = {
            "arm": self.arm,
            "requested_parameters": self.parameters,
            "effective_strength": self.strength,
            "nominal_steps": 30,
            "seed": request.seed,
            "rng_device": "cpu",
            "source_sha256": source_hash,
            "scaling_factor": SCALE,
            "guidance_scale": 1.0,
            "prompt": "",
            "input_resized": False,
            "output_resized": False,
            "padding": False,
            "tiling": False,
            "attention_slicing": "auto",
            "phases": {},
            "original_size": [image.height * 2, image.width * 2],
            "target_size": [image.height * 2, image.width * 2],
        }
        if self.device == "cuda":
            torch.cuda.reset_peak_memory_stats()
        with torch.inference_mode():
            pixels = torch.from_numpy(np.asarray(image).copy()).permute(2, 0, 1).unsqueeze(0)
            pixels = pixels.to(device=self.device, dtype=torch.float32) / 127.5 - 1.0
            self.vae.to(self.device)
            self.synchronize()
            phase = time.perf_counter()
            raw = self.vae.encode(pixels).latent_dist.mode()
            if tuple(raw.shape) != (1, 4, image.height // 8, image.width // 8):
                raise ValueError("unexpected VAE latent geometry")
            self.resizer.to(self.device)
            latent = enlarge_latent(torch, raw, self.resizer, self.arm)
            metrics["latent_shape"] = list(latent.shape)
            metrics["phases"]["encode_resize"] = {
                "device": str(latent.device),
                "dtype": str(latent.dtype),
            }
            del raw, pixels
            self.synchronize()
            metrics["phases"]["encode_resize"]["seconds"] = time.perf_counter() - phase
            self.release(self.vae)
            self.release(self.resizer)
            phase = time.perf_counter()
            latent = self.refine(
                latent, int(request.seed), (image.height * 2, image.width * 2), metrics
            )
            self.synchronize()
            metrics["phases"]["refine"] = {
                "device": str(latent.device),
                "dtype": str(latent.dtype),
                "seconds": time.perf_counter() - phase,
                "denoiser_loaded": self.pipe is not None,
            }
            self.vae.to(self.device)
            phase = time.perf_counter()
            decoded = self.vae.decode(latent / SCALE, return_dict=False)[0]
            if not bool(torch.isfinite(decoded).all()):
                raise ValueError("non-finite decoded pixels")
            if tuple(decoded.shape) != (1, 3, image.height * 2, image.width * 2):
                raise ValueError("unexpected output geometry; no corrective resize")
            self.synchronize()
            metrics["phases"]["decode"] = {
                "device": str(decoded.device),
                "dtype": str(decoded.dtype),
                "seconds": time.perf_counter() - phase,
            }
            array = (decoded / 2 + 0.5).clamp(0, 1).cpu().permute(0, 2, 3, 1).numpy()[0]
            result = Image.fromarray((array * 255).round().astype(np.uint8))
            del decoded, latent
            self.release(self.vae)
        if any(row["device"].split(":")[0] != self.device for row in metrics["phases"].values()):
            raise ValueError("an inference phase ran on the wrong device")
        output.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(dir=output.parent, suffix=".png")
        os.close(fd)
        try:
            result.save(temporary, format="PNG")
            if sha256_file(Path(request.input_path)) != source_hash:
                raise ValueError("source changed during inference")
            os.link(temporary, output)  # Publish only complete pixels, never replace an old output.
        finally:
            Path(temporary).unlink(missing_ok=True)
        self.request_count += 1
        metrics.update(
            worker_inference_seconds=time.perf_counter() - started,
            model_load_seconds=self.load_seconds,
            output_sha256=sha256_file(output),
            actual_dtype="fp32",
            persistent_request_index=self.request_count,
        )
        if self.device == "mps":
            metrics.update(
                mps_current_allocated_bytes=torch.mps.current_allocated_memory(),
                mps_driver_allocated_bytes=torch.mps.driver_allocated_memory(),
            )
        else:
            metrics["gpu_peak_memory_bytes"] = torch.cuda.max_memory_allocated()
        return output, metrics, ["Research generative detail; no quality or identity guarantee."]

    def close(self) -> None:
        self.pipe = self.vae = self.resizer = self.embeddings = None
        gc.collect()
        getattr(self.torch, self.device).empty_cache()


def main() -> None:
    run_persistent_worker(
        PersistentWorkerCallbacks(
            load=CreativeDetailEngine,
            infer=lambda engine, request, _index: engine.infer(request),
            ready_metrics=lambda engine: engine.metrics(),
            close=lambda engine: engine.close(),
            request_index=lambda engine, _attempts: engine.request_count,
            load_twice_message="creative detail load called twice",
            run_before_load_message="run before creative detail load",
        )
    )


if __name__ == "__main__":
    main()
