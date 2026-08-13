#!/usr/bin/env python3
"""Probe isolated docTR availability and record resolved weight files when present."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import platform
import sys
from pathlib import Path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(8 * 1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _weight_inventory() -> list[dict[str, object]]:
    roots = [
        Path.home() / ".cache" / "doctr",
        Path.home() / ".cache" / "huggingface" / "hub",
    ]
    found: list[dict[str, object]] = []
    for root in roots:
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if not path.is_file() or path.stat().st_size < 1024:
                continue
            name = path.name.lower()
            if not any(token in name for token in ("db_resnet", "crnn", "vgg16", "parseq")):
                continue
            found.append(
                {
                    "path": str(path),
                    "size_bytes": path.stat().st_size,
                    "sha256": _sha256(path),
                }
            )
    return found


def main() -> int:
    result: dict[str, object] = {
        "python": platform.python_version(),
        "executable": sys.executable,
        "platform": platform.system(),
        "machine": platform.machine(),
        "packages": {},
        "imports": {},
        "models": {
            "det_arch": "db_resnet50",
            "reco_arch": "crnn_vgg16_bn",
        },
        "ready": False,
    }
    for name in ("python-doctr", "torch", "raster-upscale"):
        try:
            result["packages"][name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            result["packages"][name] = None

    for module_name in ("doctr", "doctr.models", "torch"):
        try:
            __import__(module_name)
            result["imports"][module_name] = True
        except Exception as exc:
            result["imports"][module_name] = f"{type(exc).__name__}: {exc}"

    try:
        from raster_upscale.metrics.ocr import DoctrOcrEngine

        engine = DoctrOcrEngine(lang="en", device="cpu")
        result["engine"] = {
            "backend": engine.backend,
            "lang": engine.lang,
            "device": engine.device,
            "det_arch": engine.det_arch,
            "reco_arch": engine.reco_arch,
        }
        result["weights"] = _weight_inventory()
        result["ready"] = True
    except Exception as exc:
        result["engine_error"] = f"{type(exc).__name__}: {exc}"
        result["ready"] = False

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ready"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
