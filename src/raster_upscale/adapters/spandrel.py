from __future__ import annotations

import importlib.util
from typing import Any

import numpy as np
from PIL import Image

from raster_upscale.adapters.base import (
    AdapterResult,
    InferenceRequest,
    ModelAdapter,
    ModelLoadRequest,
    RuntimeContext,
)
from raster_upscale.image.io import save_with_source_metadata
from raster_upscale.manifests.schema import ModelManifest
from raster_upscale.tiling.grid import TileRegion, plan_context_tiles


class SpandrelAdapter(ModelAdapter):
    def availability(self, manifest: ModelManifest, runtime: RuntimeContext) -> tuple[bool, str]:
        del manifest, runtime
        if importlib.util.find_spec("torch") is None:
            return False, "PyTorch is not installed; install the 'spandrel' optional dependency"
        if importlib.util.find_spec("spandrel") is None:
            return False, "Spandrel is not installed; install the 'spandrel' optional dependency"
        return True, "Spandrel and PyTorch are installed"

    def load(
        self,
        manifest: ModelManifest,
        runtime: RuntimeContext,
        request: ModelLoadRequest,
    ) -> Any:
        del manifest
        if request.model_path is None:
            raise ValueError("--model-path is required for an unmanaged Spandrel model")
        if not request.model_path.is_file():
            raise FileNotFoundError(request.model_path)

        import torch
        from spandrel import ImageModelDescriptor, ModelLoader

        descriptor = ModelLoader().load_from_file(request.model_path)
        if not isinstance(descriptor, ImageModelDescriptor):
            raise TypeError("checkpoint is not an image-to-image Spandrel model")
        if descriptor.input_channels != 3 or descriptor.output_channels != 3:
            raise ValueError(
                "Raster_Upscale currently requires a 3-channel RGB Spandrel model; "
                f"checkpoint reports {descriptor.input_channels}→{descriptor.output_channels}"
            )
        if not isinstance(descriptor.scale, int) or descriptor.scale <= 0:
            raise ValueError(f"Spandrel model reports an invalid native scale: {descriptor.scale}")

        device = _resolve_torch_device(runtime.device, torch)
        model_dtype = torch.float32
        descriptor = descriptor.to(device).eval()
        if runtime.dtype == "fp16":
            if device.type == "cpu":
                raise ValueError("fp16 Spandrel inference is not supported on CPU")
            descriptor = descriptor.half()
            model_dtype = torch.float16
        elif runtime.dtype == "bf16":
            if device.type == "mps":
                raise ValueError("bf16 Spandrel inference is not supported on MPS")
            descriptor = descriptor.bfloat16()
            model_dtype = torch.bfloat16
        elif runtime.dtype not in {"auto", "fp32"}:
            raise ValueError(f"Unsupported Spandrel dtype: {runtime.dtype}")

        _seed_torch(torch, request.seed, device)
        tf32_previous: tuple[bool, bool] | None = None
        if device.type == "cuda":
            allow_tf32 = bool(request.parameters.get("allow_tf32", False))
            tf32_previous = (
                bool(torch.backends.cuda.matmul.allow_tf32),
                bool(torch.backends.cudnn.allow_tf32),
            )
            torch.backends.cuda.matmul.allow_tf32 = allow_tf32
            torch.backends.cudnn.allow_tf32 = allow_tf32

        architecture = descriptor.architecture
        return {
            "descriptor": descriptor,
            "device": device,
            "torch": torch,
            "model_dtype": model_dtype,
            "native_scale": int(descriptor.scale),
            "architecture_id": str(architecture.id),
            "architecture_name": str(architecture.name),
            "purpose": str(descriptor.purpose),
            "tags": list(descriptor.tags),
            "tiling_recommendation": getattr(descriptor.tiling, "name", str(descriptor.tiling)),
            "supports_half": bool(descriptor.supports_half),
            "supports_bfloat16": bool(descriptor.supports_bfloat16),
            "parameter_count": int(sum(parameter.numel() for parameter in descriptor.model.parameters())),
            "tf32_previous": tf32_previous,
        }

    def infer(
        self,
        loaded_model: Any,
        manifest: ModelManifest,
        runtime: RuntimeContext,
        request: InferenceRequest,
    ) -> AdapterResult:
        del manifest, runtime
        torch = loaded_model["torch"]
        descriptor = loaded_model["descriptor"]
        device = loaded_model["device"]
        model_dtype = loaded_model["model_dtype"]
        native_scale = int(loaded_model["native_scale"])
        tile_size = int(request.parameters.get("tile_size", 0))
        tile_overlap = int(request.parameters.get("tile_overlap", 0))
        if tile_size == 0:
            tile_overlap = 0
        elif tile_overlap >= tile_size:
            raise ValueError("tile_overlap must be smaller than tile_size")

        with Image.open(request.input_path) as source:
            source.load()
            alpha = source.getchannel("A") if "A" in source.getbands() else None
            rgb = source.convert("RGB")
            array = np.asarray(rgb, dtype=np.float32) / 255.0

        if device.type == "cuda":
            torch.cuda.reset_peak_memory_stats(device)

        tiles = plan_context_tiles(
            rgb.width,
            rgb.height,
            tile_size=tile_size,
            overlap=tile_overlap,
        )
        if len(tiles) == 1:
            output = _infer_array(descriptor, array, torch, device, model_dtype)
        else:
            output = _infer_tiled(
                descriptor=descriptor,
                source=array,
                tiles=tiles,
                scale=native_scale,
                torch=torch,
                device=device,
                dtype=model_dtype,
            )

        output_u8 = np.rint(np.clip(output, 0.0, 1.0) * 255.0).astype(np.uint8)
        result = Image.fromarray(output_u8, mode="RGB")
        native_size = result.size

        desired_size = (request.geometry.target_width, request.geometry.target_height)
        exact_target_resample = result.size != desired_size
        if exact_target_resample:
            result = result.resize(desired_size, Image.Resampling.LANCZOS)

        if alpha is not None:
            resized_alpha = alpha.resize(desired_size, Image.Resampling.LANCZOS)
            result.putalpha(resized_alpha)

        save_with_source_metadata(result, request.input_path, request.output_path)

        metrics: dict[str, Any] = {
            "native_output_width": native_size[0],
            "native_output_height": native_size[1],
            "native_scale": native_scale,
            "exact_target_resample": exact_target_resample,
            "device": str(device),
            "dtype": str(model_dtype),
            "architecture_id": loaded_model["architecture_id"],
            "architecture_name": loaded_model["architecture_name"],
            "purpose": loaded_model["purpose"],
            "tags": loaded_model["tags"],
            "parameter_count": loaded_model["parameter_count"],
            "supports_half": loaded_model["supports_half"],
            "supports_bfloat16": loaded_model["supports_bfloat16"],
            "tiling_recommendation": loaded_model["tiling_recommendation"],
            "tile_count": len(tiles),
            "tile_size": tile_size,
            "tile_overlap": tile_overlap,
        }
        if len(tiles) > 1:
            vertical_boundaries, horizontal_boundaries = _final_tile_boundaries(
                tiles,
                native_scale=native_scale,
                native_size=native_size,
                target_size=desired_size,
            )
            metrics["tile_vertical_boundaries_px"] = vertical_boundaries
            metrics["tile_horizontal_boundaries_px"] = horizontal_boundaries
        if device.type == "cuda":
            peak_allocated_bytes = int(torch.cuda.max_memory_allocated(device))
            metrics["gpu_peak_memory_bytes"] = peak_allocated_bytes
            metrics["gpu_peak_memory_mb"] = round(
                peak_allocated_bytes / (1024 * 1024), 3
            )

        warnings = ["EXIF is recorded from the source but not reconstructed on resized output."]
        if len(tiles) > 1:
            warnings.append(
                "Context-crop pixel tiling was used; inspect the generated seam sentinel before "
                "accepting this tile configuration."
            )
        return AdapterResult(
            output_path=request.output_path,
            metrics=metrics,
            warnings=tuple(warnings),
        )

    def unload(self, loaded_model: Any) -> None:
        if not loaded_model:
            return
        torch = loaded_model["torch"]
        device = loaded_model["device"]
        descriptor = loaded_model.pop("descriptor", None)
        del descriptor
        if device.type == "cuda":
            previous = loaded_model.get("tf32_previous")
            if previous is not None:
                torch.backends.cuda.matmul.allow_tf32 = previous[0]
                torch.backends.cudnn.allow_tf32 = previous[1]
            torch.cuda.empty_cache()


def _infer_array(descriptor: Any, array: np.ndarray, torch: Any, device: Any, dtype: Any) -> np.ndarray:
    tensor = _array_to_tensor(array, torch, device, dtype)
    with torch.inference_mode():
        output = descriptor(tensor)
    return _tensor_to_array(output)


def _infer_tiled(
    *,
    descriptor: Any,
    source: np.ndarray,
    tiles: tuple[TileRegion, ...],
    scale: int,
    torch: Any,
    device: Any,
    dtype: Any,
) -> np.ndarray:
    height, width, _ = source.shape
    destination = np.empty((height * scale, width * scale, 3), dtype=np.float32)
    for tile in tiles:
        read = source[
            tile.read_top : tile.read_bottom,
            tile.read_left : tile.read_right,
            :,
        ]
        tensor = _array_to_tensor(read, torch, device, dtype)
        with torch.inference_mode():
            prediction = descriptor(tensor)
        predicted = _tensor_to_array(prediction)
        expected_shape = (tile.read_height * scale, tile.read_width * scale, 3)
        if predicted.shape != expected_shape:
            raise ValueError(
                "Spandrel tile output has unexpected shape: "
                f"{predicted.shape} != {expected_shape}"
            )
        crop_left, crop_top, crop_right, crop_bottom = tile.output_crop_box(scale)
        dst_left, dst_top, dst_right, dst_bottom = tile.output_destination_box(scale)
        destination[dst_top:dst_bottom, dst_left:dst_right, :] = predicted[
            crop_top:crop_bottom,
            crop_left:crop_right,
            :,
        ]
    return destination


def _array_to_tensor(array: np.ndarray, torch: Any, device: Any, dtype: Any) -> Any:
    return (
        torch.from_numpy(np.ascontiguousarray(array))
        .permute(2, 0, 1)
        .unsqueeze(0)
        .to(device=device, dtype=dtype)
    )


def _tensor_to_array(tensor: Any) -> np.ndarray:
    output = tensor.detach().float().clamp(0, 1).squeeze(0).permute(1, 2, 0).cpu().numpy()
    if output.ndim != 3 or output.shape[2] != 3:
        raise ValueError(f"Spandrel output must be H×W×3, got {output.shape}")
    return output


def _seed_torch(torch: Any, seed: int | None, device: Any) -> None:
    if seed is None:
        return
    torch.manual_seed(seed)
    if device.type == "cuda":
        torch.cuda.manual_seed_all(seed)


def _resolve_torch_device(requested: str, torch: Any) -> Any:
    if requested != "auto":
        device = torch.device(requested)
        if device.type == "cuda" and not torch.cuda.is_available():
            raise ValueError("CUDA was requested but is not available")
        if device.type == "mps" and not (
            hasattr(torch.backends, "mps") and torch.backends.mps.is_available()
        ):
            raise ValueError("MPS was requested but is not available")
        return device
    if torch.cuda.is_available():
        return torch.device("cuda")
    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def _final_tile_boundaries(
    tiles: tuple[TileRegion, ...],
    *,
    native_scale: int,
    native_size: tuple[int, int],
    target_size: tuple[int, int],
) -> tuple[list[int], list[int]]:
    """Return tile-core boundaries in final output pixel coordinates."""

    source_width = max(tile.core_right for tile in tiles)
    source_height = max(tile.core_bottom for tile in tiles)
    source_vertical = sorted(
        {tile.core_right for tile in tiles if tile.core_right < source_width}
    )
    source_horizontal = sorted(
        {tile.core_bottom for tile in tiles if tile.core_bottom < source_height}
    )
    native_vertical = [value * native_scale for value in source_vertical]
    native_horizontal = [value * native_scale for value in source_horizontal]
    vertical = _rescale_boundaries(native_vertical, native_size[0], target_size[0])
    horizontal = _rescale_boundaries(native_horizontal, native_size[1], target_size[1])
    return vertical, horizontal


def _rescale_boundaries(values: list[int], source_extent: int, target_extent: int) -> list[int]:
    if source_extent <= 0 or target_extent <= 0:
        raise ValueError("image extents must be positive")
    return sorted(
        {
            min(target_extent - 1, max(1, int(round(value * target_extent / source_extent))))
            for value in values
        }
    )
