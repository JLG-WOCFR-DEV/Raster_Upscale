from __future__ import annotations

from pathlib import Path

import pytest

from raster_upscale.debug import judge_readiness


def test_probe_judge_readiness_reports_missing_optional_dependencies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(judge_readiness.importlib.util, "find_spec", lambda _name: None)
    monkeypatch.setattr(judge_readiness, "getenv", lambda _name: None)

    report = judge_readiness.probe_judge_readiness()

    assert report["total"] == len(report["judges"])
    assert report["judges"]["reference_psnr_ssim"]["ready"] is True
    assert report["judges"]["lpips"]["ready"] is False
    assert report["judges"]["dists"]["ready"] is False
    assert report["judges"]["facenet_identity"]["ready"] is False
    assert report["judges"]["paddleocr"] == {
        "ready": False,
        "detail": "set RASTER_UPSCALE_OCR_PYTHON or pip install -e '.[ocr]'",
        "lang": "default",
    }


def test_probe_judge_readiness_accepts_imports_and_isolated_ocr(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    executable = tmp_path / "python"
    executable.write_text("fixture", encoding="utf-8")
    environment = {
        "RASTER_UPSCALE_OCR_PYTHON": str(executable),
        "RASTER_UPSCALE_OCR_LANG": "fr",
    }
    monkeypatch.setattr(
        judge_readiness.importlib.util,
        "find_spec",
        lambda name: object() if name in {"torch", "lpips", "DISTS_pytorch", "facenet_pytorch"} else None,
    )
    monkeypatch.setattr(judge_readiness, "getenv", environment.get)

    report = judge_readiness.probe_judge_readiness()

    assert report["judges"]["lpips"] == {"ready": True, "detail": "ok"}
    assert report["judges"]["dists"] == {"ready": True, "detail": "ok"}
    assert report["judges"]["facenet_identity"] == {"ready": True, "detail": "ok"}
    assert report["judges"]["paddleocr"] == {
        "ready": True,
        "detail": f"RASTER_UPSCALE_OCR_PYTHON={executable}",
        "lang": "fr",
    }
