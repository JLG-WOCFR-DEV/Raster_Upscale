from pathlib import Path

import pytest

from raster_upscale.metrics.ocr import (
    character_error_rate,
    compute_ocr_consistency_metrics,
    metric_prefix_for_backend,
    resolve_ocr_engine,
    word_error_rate,
)


class _FakeEngine:
    backend = "fake"
    lang = "en"

    def __init__(self, mapping: dict[str, str]) -> None:
        self.mapping = mapping

    def transcribe(self, image_path: Path) -> str:
        return self.mapping[image_path.name]


def test_character_and_word_error_rates() -> None:
    assert character_error_rate("hello", "hello") == 0.0
    assert character_error_rate("kitten", "sitting") > 0.0
    assert word_error_rate("a b c", "a b c") == 0.0
    assert word_error_rate("hello world", "hello there") == 0.5


def test_ocr_consistency_with_fake_engine(tmp_path: Path) -> None:
    output = tmp_path / "output.png"
    reference = tmp_path / "reference.png"
    output.write_bytes(b"fake")
    reference.write_bytes(b"fake")
    engine = _FakeEngine(
        {
            "output.png": "HELLO WORLD",
            "reference.png": "HELLO WORLD",
        }
    )
    metrics = compute_ocr_consistency_metrics(output, reference, engine=engine)
    assert metrics["ocr_cer"] == 0.0
    assert metrics["ocr_wer"] == 0.0
    assert metrics["ocr_backend"] == "fake"
    assert metrics["ocr_cer_en"] == 0.0


def test_ocr_consistency_detects_errors(tmp_path: Path) -> None:
    output = tmp_path / "output.png"
    reference = tmp_path / "reference.png"
    output.write_bytes(b"fake")
    reference.write_bytes(b"fake")
    engine = _FakeEngine(
        {
            "output.png": "HELLO W0RLD",
            "reference.png": "HELLO WORLD",
        }
    )
    metrics = compute_ocr_consistency_metrics(output, reference, engine=engine)
    assert metrics["ocr_cer"] > 0.0
    assert metrics["ocr_output_text"] == "HELLO W0RLD"


def test_doctr_backend_emits_prefixed_keys(tmp_path: Path) -> None:
    output = tmp_path / "output.png"
    reference = tmp_path / "reference.png"
    output.write_bytes(b"fake")
    reference.write_bytes(b"fake")
    engine = _FakeEngine(
        {
            "output.png": "FORM 12",
            "reference.png": "FORM 12",
        }
    )
    engine.backend = "doctr"
    metrics = compute_ocr_consistency_metrics(output, reference, engine=engine)
    assert "ocr_cer" not in metrics
    assert metrics["doctr_cer"] == 0.0
    assert metrics["doctr_cer_en"] == 0.0
    assert metrics["doctr_backend"] == "doctr"


def test_resolve_ocr_engine_rejects_unknown_name() -> None:
    with pytest.raises(ValueError, match="unknown OCR engine"):
        resolve_ocr_engine("tesseract")


def test_metric_prefix_for_backend() -> None:
    assert metric_prefix_for_backend("doctr") == "doctr"
    assert metric_prefix_for_backend("paddleocr") == "ocr"
