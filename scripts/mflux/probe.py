from __future__ import annotations

import importlib.metadata
import json
import platform
import sys
from typing import Any

EXPECTED_MFLUX_VERSION = "0.18.0"


def _version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def main() -> int:
    report: dict[str, Any] = {
        "python": platform.python_version(),
        "executable": sys.executable,
        "platform": platform.system(),
        "machine": platform.machine(),
        "packages": {
            name: _version(name)
            for name in ("mflux", "mlx", "Pillow", "pydantic", "raster-upscale")
        },
        "imports": {},
        "mlx_memory_api": {},
    }

    try:
        import mlx.core as mx

        report["imports"]["mlx.core"] = True
        for name in (
            "get_active_memory",
            "get_peak_memory",
            "get_cache_memory",
            "reset_peak_memory",
            "set_cache_limit",
            "clear_cache",
        ):
            report["mlx_memory_api"][name] = callable(getattr(mx, name, None))
    except Exception as exc:
        report["imports"]["mlx.core"] = f"{type(exc).__name__}: {exc}"

    try:
        from mflux.models.common.config import ModelConfig
        from mflux.models.seedvr2 import SeedVR2

        report["imports"]["mflux_seedvr2"] = bool(ModelConfig and SeedVR2)
    except Exception as exc:
        report["imports"]["mflux_seedvr2"] = f"{type(exc).__name__}: {exc}"

    ready = (
        report["platform"] == "Darwin"
        and report["machine"].lower() in {"arm64", "aarch64"}
        and report["packages"]["mflux"] == EXPECTED_MFLUX_VERSION
        and report["imports"].get("mlx.core") is True
        and report["imports"].get("mflux_seedvr2") is True
    )
    report["expected_mflux_version"] = EXPECTED_MFLUX_VERSION
    report["ready_without_model_load"] = ready
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
