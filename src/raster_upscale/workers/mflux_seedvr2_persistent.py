from __future__ import annotations

import contextlib
import importlib.metadata as package_metadata
import os
import platform
import sys
import time
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from raster_upscale.image.io import save_with_source_metadata
from raster_upscale.manifests.schema import ModelAssetRole
from raster_upscale.measurement import BackendFamily, ReceiptScope, collect_hardware_receipt
from raster_upscale.models.provenance import (
    fingerprint_environment,
    fingerprint_path,
    runtime_provenance_payload,
)
from raster_upscale.workers.persistent import (
    PersistentWorkerCallbacks,
    emit_persistent_event,
    run_engine_request,
    run_persistent_worker,
)
from raster_upscale.workers.protocol import (
    PersistentCommand,
    WorkerRequest,
    runtime_resolution_payload,
)

EXPECTED_MFLUX_VERSION = "0.18.0"

_SEEDVR2_VARIANTS: dict[str, dict[str, Any]] = {
    "mflux-seedvr2-3b": {
        "config_attr": "seedvr2_3b",
        "transformer_filename": "seedvr2_ema_3b_fp16.safetensors",
        "memory_abort_gb": None,
    },
    "mflux-seedvr2-7b": {
        "config_attr": "seedvr2_7b",
        "transformer_filename": "seedvr2_ema_7b_fp16.safetensors",
        "memory_abort_gb": 20.0,
    },
}


class MFluxConfigurationError(RuntimeError):
    """Raised when the isolated MFLUX/MLX environment is unusable or unpinned."""


class MFluxSeedVR2Engine:
    """Persistent MFLUX SeedVR2 bridge for Apple Silicon.

    One worker covers the 3B and 7B slots. MFLUX owns model acquisition and its
    internal MLX representation. Raster_Upscale keeps the invocation reproducible by
    pinning the package version, recording the selected model path, and normalising
    every result to the exact benchmark target geometry.
    """

    def __init__(self, command: PersistentCommand) -> None:
        _require_apple_silicon()
        if command.device not in {None, "auto", "mlx"}:
            raise MFluxConfigurationError(
                f"MFLUX SeedVR2 requires device='mlx' or 'auto', received {command.device!r}"
            )

        self.parameters = dict(command.parameters)
        self.variant = _seedvr2_variant(command.model_id)
        self.engine_id = command.model_id
        self.seed = command.seed if command.seed is not None else 42
        self.mflux_version = _installed_mflux_version()
        if (
            self.mflux_version != EXPECTED_MFLUX_VERSION
            and os.environ.get("RASTER_UPSCALE_ALLOW_UNPINNED_MFLUX") != "1"
        ):
            raise MFluxConfigurationError(
                "MFLUX version mismatch: "
                f"expected {EXPECTED_MFLUX_VERSION}, got {self.mflux_version}. "
                "Set RASTER_UPSCALE_ALLOW_UNPINNED_MFLUX=1 only for an intentional experiment."
            )

        try:
            import mlx.core as mx
            from mflux.models.common.config import ModelConfig
            from mflux.models.seedvr2 import SeedVR2
        except Exception as exc:
            raise MFluxConfigurationError(
                "Could not import the pinned MFLUX/MLX environment. Run scripts/mflux/setup.sh "
                f"and probe it first: {type(exc).__name__}: {exc}"
            ) from exc

        self.mx = mx
        self.requested_dtype = command.dtype or "auto"
        self.dtype_name = _resolve_precision(command.dtype)
        self.runtime_resolution = runtime_resolution_payload(
            command.manifest,
            provider="mlx-metal",
            device="mlx",
            dtype=self.dtype_name,
        )
        self.hardware_receipt = collect_hardware_receipt(
            scope=ReceiptScope.EXECUTION,
            backend_family=BackendFamily.MLX,
            runtime_id=str(self.runtime_resolution["runtime_id"]),
            framework=str(self.runtime_resolution["framework"]),
            provider=str(self.runtime_resolution["provider"]),
            requested_device=command.device or "auto",
            resolved_device="mlx",
            requested_dtype=command.dtype or "auto",
            resolved_dtype=self.dtype_name,
        )
        ModelConfig.precision = {
            "fp16": mx.float16,
            "fp32": mx.float32,
            "bf16": mx.bfloat16,
        }[self.dtype_name]
        self.model_path = _model_path(command)
        self.quantize_bits = _quantize_bits(self.parameters)
        self.cache_limit_gb = _cache_limit_gb(self.parameters)
        self._apply_cache_limit()
        _reset_peak_memory(self.mx)

        config_factory = getattr(ModelConfig, str(self.variant["config_attr"]), None)
        if not callable(config_factory):
            raise MFluxConfigurationError(
                f"this MFLUX build does not expose ModelConfig.{self.variant['config_attr']}()"
            )
        constructor_arguments: dict[str, Any] = {
            "model_config": config_factory(),
        }
        if self.quantize_bits is not None:
            constructor_arguments["quantize"] = self.quantize_bits
        if self.model_path is not None:
            constructor_arguments["model_path"] = str(self.model_path)

        started = time.perf_counter()
        try:
            # Some dependency progress messages are printed to stdout. Keep stdout reserved
            # for the persistent JSON-line protocol and route third-party output to stderr.
            with contextlib.redirect_stdout(sys.stderr):
                self.model = SeedVR2(**constructor_arguments)
        except Exception as exc:
            raise MFluxConfigurationError(
                f"Could not load MFLUX {self.engine_id}: {type(exc).__name__}: {exc}"
            ) from exc
        self.load_seconds = time.perf_counter() - started
        self._reject_excessive_memory()
        self.request_count = 0
        try:
            self.runtime_provenance = _runtime_provenance(
                model_path=self.model_path,
                revision=str(
                    command.manifest.get("model", {})
                    .get("checkpoint", {})
                    .get("revision")
                    or ""
                ),
                mflux_version=self.mflux_version,
                engine_id=self.engine_id,
                transformer_filename=str(self.variant["transformer_filename"]),
            )
        except (OSError, ValueError, AttributeError) as exc:
            self.runtime_provenance = {
                "assets": [],
                "environment": fingerprint_environment(
                    packages=("mflux", "mlx", "Pillow", "numpy")
                ).model_dump(mode="json"),
                "error": f"{type(exc).__name__}: {exc}",
            }

    def metrics(self) -> dict[str, Any]:
        metrics: dict[str, Any] = {
            "engine": self.engine_id,
            "mflux_version": self.mflux_version,
            "expected_mflux_version": EXPECTED_MFLUX_VERSION,
            "model_path": str(self.model_path) if self.model_path else None,
            "model_source": "local" if self.model_path else "mflux-managed",
            "quantize_bits": self.quantize_bits,
            "dtype": self.dtype_name,
            "requested_dtype": self.requested_dtype,
            "actual_dtype": self.dtype_name,
            "mlx_cache_limit_gb": self.cache_limit_gb or None,
            "model_load_seconds": round(self.load_seconds, 6),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "runtime_provenance": self.runtime_provenance,
            "runtime_resolution": self.runtime_resolution,
            "hardware_receipt": self.hardware_receipt.model_dump(mode="json"),
        }
        metrics.update(_mlx_memory_metrics(self.mx, prefix="mlx_ready"))
        return metrics

    def infer(self, request: WorkerRequest) -> tuple[Path, dict[str, Any], list[str]]:
        input_path = Path(request.input_path)
        output_path = Path(request.output_path)
        target_size = (
            request.geometry.target_width,
            request.geometry.target_height,
        )
        if target_size[0] < 1 or target_size[1] < 1:
            raise ValueError(f"invalid target geometry: {target_size}")

        run_directory = Path(request.run_directory)
        worker_directory = run_directory / "worker"
        worker_directory.mkdir(parents=True, exist_ok=True)
        rgb_input_path = worker_directory / "mflux-input-rgb.png"

        with Image.open(input_path) as raw_input:
            source = ImageOps.exif_transpose(raw_input)
            source.load()
            source_rgb = source.convert("RGB")
            alpha = source.getchannel("A").copy() if "A" in source.getbands() else None
            source_rgb.save(rgb_input_path, format="PNG")

        softness = float(request.parameters.get("softness", self.parameters.get("softness", 0.0)))
        if not 0.0 <= softness <= 1.0:
            raise ValueError("softness must be between 0 and 1")

        seed = request.seed if request.seed is not None else self.seed
        # MFLUX interprets an integer resolution as the target length of the shortest side.
        # Benchmark targets preserve the source aspect ratio, and an exact Lanczos correction
        # is applied below if internal rounding still produces a different size.
        resolution = min(target_size)
        _reset_peak_memory(self.mx)
        wall_started = time.perf_counter()
        try:
            with contextlib.redirect_stdout(sys.stderr):
                generated = self.model.generate_image(
                    seed=seed,
                    image_path=rgb_input_path,
                    resolution=resolution,
                    softness=softness,
                )
            result = _coerce_pil_image(generated, worker_directory)
        finally:
            rgb_input_path.unlink(missing_ok=True)

        raw_size = result.size
        exact_resize_applied = raw_size != target_size
        if exact_resize_applied:
            result = result.resize(target_size, Image.Resampling.LANCZOS)
        result = result.convert("RGB")

        if alpha is not None:
            if alpha.size != target_size:
                alpha = alpha.resize(target_size, Image.Resampling.LANCZOS)
            result = result.convert("RGBA")
            result.putalpha(alpha)

        save_with_source_metadata(result, input_path, output_path)
        self.request_count += 1
        wall_seconds = time.perf_counter() - wall_started
        metrics: dict[str, Any] = {
            "worker": "mflux-seedvr2-persistent",
            "worker_wall_seconds": round(wall_seconds, 6),
            "persistent_request_index": self.request_count,
            "seed": seed,
            "softness": softness,
            "requested_shortest_side": resolution,
            "raw_output_width": raw_size[0],
            "raw_output_height": raw_size[1],
            "target_width": target_size[0],
            "target_height": target_size[1],
            "exact_target_resize_applied": exact_resize_applied,
            "alpha_passthrough": alpha is not None,
            "quantize_bits": self.quantize_bits,
            "requested_dtype": self.requested_dtype,
            "actual_dtype": self.dtype_name,
        }
        metrics.update(_mlx_memory_metrics(self.mx, prefix="mlx"))
        warnings = [
            "SeedVR2 model assets are acquired or resolved by MFLUX; preserve the MFLUX/Hugging "
            "Face cache and worker logs when reproducing this run.",
            "MFLUX integer resolution targets the shortest side; Raster_Upscale records and, when "
            "needed, applies a final exact-size Lanczos correction.",
        ]
        if alpha is not None:
            warnings.append(
                "SeedVR2 processed RGB only; alpha was resized separately and reattached."
            )
        return output_path, metrics, warnings

    def close(self) -> None:
        model = getattr(self, "model", None)
        if model is not None:
            del self.model
        clear_cache = getattr(self.mx, "clear_cache", None)
        if callable(clear_cache):
            clear_cache()

    def _apply_cache_limit(self) -> None:
        if self.cache_limit_gb <= 0:
            return
        setter = getattr(self.mx, "set_cache_limit", None)
        if not callable(setter):
            raise MFluxConfigurationError(
                "mlx_cache_limit_gb was requested but this MLX build exposes no set_cache_limit"
            )
        setter(int(self.cache_limit_gb * 1024**3))

    def _reject_excessive_memory(self) -> None:
        limit = self.variant.get("memory_abort_gb")
        if limit is None:
            return
        metrics = _mlx_memory_metrics(self.mx, prefix="mlx_ready")
        peak_mb = metrics.get("mlx_ready_peak_memory_mb")
        if peak_mb is None:
            return
        if peak_mb / 1024.0 > float(limit):
            raise MFluxConfigurationError(
                f"{self.engine_id} peak MLX memory {peak_mb / 1024.0:.2f} GiB exceeds "
                f"the documented abort threshold of {limit} GiB on this 24 GiB class machine"
            )


_emit = emit_persistent_event
_run_request = run_engine_request


def main() -> None:
    from raster_upscale.runtimes.seedvr2_lease import managed_worker_lease

    with managed_worker_lease():
        _main_with_lease()


def _main_with_lease() -> None:
    run_persistent_worker(
        PersistentWorkerCallbacks(
            load=MFluxSeedVR2Engine,
            infer=lambda engine, request, _request_index: engine.infer(request),
            ready_metrics=lambda engine: engine.metrics(),
            close=lambda engine: engine.close(),
            request_index=lambda engine, _attempts: engine.request_count,
            load_twice_message="MFLUX SeedVR2 was asked to load twice",
            run_before_load_message="run received before MFLUX SeedVR2 was loaded",
        ),
        input_lines=sys.stdin,
        emit=_emit,
    )


def _installed_mflux_version() -> str:
    try:
        return package_metadata.version("mflux")
    except package_metadata.PackageNotFoundError as exc:
        raise MFluxConfigurationError("mflux is not installed in the worker environment") from exc


def _resolve_precision(dtype: str | None) -> str:
    if dtype in {None, "auto"}:
        return "bf16"
    if dtype == "fp16":
        return "fp16"
    if dtype in {"fp32", "bf16"}:
        return dtype
    raise MFluxConfigurationError(f"unsupported MFLUX SeedVR2 dtype: {dtype}")


def _require_apple_silicon() -> None:
    if os.environ.get("RASTER_UPSCALE_ALLOW_NON_APPLE_MFLUX") == "1":
        return
    system = platform.system()
    machine = platform.machine().lower()
    if system != "Darwin" or machine not in {"arm64", "aarch64"}:
        raise MFluxConfigurationError(
            "MFLUX SeedVR2 reference worker requires Apple Silicon macOS; "
            f"detected {system} {platform.machine()}"
        )


def _model_path(command: PersistentCommand) -> Path | None:
    raw = command.model_path or os.environ.get("RASTER_UPSCALE_MFLUX_MODEL_PATH")
    if not raw:
        return None
    path = Path(raw).expanduser().resolve()
    if not path.exists():
        raise MFluxConfigurationError(f"MFLUX model path does not exist: {path}")
    return path


def _seedvr2_variant(model_id: str) -> dict[str, Any]:
    try:
        return _SEEDVR2_VARIANTS[model_id]
    except KeyError as exc:
        known = ", ".join(sorted(_SEEDVR2_VARIANTS))
        raise MFluxConfigurationError(
            f"unsupported MFLUX SeedVR2 model id {model_id!r}; expected one of: {known}"
        ) from exc


def _runtime_provenance(
    *,
    model_path: Path | None,
    revision: str,
    mflux_version: str,
    engine_id: str,
    transformer_filename: str,
) -> dict[str, Any]:
    assets: list[dict[str, Any]] = []
    package = __import__("mflux")
    package_path = Path(package.__file__).resolve().parent
    assets.append(
        fingerprint_path(
            package_path,
            asset_id="implementation-code",
            role=ModelAssetRole.CODE,
            source="https://github.com/filipstrand/mflux",
            revision=mflux_version,
        )
    )
    asset_root = model_path if model_path and model_path.is_dir() else _mflux_snapshot(revision)
    if asset_root is not None:
        expected = (
            ("seedvr2-transformer", ModelAssetRole.CHECKPOINT, transformer_filename),
            ("seedvr2-vae", ModelAssetRole.VAE, "ema_vae_fp16.safetensors"),
        )
        for asset_id, role, filename in expected:
            path = asset_root / filename
            if path.is_file():
                assets.append(
                    fingerprint_path(
                        path,
                        asset_id=asset_id,
                        role=role,
                        source="https://huggingface.co/numz/SeedVR2_comfyUI",
                        revision=revision or None,
                    )
                )
    elif model_path is not None and model_path.is_file():
        assets.append(
            fingerprint_path(
                model_path,
                asset_id="seedvr2-transformer",
                role=ModelAssetRole.CHECKPOINT,
                source="user-supplied",
                revision=revision or None,
            )
        )
    return runtime_provenance_payload(
        assets=assets,
        packages=("mflux", "mlx", "Pillow", "numpy"),
        extra_environment={"engine": engine_id},
    )


def _mflux_snapshot(revision: str) -> Path | None:
    candidates: list[Path] = []
    if raw := os.environ.get("HF_HUB_CACHE"):
        candidates.append(Path(raw))
    if raw := os.environ.get("HUGGINGFACE_HUB_CACHE"):
        candidates.append(Path(raw))
    if raw := os.environ.get("HF_HOME"):
        candidates.append(Path(raw) / "hub")
    candidates.append(Path.home() / ".cache" / "huggingface" / "hub")
    for hub in candidates:
        repository = hub.expanduser() / "models--numz--SeedVR2_comfyUI"
        resolved_revision = revision
        if not resolved_revision:
            ref = repository / "refs" / "main"
            if ref.is_file():
                resolved_revision = ref.read_text(encoding="utf-8").strip()
        snapshot = repository / "snapshots" / resolved_revision
        if resolved_revision and snapshot.is_dir():
            return snapshot
    return None


def _quantize_bits(parameters: dict[str, Any]) -> int | None:
    raw = parameters.get("quantize_bits", 0)
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise MFluxConfigurationError(f"invalid quantize_bits value: {raw!r}") from exc
    if value == 0:
        return None
    if value != 8:
        raise MFluxConfigurationError("quantize_bits must be 0 or 8")
    return value


def _cache_limit_gb(parameters: dict[str, Any]) -> float:
    raw = parameters.get("mlx_cache_limit_gb", 0.0)
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise MFluxConfigurationError(f"invalid mlx_cache_limit_gb value: {raw!r}") from exc
    if value < 0:
        raise MFluxConfigurationError("mlx_cache_limit_gb cannot be negative")
    return value


def _coerce_pil_image(value: Any, worker_directory: Path) -> Image.Image:
    if isinstance(value, Image.Image):
        value.load()
        return value.copy()
    save = getattr(value, "save", None)
    if not callable(save):
        raise TypeError(f"MFLUX returned unsupported image value: {type(value).__name__}")
    temporary = worker_directory / "mflux-generated-raw.png"
    save(temporary)
    try:
        with Image.open(temporary) as loaded:
            loaded.load()
            return loaded.copy()
    finally:
        temporary.unlink(missing_ok=True)


def _reset_peak_memory(mx: Any) -> None:
    reset = getattr(mx, "reset_peak_memory", None)
    if callable(reset):
        reset()


def _mlx_memory_metrics(mx: Any, *, prefix: str) -> dict[str, float]:
    metrics: dict[str, float] = {}
    for name, attribute in (
        ("active_memory_mb", "get_active_memory"),
        ("peak_memory_mb", "get_peak_memory"),
        ("cache_memory_mb", "get_cache_memory"),
    ):
        getter = getattr(mx, attribute, None)
        if not callable(getter):
            continue
        try:
            metrics[f"{prefix}_{name}"] = round(float(getter()) / (1024**2), 3)
        except (TypeError, ValueError, RuntimeError):
            continue
    return metrics


if __name__ == "__main__":
    main()
