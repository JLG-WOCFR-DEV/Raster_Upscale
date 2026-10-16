"""Sonde import/Metal sans téléchargement ni chargement des poids."""

from __future__ import annotations

import importlib.metadata
import json
import platform
import sys
from importlib import import_module
from typing import Any

EXPECTED_MFLUX_VERSION = "0.18.0"


def _version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def inspect() -> dict[str, Any]:
    report: dict[str, Any] = {
        "schema_version": 1,
        "python": platform.python_version(),
        "executable": sys.executable,
        "platform": platform.system(),
        "machine": platform.machine(),
        "packages": {
            name: _version(name)
            for name in ("mflux", "mlx", "mlx-metal", "Pillow", "pydantic", "raster-upscale")
        },
        "imports": {},
        "mlx_memory_api": {},
        "metal_available": False,
    }
    try:
        mx = import_module("mlx.core")

        report["imports"]["mlx.core"] = True
        report["metal_available"] = bool(mx.metal.is_available())
        for name in (
            "get_active_memory",
            "get_peak_memory",
            "get_cache_memory",
            "reset_peak_memory",
            "set_cache_limit",
            "clear_cache",
        ):
            report["mlx_memory_api"][name] = callable(getattr(mx, name, None))
    except Exception as error:
        report["imports"]["mlx.core"] = f"{type(error).__name__}: {error}"
    try:
        ModelConfig = import_module("mflux.models.common.config").ModelConfig
        SeedVR2 = import_module("mflux.models.seedvr2").SeedVR2

        report["imports"]["mflux_seedvr2"] = bool(ModelConfig and SeedVR2)
    except Exception as error:
        report["imports"]["mflux_seedvr2"] = f"{type(error).__name__}: {error}"
    report["expected_mflux_version"] = EXPECTED_MFLUX_VERSION
    report["ready_without_model_load"] = (
        report["platform"] == "Darwin"
        and report["machine"].lower() == "arm64"
        and sys.version_info[:2] in {(3, 11), (3, 12)}
        and report["packages"]["mflux"] == EXPECTED_MFLUX_VERSION
        and report["imports"].get("mlx.core") is True
        and report["imports"].get("mflux_seedvr2") is True
        and report["metal_available"]
    )
    return report


def main() -> int:
    report = inspect()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ready_without_model_load"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
