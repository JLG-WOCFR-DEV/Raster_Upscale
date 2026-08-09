"""Probe optional automatic-judge dependencies for doctor/debug output."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

from raster_upscale.env import getenv


def probe_judge_readiness() -> dict[str, Any]:
    """Return readiness flags for lab automatic judges (no model downloads)."""
    judges: dict[str, Any] = {}

    # Always available (stdlib + core deps)
    judges["reference_psnr_ssim"] = {"ready": True, "detail": "built-in"}
    judges["text_edge_proxy"] = {"ready": True, "detail": "built-in"}
    judges["source_redgradation"] = {"ready": True, "detail": "built-in"}
    judges["face_artifacts"] = {"ready": True, "detail": "built-in structural proxy"}
    judges["lab_scoreboard"] = {"ready": True, "detail": "scripts/metrics/lab_scoreboard.py"}

    # LPIPS / DISTS
    has_torch = importlib.util.find_spec("torch") is not None
    has_lpips = importlib.util.find_spec("lpips") is not None
    has_dists = importlib.util.find_spec("DISTS_pytorch") is not None
    judges["lpips"] = {
        "ready": bool(has_torch and has_lpips),
        "detail": "pip install -e '.[metrics]'" if not (has_torch and has_lpips) else "ok",
    }
    judges["dists"] = {
        "ready": bool(has_torch and has_dists),
        "detail": "pip install -e '.[metrics]'" if not (has_torch and has_dists) else "ok",
    }

    # FaceNet
    has_facenet = importlib.util.find_spec("facenet_pytorch") is not None
    judges["facenet_identity"] = {
        "ready": bool(has_torch and has_facenet),
        "detail": "pip install -e '.[face]'" if not (has_torch and has_facenet) else "ok",
    }

    # PaddleOCR — often in isolated env via RASTER_UPSCALE_OCR_PYTHON
    ocr_python = getenv("RASTER_UPSCALE_OCR_PYTHON")
    paddle_here = importlib.util.find_spec("paddleocr") is not None
    ocr_ready = False
    ocr_detail = "set RASTER_UPSCALE_OCR_PYTHON or pip install -e '.[ocr]'"
    if ocr_python:
        path = Path(ocr_python)
        ocr_ready = path.is_file()
        ocr_detail = f"RASTER_UPSCALE_OCR_PYTHON={ocr_python}" + (
            "" if ocr_ready else " (missing executable)"
        )
    elif paddle_here:
        ocr_ready = True
        ocr_detail = "paddleocr importable in current env"
    judges["paddleocr"] = {
        "ready": ocr_ready,
        "detail": ocr_detail,
        "lang": getenv("RASTER_UPSCALE_OCR_LANG") or "default",
    }

    # Session debug tools
    judges["session_inspect"] = {
        "ready": True,
        "detail": "raster-upscale session inspect PATH",
    }
    judges["session_compare"] = {
        "ready": True,
        "detail": "raster-upscale session compare A B",
    }

    ready_count = sum(1 for item in judges.values() if item.get("ready"))
    return {
        "judges": judges,
        "ready_count": ready_count,
        "total": len(judges),
    }
