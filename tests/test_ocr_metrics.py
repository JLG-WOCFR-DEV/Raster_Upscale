from pathlib import Path

import pytest

from raster_upscale.metrics.ocr import (
    AnnotationField,
    character_error_rate,
    compute_field_presence_metrics,
    compute_ocr_consistency_metrics,
    compute_structured_task_metrics,
    digit_only,
    field_exact_match,
    metric_prefix_for_backend,
    parse_form_fields,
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


def test_field_exact_and_digit_cer() -> None:
    assert field_exact_match("Invoice 12", "invoice  12")
    assert not field_exact_match("Invoice 12", "Invoice 13")
    assert digit_only("A-12 / B-3") == "123"
    fields = [
        AnnotationField(id="a", text="INV-100", box=(0, 0, 10, 10)),
        AnnotationField(id="b", text="Name", box=(0, 0, 10, 10)),
    ]
    metrics = compute_structured_task_metrics(fields, ["INV-100", "Name"])
    assert metrics["ocr_field_exact_rate"] == 1.0
    assert metrics["ocr_field_exact_n"] == 2
    assert metrics["ocr_digit_cer"] == 0.0
    miss = compute_structured_task_metrics(fields, ["INV-109", "Nom"])
    assert miss["ocr_field_exact_hits"] == 0
    assert miss["ocr_digit_cer"] > 0.0
    doctr = compute_structured_task_metrics(fields, ["INV-100", "Name"], backend="doctr")
    assert "ocr_field_exact_rate" not in doctr
    assert doctr["doctr_field_exact_rate"] == 1.0


def test_synthetic_document_gt_matches_renderer_copy() -> None:
    from raster_upscale.corpus.synthetic_document_gt import (
        parse_synthetic_document_case,
        synthetic_document_text,
    )

    parsed = parse_synthetic_document_case("text-ui-document-01-s4-sevsevere-m1")
    assert parsed is not None
    assert parsed["variant"] == 1
    assert parsed["scale"] == 4
    assert parsed["severity"] == "severe"
    text = synthetic_document_text(1)
    assert "UPSCALE / CASE 01" in text
    assert "ABCDEF 0123456789" in text
    assert "No invented glyphs" in text


def test_field_presence_uses_page_transcription() -> None:
    fields = [
        AnnotationField(id="a", text="INV-100", box=(0, 0, 10, 10)),
        AnnotationField(id="b", text="Missing", box=(0, 0, 10, 10)),
    ]
    metrics = compute_field_presence_metrics(fields, "header INV-100 footer")
    assert metrics["ocr_field_protocol"] == "page-presence"
    assert metrics["ocr_field_exact_hits"] == 1
    assert metrics["ocr_field_exact_n"] == 2
    assert metrics["ocr_field_exact_rate"] == 0.5


def test_parse_form_fields_skips_empty_and_invalid_boxes() -> None:
    fields = parse_form_fields(
        {
            "form": [
                {"id": 1, "text": "OK", "box": [1, 2, 8, 9], "label": "answer"},
                {"text": "", "box": [0, 0, 4, 4]},
                {"text": "bad", "box": [5, 5, 1, 1]},
            ]
        }
    )
    assert len(fields) == 1
    assert fields[0].text == "OK"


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
