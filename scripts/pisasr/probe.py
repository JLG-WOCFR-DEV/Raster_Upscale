from __future__ import annotations

import importlib.metadata
import json
import os
import platform
import subprocess
import sys
from pathlib import Path
from typing import Any


EXPECTED_REVISION = "9c76e12e261d1980148738a0cff41e5e27d18c9f"


def _path_status(name: str, *, directory: bool) -> dict[str, Any]:
    raw = os.environ.get(name)
    path = Path(raw).expanduser().resolve() if raw else None
    valid = bool(path and (path.is_dir() if directory else path.is_file()))
    return {"value": str(path) if path else None, "valid": valid}


def _version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def main() -> int:
    report: dict[str, Any] = {
        "python": platform.python_version(),
        "executable": sys.executable,
        "packages": {
            name: _version(name)
            for name in (
                "torch",
                "torchvision",
                "diffusers",
                "transformers",
                "xformers",
                "peft",
                "pydantic",
                "Pillow",
                "numpy",
            )
        },
        "paths": {
            "repo": _path_status("RASTER_UPSCALE_PISASR_REPO", directory=True),
            "sd21": _path_status("RASTER_UPSCALE_PISASR_SD21", directory=True),
            "checkpoint": _path_status(
                "RASTER_UPSCALE_PISASR_CHECKPOINT", directory=False
            ),
        },
        "cuda": {},
    }

    try:
        import torch

        report["cuda"] = {
            "available": torch.cuda.is_available(),
            "device_count": torch.cuda.device_count(),
            "devices": [
                torch.cuda.get_device_name(index)
                for index in range(torch.cuda.device_count())
            ],
            "torch_cuda": torch.version.cuda,
        }
    except Exception as exc:
        report["cuda"] = {"available": False, "error": f"{type(exc).__name__}: {exc}"}

    repo_raw = os.environ.get("RASTER_UPSCALE_PISASR_REPO")
    if repo_raw and Path(repo_raw).is_dir():
        try:
            completed = subprocess.run(
                ["git", "-C", repo_raw, "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                timeout=10,
                check=True,
            )
            revision = completed.stdout.strip()
        except Exception as exc:
            revision = f"unavailable: {type(exc).__name__}: {exc}"
        report["repository_revision"] = revision
        report["repository_revision_matches"] = revision == EXPECTED_REVISION

    required_packages = (
        "torch",
        "torchvision",
        "diffusers",
        "transformers",
        "peft",
        "pydantic",
        "Pillow",
        "numpy",
    )
    ok = (
        sys.version_info[:2] == (3, 10)
        and all(report["packages"][name] for name in required_packages)
        and all(item["valid"] for item in report["paths"].values())
        and bool(report["cuda"].get("available"))
        and report.get("repository_revision_matches", False)
    )
    report["ready_without_model_load"] = ok
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
