from __future__ import annotations

import os
import random
import subprocess
import sys
import time
import traceback
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
from PIL import Image

from raster_upscale.image.io import save_with_source_metadata
from raster_upscale.manifests.schema import ModelAssetRole
from raster_upscale.models.provenance import (
    fingerprint_environment,
    fingerprint_path,
    runtime_provenance_payload,
)
from raster_upscale.workers.protocol import (
    PersistentCommand,
    PersistentEvent,
    WorkerError,
    WorkerRequest,
    WorkerResponse,
    WorkerStatus,
    decode_persistent_command,
    encode_persistent_message,
    read_request,
    runtime_resolution_payload,
    write_response,
)


class PiSAConfigurationError(RuntimeError):
    """Raised when the isolated PiSA-SR environment is incomplete."""


class PiSAEngine:
    """Thin persistent bridge around the upstream PiSA-SR evaluation class.

    This module deliberately imports Torch and the upstream repository only inside the
    isolated worker process. Raster_Upscale's core environment therefore remains independent
    from PiSA-SR's old, tightly pinned research dependencies.
    """

    def __init__(self, command: PersistentCommand) -> None:
        if command.device not in {"cuda", "auto"}:
            raise PiSAConfigurationError("the upstream PiSA-SR implementation requires CUDA")

        self.repo = _required_directory("RASTER_UPSCALE_PISASR_REPO")
        self.sd21 = _required_directory("RASTER_UPSCALE_PISASR_SD21")
        self.checkpoint = _checkpoint_path(command)
        self.parameters = dict(command.parameters)
        self.seed = command.seed if command.seed is not None else 42
        self.expected_revision = str(
            command.manifest.get("model", {})
            .get("implementation", {})
            .get("revision")
            or ""
        )
        self.actual_revision = _git_revision(self.repo)
        if (
            self.expected_revision
            and self.expected_revision not in {"main", "master"}
            and self.actual_revision
            and not self.actual_revision.startswith(self.expected_revision)
            and os.environ.get("RASTER_UPSCALE_ALLOW_UNPINNED_PISASR") != "1"
        ):
            raise PiSAConfigurationError(
                "PiSA-SR checkout revision mismatch: "
                f"expected {self.expected_revision}, got {self.actual_revision}. "
                "Set RASTER_UPSCALE_ALLOW_UNPINNED_PISASR=1 only for an intentional experiment."
            )

        sys.path.insert(0, str(self.repo))
        os.chdir(self.repo)
        try:
            import torch
            import torchvision.transforms.functional as tv_functional
            from pisasr import PiSASR_eval
            from src.my_utils.wavelet_color_fix import adain_color_fix, wavelet_color_fix
            from torchvision import transforms
        except Exception as exc:
            raise PiSAConfigurationError(
                "Could not import the pinned PiSA-SR environment. Run the setup script and "
                f"verify its dependencies: {type(exc).__name__}: {exc}"
            ) from exc

        if not torch.cuda.is_available():
            raise PiSAConfigurationError("CUDA is not available inside the PiSA-SR environment")

        self.torch = torch
        self.tv_functional = tv_functional
        self.transforms = transforms
        self.adain_color_fix = adain_color_fix
        self.wavelet_color_fix = wavelet_color_fix
        self.device_name = torch.cuda.get_device_name(0)
        self.requested_dtype = command.dtype or "auto"
        self.dtype_name = _resolve_precision(command.dtype)
        self.runtime_resolution = runtime_resolution_payload(
            command.manifest,
            provider="torch-cuda",
            device="cuda",
            dtype=self.dtype_name,
        )
        self.args = _build_upstream_args(
            self.sd21,
            self.checkpoint,
            self.parameters,
            precision=self.dtype_name,
            seed=self.seed,
        )
        _seed_everything(torch, self.seed)
        torch.cuda.reset_peak_memory_stats()
        started = time.perf_counter()
        self.model = PiSASR_eval(self.args)
        self.model.set_eval()
        torch.cuda.synchronize()
        self.load_seconds = time.perf_counter() - started
        self.request_count = 0
        try:
            self.runtime_provenance = runtime_provenance_payload(
                assets=[
                    fingerprint_path(
                        self.repo,
                        asset_id="implementation-code",
                        role=ModelAssetRole.CODE,
                        source="https://github.com/csslc/PiSA-SR",
                        revision=self.actual_revision,
                    ),
                    fingerprint_path(
                        self.checkpoint,
                        asset_id="checkpoint",
                        role=ModelAssetRole.CHECKPOINT,
                        source="official-project-links",
                    ),
                    fingerprint_path(
                        self.sd21,
                        asset_id="base-model-1",
                        role=ModelAssetRole.BASE_MODEL,
                        source="stabilityai/stable-diffusion-2-1-base",
                        revision=_resolved_model_revision(self.sd21),
                    ),
                ],
                packages=(
                    "torch",
                    "torchvision",
                    "diffusers",
                    "transformers",
                    "numpy",
                    "Pillow",
                ),
                extra_environment={
                    "engine": "pisasr",
                    "cuda": str(torch.version.cuda),
                    "driver": _cuda_driver_version(),
                    "device": self.device_name,
                },
            )
        except (OSError, ValueError, AttributeError) as exc:
            self.runtime_provenance = {
                "assets": [],
                "environment": fingerprint_environment(
                    packages=("torch", "torchvision", "diffusers", "transformers")
                ).model_dump(mode="json"),
                "error": f"{type(exc).__name__}: {exc}",
            }

    def metrics(self) -> dict[str, Any]:
        return {
            "engine": "pisasr-upstream-bridge",
            "repository_revision": self.actual_revision,
            "checkpoint": str(self.checkpoint),
            "sd21": str(self.sd21),
            "device": self.device_name,
            "precision": self.dtype_name,
            "requested_dtype": self.requested_dtype,
            "actual_dtype": self.dtype_name,
            "model_load_seconds": round(self.load_seconds, 6),
            "adjustment_mode": "default" if self.args.default else "adjustable",
            "lambda_pix": float(self.args.lambda_pix),
            "lambda_sem": float(self.args.lambda_sem),
            "runtime_provenance": self.runtime_provenance,
            "runtime_resolution": self.runtime_resolution,
        }

    def infer(self, request: WorkerRequest) -> tuple[Path, dict[str, Any], list[str]]:
        if request.geometry.target_width != request.geometry.source_width * 4 or (
            request.geometry.target_height != request.geometry.source_height * 4
        ):
            raise ValueError(
                "PiSA-SR benchmark slot is fixed to native 4x geometry; "
                f"received {request.geometry.source_width}×{request.geometry.source_height} → "
                f"{request.geometry.target_width}×{request.geometry.target_height}"
            )

        torch = self.torch
        _seed_everything(torch, request.seed if request.seed is not None else self.seed)
        torch.cuda.reset_peak_memory_stats()
        wall_started = time.perf_counter()
        input_path = Path(request.input_path)
        output_path = Path(request.output_path)
        input_image = Image.open(input_path).convert("RGB")
        original_width, original_height = input_image.size
        upscale = 4
        process_size = int(self.args.process_size)
        resize_flag = False

        if original_width < process_size // upscale or original_height < process_size // upscale:
            scale = (process_size // upscale) / min(original_width, original_height)
            input_image = input_image.resize(
                (int(scale * original_width), int(scale * original_height))
            )
            resize_flag = True

        # Keep the upstream evaluation preprocessing exact: pre-upscale first, then make
        # dimensions divisible by eight before VAE encoding.
        input_image = input_image.resize(
            (input_image.size[0] * upscale, input_image.size[1] * upscale)
        )
        new_width = input_image.width - input_image.width % 8
        new_height = input_image.height - input_image.height % 8
        input_image = input_image.resize(
            (new_width, new_height),
            Image.Resampling.LANCZOS,
        )

        with torch.no_grad():
            control = (
                self.tv_functional.to_tensor(input_image).unsqueeze(0).cuda() * 2 - 1
            )
            model_seconds, output_tensor = self.model(
                self.args.default,
                control,
                prompt=str(self.parameters.get("prompt", "")),
            )

        output_tensor = torch.clip(output_tensor * 0.5 + 0.5, 0, 1)
        output_image = self.transforms.ToPILImage()(output_tensor[0].cpu())
        color_fix = str(self.parameters.get("color_fix", "wavelet"))
        if color_fix == "adain":
            output_image = self.adain_color_fix(target=output_image, source=input_image)
        elif color_fix == "wavelet":
            output_image = self.wavelet_color_fix(target=output_image, source=input_image)

        target_size = (request.geometry.target_width, request.geometry.target_height)
        if resize_flag or output_image.size != target_size:
            output_image = output_image.resize(target_size, Image.Resampling.LANCZOS)
        save_with_source_metadata(output_image, input_path, output_path)
        torch.cuda.synchronize()
        self.request_count += 1
        wall_seconds = time.perf_counter() - wall_started
        metrics = {
            "upstream_inference_seconds": round(float(model_seconds), 6),
            "worker_wall_seconds": round(wall_seconds, 6),
            "gpu_peak_memory_mb": round(
                torch.cuda.max_memory_allocated() / (1024 * 1024), 3
            ),
            "persistent_request_index": self.request_count,
            "input_was_pre_enlarged": resize_flag,
            "color_fix": color_fix,
            "requested_dtype": self.requested_dtype,
            "actual_dtype": self.dtype_name,
            "process_size": process_size,
            "latent_tiled_size": int(self.args.latent_tiled_size),
            "latent_tiled_overlap": int(self.args.latent_tiled_overlap),
            "vae_encoder_tiled_size": int(self.args.vae_encoder_tiled_size),
            "vae_decoder_tiled_size": int(self.args.vae_decoder_tiled_size),
        }
        warnings = [
            "PiSA-SR uses the upstream CUDA-only evaluation path and its original image "
            "preprocessing; compare the normalized input and output manifests before judging it."
        ]
        return output_path, metrics, warnings

    def close(self) -> None:
        model = getattr(self, "model", None)
        if model is not None:
            del self.model
        self.torch.cuda.empty_cache()


def _emit(event: PersistentEvent) -> None:
    print(encode_persistent_message(event), flush=True)


def _run_request(
    engine: PiSAEngine,
    request_path: Path,
    response_path: Path,
    request_id: str,
) -> WorkerStatus:
    try:
        request = read_request(request_path)
        if request.request_id != request_id:
            raise ValueError("worker request_id does not match persistent command")
        output_path, metrics, warnings = engine.infer(request)
        write_response(
            response_path,
            WorkerResponse(
                protocol_version=2,
                request_id=request_id,
                status=WorkerStatus.SUCCEEDED,
                output_path=str(output_path),
                warnings=warnings,
                metrics=metrics,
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
    engine: PiSAEngine | None = None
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
            if engine is not None:
                _emit(
                    PersistentEvent(
                        event="fatal",
                        message="PiSA-SR was asked to load twice",
                        worker_id=worker_id,
                    )
                )
                return
            try:
                engine = PiSAEngine(command)
            except Exception as exc:
                traceback.print_exc(file=sys.stderr)
                _emit(
                    PersistentEvent(
                        event="fatal",
                        message=f"{type(exc).__name__}: {exc}",
                        worker_id=worker_id,
                    )
                )
                return
            _emit(
                PersistentEvent(
                    event="ready",
                    worker_id=worker_id,
                    metrics=engine.metrics(),
                )
            )
            continue

        if command.event == "run":
            if engine is None:
                _emit(
                    PersistentEvent(
                        event="fatal",
                        message="run received before PiSA-SR was loaded",
                        worker_id=worker_id,
                    )
                )
                return
            status = _run_request(
                engine,
                Path(command.request_path or ""),
                Path(command.response_path or ""),
                command.request_id or "",
            )
            _emit(
                PersistentEvent(
                    event="completed",
                    request_id=command.request_id,
                    status=status,
                    worker_id=worker_id,
                    metrics={"persistent_request_index": engine.request_count},
                )
            )
            continue

        if command.event == "shutdown":
            if engine is not None:
                engine.close()
            _emit(
                PersistentEvent(
                    event="stopped",
                    worker_id=worker_id,
                    metrics={
                        "requests_completed": engine.request_count if engine else 0,
                    },
                )
            )
            return


def _build_upstream_args(
    sd21: Path,
    checkpoint: Path,
    parameters: dict[str, Any],
    *,
    precision: str,
    seed: int,
) -> SimpleNamespace:
    return SimpleNamespace(
        pretrained_model_path=str(sd21),
        pretrained_path=str(checkpoint),
        seed=seed,
        process_size=int(parameters.get("process_size", 512)),
        upscale=4,
        align_method=_upstream_color_fix(str(parameters.get("color_fix", "wavelet"))),
        lambda_pix=float(parameters.get("lambda_pix", 1.0)),
        lambda_sem=float(parameters.get("lambda_sem", 1.0)),
        vae_decoder_tiled_size=int(parameters.get("vae_decoder_tiled_size", 224)),
        vae_encoder_tiled_size=int(parameters.get("vae_encoder_tiled_size", 1024)),
        latent_tiled_size=int(parameters.get("latent_tiled_size", 96)),
        latent_tiled_overlap=int(parameters.get("latent_tiled_overlap", 32)),
        mixed_precision=precision,
        default=str(parameters.get("mode", "adjustable")) == "default",
    )


def _upstream_color_fix(value: str) -> str:
    return "nofix" if value == "none" else value


def _resolve_precision(dtype: str | None) -> str:
    if dtype in {None, "auto", "fp16"}:
        return "fp16"
    if dtype in {"fp32", "bf16"}:
        return dtype
    raise PiSAConfigurationError(f"unsupported PiSA-SR dtype: {dtype}")


def _checkpoint_path(command: PersistentCommand) -> Path:
    raw = command.model_path
    if not raw:
        raise PiSAConfigurationError(
            "PiSA-SR checkpoint is missing; pass --model-path so the parent can verify and "
            "scan it before worker startup"
        )
    path = Path(raw).expanduser().resolve()
    if not path.is_file():
        raise PiSAConfigurationError(f"PiSA-SR checkpoint does not exist: {path}")
    return path


def _required_directory(environment_name: str) -> Path:
    raw = os.environ.get(environment_name)
    if not raw:
        raise PiSAConfigurationError(f"required environment variable is not set: {environment_name}")
    path = Path(raw).expanduser().resolve()
    if not path.is_dir():
        raise PiSAConfigurationError(f"{environment_name} is not a directory: {path}")
    return path


def _cuda_driver_version() -> str | None:
    try:
        completed = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=driver_version",
                "--format=csv,noheader",
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (FileNotFoundError, subprocess.SubprocessError, OSError):
        return None
    versions = sorted(
        {
            line.strip()
            for line in completed.stdout.splitlines()
            if line.strip()
        }
    )
    return ",".join(versions) or None


def _git_revision(repository: Path) -> str | None:
    try:
        completed = subprocess.run(
            ["git", "-C", str(repository), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return completed.stdout.strip() or None


def _resolved_model_revision(directory: Path) -> str | None:
    revision = _git_revision(directory)
    if revision:
        return revision
    for filename in ("revision.txt", ".revision"):
        candidate = directory / filename
        if candidate.is_file():
            value = candidate.read_text(encoding="utf-8").strip()
            if value:
                return value
    return None


def _seed_everything(torch: Any, seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


if __name__ == "__main__":
    main()
