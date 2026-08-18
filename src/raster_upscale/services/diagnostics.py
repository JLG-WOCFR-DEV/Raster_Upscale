from __future__ import annotations

import importlib.metadata
import importlib.util
import platform
import sys
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from raster_upscale import __version__
from raster_upscale.debug.judge_readiness import probe_judge_readiness
from raster_upscale.measurement import (
    BackendFamily,
    HardwareReceiptRecord,
    ReceiptScope,
    SourceIdentityRecord,
    collect_hardware_receipt,
    collect_source_identity,
)
from raster_upscale.models.cache import default_model_cache

_PACKAGES = (
    "Pillow",
    "numpy",
    "torch",
    "spandrel",
    "mlx",
    "mflux",
    "lpips",
    "facenet-pytorch",
    "paddleocr",
)


class AcceleratorReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cuda_available: bool
    cuda_device_count: int
    cuda_devices: list[str]
    mps_available: bool
    mlx_available: bool


class DoctorReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    raster_upscale: str
    python: str
    executable: str
    os: str
    os_release: str
    machine: str
    packages: dict[str, str | None]
    accelerators: AcceleratorReport
    source_identity: SourceIdentityRecord
    hardware_receipts: list[HardwareReceiptRecord] = Field(default_factory=list)
    hardware_receipt_errors: list[str] = Field(default_factory=list)
    model_cache: str
    judges: dict[str, Any] = Field(default_factory=dict)


def inspect_environment() -> DoctorReport:
    packages: dict[str, str | None] = {}
    for package in _PACKAGES:
        try:
            packages[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            packages[package] = None

    cuda_available = False
    cuda_device_count = 0
    cuda_devices: list[str] = []
    mps_available = False
    torch_module: Any | None = None
    if importlib.util.find_spec("torch") is not None:
        import torch

        torch_module = torch
        cuda_available = torch.cuda.is_available()
        cuda_device_count = torch.cuda.device_count()
        if cuda_available:
            cuda_devices = [
                torch.cuda.get_device_name(index) for index in range(torch.cuda.device_count())
            ]
        mps_available = bool(hasattr(torch.backends, "mps") and torch.backends.mps.is_available())
    accelerators = AcceleratorReport(
        cuda_available=cuda_available,
        cuda_device_count=cuda_device_count,
        cuda_devices=cuda_devices,
        mps_available=mps_available,
        mlx_available=importlib.util.find_spec("mlx") is not None,
    )
    source_identity = collect_source_identity(package_version=__version__)
    hardware_receipts, hardware_receipt_errors = _collect_hardware_inventory(
        packages={"raster-upscale": __version__, **packages},
        source_identity=source_identity,
        torch_module=torch_module,
        accelerators=accelerators,
    )

    return DoctorReport(
        raster_upscale=__version__,
        python=platform.python_version(),
        executable=sys.executable,
        os=platform.system(),
        os_release=platform.release(),
        machine=platform.machine(),
        packages=packages,
        accelerators=accelerators,
        source_identity=source_identity,
        hardware_receipts=hardware_receipts,
        hardware_receipt_errors=hardware_receipt_errors,
        model_cache=str(default_model_cache()),
        judges=probe_judge_readiness(),
    )


def _collect_hardware_inventory(
    *,
    packages: dict[str, str | None],
    source_identity: SourceIdentityRecord,
    torch_module: Any | None,
    accelerators: AcceleratorReport,
) -> tuple[list[HardwareReceiptRecord], list[str]]:
    receipts: list[HardwareReceiptRecord] = []
    errors: list[str] = []

    def collect(**values: Any) -> None:
        try:
            receipts.append(
                collect_hardware_receipt(
                    scope=ReceiptScope.INVENTORY,
                    source_identity=source_identity,
                    package_versions=packages,
                    **values,
                )
            )
        except (AttributeError, ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
            errors.append(f"{values['backend_family']}: {type(exc).__name__}: {exc}")

    collect(
        backend_family=BackendFamily.CPU,
        runtime_id="doctor-python-cpu-v1",
        framework="python",
        provider="python-cpu",
        requested_device="cpu",
        resolved_device="cpu",
        requested_dtype="auto",
        resolved_dtype=None,
    )
    if accelerators.cuda_available and torch_module is not None:
        for index in range(accelerators.cuda_device_count):
            collect(
                backend_family=BackendFamily.CUDA,
                runtime_id="doctor-torch-cuda-v1",
                framework="pytorch",
                provider="torch-cuda",
                requested_device=f"cuda:{index}",
                resolved_device=f"cuda:{index}",
                requested_dtype="auto",
                resolved_dtype=None,
                torch_module=torch_module,
                device_index=index,
            )
    if accelerators.mps_available:
        collect(
            backend_family=BackendFamily.MPS,
            runtime_id="doctor-torch-mps-v1",
            framework="pytorch",
            provider="torch-mps",
            requested_device="mps",
            resolved_device="mps",
            requested_dtype="auto",
            resolved_dtype=None,
        )
    if accelerators.mlx_available:
        collect(
            backend_family=BackendFamily.MLX,
            runtime_id="doctor-mlx-metal-v1",
            framework="mlx",
            provider="mlx-metal",
            requested_device="mlx",
            resolved_device="mlx",
            requested_dtype="auto",
            resolved_dtype=None,
        )
    return receipts, errors
