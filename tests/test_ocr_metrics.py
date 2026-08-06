from pathlib import Path

from raster_upscale.metrics.ocr import (
    character_error_rate,
    compute_ocr_consistency_metrics,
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
