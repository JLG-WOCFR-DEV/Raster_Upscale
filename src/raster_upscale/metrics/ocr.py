"""Optional OCR consistency metrics (PaddleOCR and docTR).

Compares OCR transcription of the model output against OCR of the reference
(or an explicit ground-truth string). Character Error Rate (CER) and Word Error
Rate (WER) are reported. Lower is better.

Each engine lives in its own isolated environment. PaddleOCR remains the
default. docTR is the second engine required by S8 (keys ``doctr_cer_*``).
"""

from __future__ import annotations

import re
from contextlib import suppress
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from raster_upscale.env import getenv


class OcrEngine(Protocol):
    def transcribe(self, image_path: Path) -> str: ...


@dataclass(frozen=True)
class _NullEngine:
    reason: str

    def transcribe(self, image_path: Path) -> str:
        del image_path
        raise RuntimeError(self.reason)


class PaddleOcrEngine:
    """Thin wrapper around PaddleOCR with a stable transcription API."""

    def __init__(
        self,
        *,
        lang: str = "en",
        use_angle_cls: bool = True,
        device: str = "cpu",
    ) -> None:
        del use_angle_cls  # PaddleOCR 3.x uses textline orientation flags instead.
        try:
            from paddleocr import PaddleOCR
        except Exception as exc:  # pragma: no cover - optional dependency
            raise RuntimeError(
                "PaddleOCR is not installed. Run scripts/ocr/setup.sh or "
                "pip install -e '.[ocr]'."
            ) from exc

        # PaddleOCR 3.x (predict pipeline) vs 2.x (legacy constructor kwargs).
        attempts: list[dict[str, Any]] = [
            {
                "lang": lang,
                "use_doc_orientation_classify": False,
                "use_doc_unwarping": False,
                "use_textline_orientation": False,
            },
            {"lang": lang},
        ]
        last_error: Exception | None = None
        self._ocr = None
        for kwargs in attempts:
            try:
                self._ocr = PaddleOCR(**kwargs)
                break
            except (TypeError, ValueError) as exc:
                last_error = exc
                continue
        if self._ocr is None:
            raise RuntimeError(f"Could not construct PaddleOCR: {last_error}")
        self.backend = "paddleocr"
        self.lang = lang
        self.device = device

    def transcribe(self, image_path: Path) -> str:
        path = str(image_path.resolve())
        # Prefer predict (PaddleOCR 3.x); fall back to legacy ocr().
        if hasattr(self._ocr, "predict"):
            raw = self._ocr.predict(path)
        elif hasattr(self._ocr, "ocr"):
            try:
                raw = self._ocr.ocr(path, cls=True)
            except TypeError:
                raw = self._ocr.ocr(path)
        else:  # pragma: no cover
            raise RuntimeError("Unsupported PaddleOCR API surface")
        return _normalize_text(_extract_text(raw))


class DoctrOcrEngine:
    """Isolated Mindee docTR predictor with pinned detector/recognizer names."""

    DET_ARCH = "db_resnet50"
    RECO_ARCH = "crnn_vgg16_bn"

    def __init__(self, *, lang: str = "en", device: str = "cpu") -> None:
        try:
            from doctr.models import ocr_predictor
        except Exception as exc:  # pragma: no cover - optional dependency
            raise RuntimeError(
                "docTR is not installed. Run scripts/ocr/setup-doctr.sh and set "
                "RASTER_UPSCALE_OCR2_PYTHON."
            ) from exc
        self._predictor = ocr_predictor(
            det_arch=self.DET_ARCH,
            reco_arch=self.RECO_ARCH,
            pretrained=True,
        )
        if device == "cpu":
            with suppress(Exception):
                self._predictor = self._predictor.cpu()
        self.backend = "doctr"
        self.lang = lang
        self.device = device
        self.det_arch = self.DET_ARCH
        self.reco_arch = self.RECO_ARCH

    def transcribe(self, image_path: Path) -> str:
        from doctr.io import DocumentFile

        document = DocumentFile.from_images(str(image_path.resolve()))
        result = self._predictor(document)
        render = getattr(result, "render", None)
        if callable(render):
            return _normalize_text(str(render()))
        export = result.export() if hasattr(result, "export") else result
        return _normalize_text(_extract_doctr_text(export))


def compute_ocr_consistency_metrics(
    output_path: Path,
    reference_path: Path,
    *,
    engine: OcrEngine | None = None,
    ground_truth: str | None = None,
    fields: list[AnnotationField] | None = None,
) -> dict[str, Any]:
    """OCR the output and a reference text; return CER/WER and lengths.

    When ``ground_truth`` is provided it replaces OCR of the reference image as
    the target string. Otherwise both images are OCR'd with the same engine.
    """
    active = engine or get_default_ocr_engine()
    output_text = _normalize_text(active.transcribe(output_path))
    if ground_truth is not None:
        reference_text = _normalize_text(ground_truth)
        reference_source = "ground_truth"
    else:
        reference_text = _normalize_text(active.transcribe(reference_path))
        reference_source = "reference_ocr"

    cer = character_error_rate(reference_text, output_text)
    wer = word_error_rate(reference_text, output_text)
    digit_cer = compute_page_digit_cer(reference_text, output_text)
    backend = getattr(active, "backend", type(active).__name__)
    prefix = metric_prefix_for_backend(backend)
    lang = str(getattr(active, "lang", None) or "und")
    suffix = re.sub(r"[^a-z0-9]+", "", lang.lower()) or "und"
    base = {
        f"{prefix}_cer": round(cer, 6),
        f"{prefix}_wer": round(wer, 6),
        f"{prefix}_digit_cer": None if digit_cer is None else round(digit_cer, 6),
        f"{prefix}_digit_n": len(digit_only(reference_text)),
        f"{prefix}_reference_chars": len(reference_text),
        f"{prefix}_output_chars": len(output_text),
        f"{prefix}_reference_words": len(_words(reference_text)),
        f"{prefix}_output_words": len(_words(output_text)),
        f"{prefix}_reference_source": reference_source,
        f"{prefix}_backend": backend,
        f"{prefix}_lang": lang,
        f"{prefix}_reference_text": reference_text[:500],
        f"{prefix}_output_text": output_text[:500],
    }
    if fields:
        base.update(compute_field_presence_metrics(fields, output_text, backend=backend))
    # Language-suffixed copies so EN/FR runs can coexist in the same run.json.
    for key in (
        f"{prefix}_cer",
        f"{prefix}_wer",
        f"{prefix}_reference_chars",
        f"{prefix}_output_chars",
        f"{prefix}_reference_words",
        f"{prefix}_output_words",
        f"{prefix}_reference_text",
        f"{prefix}_output_text",
    ):
        base[f"{key}_{suffix}"] = base[key]
    base[f"{prefix}_backend_{suffix}"] = backend
    base[f"{prefix}_reference_source_{suffix}"] = reference_source
    return base


def character_error_rate(reference: str, hypothesis: str) -> float:
    if not reference and not hypothesis:
        return 0.0
    if not reference:
        return 1.0
    distance = _levenshtein(reference, hypothesis)
    return distance / len(reference)


def word_error_rate(reference: str, hypothesis: str) -> float:
    ref_words = _words(reference)
    hyp_words = _words(hypothesis)
    if not ref_words and not hyp_words:
        return 0.0
    if not ref_words:
        return 1.0
    distance = _levenshtein(ref_words, hyp_words)
    return distance / len(ref_words)


@dataclass(frozen=True)
class AnnotationField:
    id: str
    text: str
    box: tuple[int, int, int, int]
    label: str = ""


def normalize_field_text(text: str) -> str:
    return _normalize_text(text).casefold()


def digit_only(text: str) -> str:
    return "".join(character for character in text if character.isdigit())


def field_exact_match(reference: str, hypothesis: str) -> bool:
    return normalize_field_text(reference) == normalize_field_text(hypothesis)


def parse_form_fields(payload: dict[str, Any]) -> list[AnnotationField]:
    """Extract FUNSD/XFUND entity boxes. ``box`` is ``[x0, y0, x1, y1]``."""
    fields: list[AnnotationField] = []
    for index, entity in enumerate(payload.get("form") or []):
        if not isinstance(entity, dict):
            continue
        text = str(entity.get("text") or "").strip()
        box = entity.get("box")
        if not text or not isinstance(box, (list, tuple)) or len(box) != 4:
            continue
        try:
            x0, y0, x1, y1 = (int(box[0]), int(box[1]), int(box[2]), int(box[3]))
        except (TypeError, ValueError):
            continue
        if x1 <= x0 or y1 <= y0:
            continue
        entity_id = entity.get("id")
        field_id = str(entity_id) if entity_id is not None else f"field-{index}"
        fields.append(
            AnnotationField(
                id=field_id,
                text=text,
                box=(x0, y0, x1, y1),
                label=str(entity.get("label") or ""),
            )
        )
    return fields


def compute_field_presence_metrics(
    fields: list[AnnotationField],
    page_text: str,
    *,
    backend: str = "paddleocr",
    min_length: int = 2,
) -> dict[str, Any]:
    """Exact field string present in the page transcription (not a per-crop OCR)."""
    prefix = metric_prefix_for_backend(backend)
    haystack = normalize_field_text(page_text)
    eligible = [field for field in fields if len(normalize_field_text(field.text)) >= min_length]
    hits = sum(
        1 for field in eligible if normalize_field_text(field.text) in haystack
    )
    count = len(eligible)
    return {
        f"{prefix}_field_exact_rate": round((hits / count) if count else 0.0, 6),
        f"{prefix}_field_exact_hits": hits,
        f"{prefix}_field_exact_n": count,
        f"{prefix}_field_protocol": "page-presence",
    }


def compute_structured_task_metrics(
    fields: list[AnnotationField],
    hypotheses: list[str],
    *,
    backend: str = "paddleocr",
) -> dict[str, Any]:
    """Per-box exact-match and digit-only CER. ``axis`` is task; no product score."""
    if len(fields) != len(hypotheses):
        raise ValueError("fields and hypotheses must have the same length")
    prefix = metric_prefix_for_backend(backend)
    hits = 0
    digit_refs: list[str] = []
    digit_hyps: list[str] = []
    for field, hypothesis in zip(fields, hypotheses, strict=True):
        if field_exact_match(field.text, hypothesis):
            hits += 1
        digits = digit_only(field.text)
        if digits:
            digit_refs.append(digits)
            digit_hyps.append(digit_only(hypothesis))
    count = len(fields)
    rate = (hits / count) if count else 0.0
    digit_ref = "".join(digit_refs)
    digit_hyp = "".join(digit_hyps)
    payload = {
        f"{prefix}_field_exact_rate": round(rate, 6),
        f"{prefix}_field_exact_hits": hits,
        f"{prefix}_field_exact_n": count,
        f"{prefix}_digit_cer": round(character_error_rate(digit_ref, digit_hyp), 6)
        if digit_ref
        else None,
        f"{prefix}_digit_n": len(digit_ref),
    }
    return payload


def compute_page_digit_cer(reference: str, hypothesis: str) -> float | None:
    digits = digit_only(reference)
    if not digits:
        return None
    return character_error_rate(digits, digit_only(hypothesis))


def ocr_enabled() -> bool:
    return getenv("RASTER_UPSCALE_ENABLE_OCR", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def metric_prefix_for_backend(backend: str) -> str:
    return "doctr" if backend == "doctr" else "ocr"


def resolve_ocr_engine(
    name: str | None = None,
    *,
    lang: str = "en",
    device: str = "cpu",
) -> OcrEngine:
    chosen = (name or getenv("RASTER_UPSCALE_OCR_ENGINE", "paddle") or "paddle").strip().lower()
    env_lang = getenv("RASTER_UPSCALE_OCR_LANG", lang).strip() or lang
    env_device = getenv("RASTER_UPSCALE_OCR_DEVICE", device).strip() or device
    if chosen in {"doctr", "ocr2"}:
        return DoctrOcrEngine(lang=env_lang, device=env_device)
    if chosen in {"paddle", "paddleocr", ""}:
        return PaddleOcrEngine(lang=env_lang, device=env_device)
    raise ValueError(f"unknown OCR engine {chosen!r}; expected paddle or doctr")


@lru_cache(maxsize=4)
def get_default_ocr_engine(
    lang: str = "en",
    device: str = "cpu",
) -> OcrEngine:
    return resolve_ocr_engine(None, lang=lang, device=device)


def _words(text: str) -> list[str]:
    return [token for token in re.split(r"\s+", text.strip()) if token]


def _normalize_text(text: str) -> str:
    collapsed = re.sub(r"\s+", " ", text.replace("\u00a0", " ")).strip()
    return collapsed


def _extract_doctr_text(raw: Any) -> str:
    if raw is None:
        return ""
    if isinstance(raw, str):
        return raw
    lines: list[str] = []

    def walk(node: Any) -> None:
        if node is None:
            return
        if isinstance(node, str):
            if node.strip():
                lines.append(node)
            return
        if isinstance(node, dict):
            value = node.get("value")
            if isinstance(value, str) and value.strip():
                lines.append(value)
                return
            for key in ("pages", "blocks", "lines", "words", "items"):
                child = node.get(key)
                if child is not None:
                    walk(child)
            return
        if isinstance(node, (list, tuple)):
            for item in node:
                walk(item)

    walk(raw)
    return " ".join(lines)


def _extract_text(raw: Any) -> str:
    """Best-effort text extraction across PaddleOCR result shapes."""
    if raw is None:
        return ""
    if isinstance(raw, str):
        return raw
    lines: list[str] = []

    # PaddleOCR 3.x OCRResult mapping-like objects expose rec_texts.
    if hasattr(raw, "get") and not isinstance(raw, dict):
        try:
            rec_texts = raw.get("rec_texts")  # type: ignore[call-arg]
            if isinstance(rec_texts, list) and rec_texts:
                return " ".join(str(item) for item in rec_texts if item)
        except Exception:
            pass
    if isinstance(raw, dict) and "rec_texts" in raw:
        rec_texts = raw.get("rec_texts") or []
        if isinstance(rec_texts, list):
            return " ".join(str(item) for item in rec_texts if item)

    def walk(node: Any) -> None:
        if node is None:
            return
        if isinstance(node, str):
            lines.append(node)
            return
        if hasattr(node, "get") and not isinstance(node, dict):
            try:
                rec_texts = node.get("rec_texts")  # type: ignore[call-arg]
                if isinstance(rec_texts, list) and rec_texts:
                    lines.extend(str(item) for item in rec_texts if item)
                    return
            except Exception:
                pass
        if isinstance(node, dict):
            if "rec_texts" in node and isinstance(node["rec_texts"], list):
                lines.extend(str(item) for item in node["rec_texts"] if item)
                return
            for key in ("text", "rec_text", "transcription"):
                value = node.get(key)
                if isinstance(value, str):
                    lines.append(value)
                    return
            for value in node.values():
                walk(value)
            return
        if isinstance(node, (list, tuple)):
            # (text, confidence)
            if (
                len(node) == 2
                and isinstance(node[0], str)
                and isinstance(node[1], (int, float))
            ):
                lines.append(node[0])
                return
            # [box, (text, conf)]
            if len(node) == 2 and isinstance(node[1], (list, tuple)) and node[1]:
                maybe = node[1]
                if isinstance(maybe[0], str):
                    lines.append(maybe[0])
                    return
            for item in node:
                walk(item)

    walk(raw)
    return " ".join(lines)


def _levenshtein(reference: Any, hypothesis: Any) -> int:
    """Levenshtein distance for strings or token sequences."""
    ref_seq = list(reference)
    hyp_seq = list(hypothesis)
    n = len(ref_seq)
    m = len(hyp_seq)
    if n == 0:
        return m
    if m == 0:
        return n
    previous = list(range(m + 1))
    current = [0] * (m + 1)
    for i, ref_item in enumerate(ref_seq, start=1):
        current[0] = i
        for j, hyp_item in enumerate(hyp_seq, start=1):
            cost = 0 if ref_item == hyp_item else 1
            current[j] = min(
                previous[j] + 1,  # deletion
                current[j - 1] + 1,  # insertion
                previous[j - 1] + cost,  # substitution
            )
        previous, current = current, previous
    return previous[m]
