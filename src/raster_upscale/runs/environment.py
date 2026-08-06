from __future__ import annotations

import importlib.metadata
import platform
import sys

from raster_upscale.runs.schema import EnvironmentRecord


TRACKED_PACKAGES = (
    "raster-upscale",
    "Pillow",
    "numpy",
    "pydantic",
    "torch",
    "spandrel",
    "mflux",
    "mlx",
)


def collect_environment() -> EnvironmentRecord:
    packages: dict[str, str | None] = {}
    for name in TRACKED_PACKAGES:
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None

    return EnvironmentRecord(
        os=platform.system(),
        os_release=platform.release(),
        machine=platform.machine(),
        processor=platform.processor(),
        python=platform.python_version(),
        executable=sys.executable,
        packages=packages,
    )
