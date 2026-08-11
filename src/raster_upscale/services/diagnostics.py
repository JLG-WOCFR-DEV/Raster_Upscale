from __future__ import annotations

import importlib.metadata
import importlib.util
import platform
import sys
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from raster_upscale import __version__
from raster_upscale.debug.judge_readiness import probe_judge_readiness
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
    if importlib.util.find_spec("torch") is not None:
        import torch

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

    return DoctorReport(
        raster_upscale=__version__,
        python=platform.python_version(),
        executable=sys.executable,
        os=platform.system(),
        os_release=platform.release(),
        machine=platform.machine(),
        packages=packages,
        accelerators=accelerators,
        model_cache=str(default_model_cache()),
        judges=probe_judge_readiness(),
    )
