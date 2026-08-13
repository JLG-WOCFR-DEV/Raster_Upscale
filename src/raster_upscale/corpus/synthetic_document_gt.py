"""Frozen ground-truth strings for the synthetic text-ui-document renderer.

Must stay in lockstep with ``generate._draw_document``. Used as OCR GT so
synthetic S8 cells are not OCR-vs-OCR of the reference image.
"""

from __future__ import annotations

import re

from raster_upscale.metrics.ocr import AnnotationField

_CASE_RE = re.compile(
    r"^text-ui-document-(?P<variant>\d+)-s(?P<scale>\d+)"
    r"(?:-j(?P<jpeg>\d+))?(?:-sev(?P<severity>mild|moderate|severe))?(?:-m(?P<medoid>\d+))?$"
)

_BODY_LINES = (
    "Fidelity report",
    "ABCDEF 0123456789",
    "Il1 O0 rn m 8B",
    "Scale x4 / seed 42",
    "No invented glyphs",
)


def parse_synthetic_document_case(case_id: str) -> dict[str, str | int] | None:
    match = _CASE_RE.match(case_id)
    if not match:
        return None
    jpeg = match.group("jpeg")
    return {
        "variant": int(match.group("variant")),
        "scale": int(match.group("scale")),
        "jpeg": int(jpeg) if jpeg is not None else None,
        "severity": match.group("severity") or "",
    }


def synthetic_document_fields(variant: int) -> list[AnnotationField]:
    header = f"UPSCALE / CASE {variant:02d}"
    lines = (header, *_BODY_LINES)
    return [
        AnnotationField(id=f"line-{index}", text=line, box=(0, index, 8, index + 1), label="text")
        for index, line in enumerate(lines)
    ]


def synthetic_document_text(variant: int) -> str:
    return " ".join(field.text for field in synthetic_document_fields(variant))
