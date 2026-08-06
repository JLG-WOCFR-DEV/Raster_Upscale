#!/usr/bin/env python3
"""Probe PaddleOCR availability without requiring a full lab session."""

from __future__ import annotations

import importlib.metadata
import json
import platform
import sys


def main() -> int:
    result: dict[str, object] = {
        "python": platform.python_version(),
        "executable": sys.executable,
        "platform": platform.system(),
        "machine": platform.machine(),
        "packages": {},
        "imports": {},
        "ready": False,
    }
    for name in ("paddlepaddle", "paddle", "paddleocr", "raster-upscale"):
        try:
            result["packages"][name] = importlib.metadata.version(
                "paddlepaddle" if name == "paddle" else name
            )
        except importlib.metadata.PackageNotFoundError:
            # paddle package name is paddlepaddle on PyPI
            if name == "paddle":
                try:
                    result["packages"]["paddlepaddle"] = importlib.metadata.version(
                        "paddlepaddle"
                    )
                except importlib.metadata.PackageNotFoundError:
                    result["packages"]["paddlepaddle"] = None
            else:
                result["packages"][name] = None

    for module_name in ("paddle", "paddleocr"):
        try:
            __import__(module_name)
            result["imports"][module_name] = True
        except Exception as exc:
            result["imports"][module_name] = f"{type(exc).__name__}: {exc}"

    try:
        from raster_upscale.metrics.ocr import PaddleOcrEngine

        engine = PaddleOcrEngine(lang="en", device="cpu")
        result["engine"] = {
            "backend": engine.backend,
            "lang": engine.lang,
            "device": engine.device,
        }
        result["ready"] = True
    except Exception as exc:
        result["engine_error"] = f"{type(exc).__name__}: {exc}"
        result["ready"] = False

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ready"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
