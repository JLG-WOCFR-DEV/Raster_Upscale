"""Text-oriented diagnostics that do not require an OCR engine.

These metrics compare high-frequency structure between an output and a reference.
They are useful for text-ui / document families when tesseract/easyocr is unavailable.
They are not a substitute for transcription accuracy.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageFilter


def compute_text_structure_metrics(output_path: Path, reference_path: Path) -> dict[str, Any]:
    with Image.open(output_path) as output_image, Image.open(reference_path) as reference_image:
        output_l = output_image.convert("L")
        reference_l = reference_image.convert("L")
        if output_l.size != reference_l.size:
            raise ValueError(
                f"Output size {output_l.size} does not match reference size {reference_l.size}"
            )
        output = np.asarray(output_l, dtype=np.float32)
        reference = np.asarray(reference_l, dtype=np.float32)
        output_edges = np.asarray(output_l.filter(ImageFilter.FIND_EDGES), dtype=np.float32)
        reference_edges = np.asarray(reference_l.filter(ImageFilter.FIND_EDGES), dtype=np.float32)

    edge_mae = float(np.mean(np.abs(output_edges - reference_edges)))
    edge_energy_output = float(np.mean(output_edges))
    edge_energy_reference = float(np.mean(reference_edges))
    energy_ratio = (
        edge_energy_output / edge_energy_reference if edge_energy_reference > 1e-6 else 0.0
    )
    # Gradient magnitude via simple finite differences.
    output_gx = np.diff(output, axis=1, prepend=output[:, :1])
    output_gy = np.diff(output, axis=0, prepend=output[:1, :])
    reference_gx = np.diff(reference, axis=1, prepend=reference[:, :1])
    reference_gy = np.diff(reference, axis=0, prepend=reference[:1, :])
    output_grad = np.hypot(output_gx, output_gy)
    reference_grad = np.hypot(reference_gx, reference_gy)
    gradient_mae = float(np.mean(np.abs(output_grad - reference_grad)))
    # High-edge regions in the reference (proxy for glyph strokes).
    threshold = float(np.percentile(reference_edges, 85))
    mask = reference_edges >= threshold
    if np.any(mask):
        stroke_edge_mae = float(np.mean(np.abs(output_edges[mask] - reference_edges[mask])))
        stroke_coverage = float(np.mean(output_edges[mask] > threshold * 0.5))
    else:
        stroke_edge_mae = edge_mae
        stroke_coverage = 0.0

    return {
        "text_edge_mae": round(edge_mae, 6),
        "text_edge_energy_ratio": round(energy_ratio, 6),
        "text_gradient_mae": round(gradient_mae, 6),
        "text_stroke_edge_mae": round(stroke_edge_mae, 6),
        "text_stroke_coverage": round(stroke_coverage, 6),
        "text_metric_backend": "edge-proxy-no-ocr",
    }
