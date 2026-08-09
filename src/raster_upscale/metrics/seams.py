from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

Orientation = Literal["vertical", "horizontal"]
_PREVIEW_MAX_SIZE = (1400, 1000)


@dataclass(frozen=True)
class SeamBoundaryDiagnostic:
    orientation: Orientation
    position_px: int
    mean_boundary_gradient: float
    mean_local_gradient: float
    mean_excess: float
    p95_excess: float
    max_excess: float
    suspicious_fraction: float
    signed_coherence: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "orientation": self.orientation,
            "position_px": self.position_px,
            "mean_boundary_gradient": round(self.mean_boundary_gradient, 6),
            "mean_local_gradient": round(self.mean_local_gradient, 6),
            "mean_excess": round(self.mean_excess, 6),
            "p95_excess": round(self.p95_excess, 6),
            "max_excess": round(self.max_excess, 6),
            "suspicious_fraction": round(self.suspicious_fraction, 6),
            "signed_coherence": round(self.signed_coherence, 6),
        }


def compute_seam_metrics(
    output_path: Path,
    *,
    vertical_boundaries: Sequence[int] = (),
    horizontal_boundaries: Sequence[int] = (),
    reference_path: Path | None = None,
    source_path: Path | None = None,
    preview_path: Path | None = None,
    comparison_window: int = 6,
    absolute_threshold: float = 3.0,
    ratio_threshold: float = 1.5,
) -> tuple[dict[str, Any], Path | None]:
    """Measure discontinuities aligned to declared tile-core boundaries.

    The detector operates on a residual image rather than on output pixels directly.
    With a ground-truth reference, the residual is output minus reference. Otherwise the
    normalized source is resized bicubically and used as a conservative structural baseline.
    This suppresses legitimate image edges that happen to cross a tile boundary.

    The metrics are diagnostics, not a validated perceptual quality score. They must not be
    used as a pass/fail gate until calibrated against human inspection on real model outputs.
    """

    if comparison_window < 2:
        raise ValueError("comparison_window must be >= 2")
    if absolute_threshold < 0:
        raise ValueError("absolute_threshold must be >= 0")
    if ratio_threshold < 1:
        raise ValueError("ratio_threshold must be >= 1")

    with Image.open(output_path) as raw_output:
        output_rgb = ImageOps.exif_transpose(raw_output).convert("RGB")
        output_rgb.load()

    width, height = output_rgb.size
    vertical = _normalise_boundaries(vertical_boundaries, limit=width)
    horizontal = _normalise_boundaries(horizontal_boundaries, limit=height)
    if not vertical and not horizontal:
        return {}, None

    baseline_rgb, comparison_mode = _comparison_image(
        output_size=output_rgb.size,
        reference_path=reference_path,
        source_path=source_path,
    )
    output_luma = _luma(output_rgb)
    baseline_luma = _luma(baseline_rgb)
    residual = output_luma - baseline_luma

    diagnostics: list[SeamBoundaryDiagnostic] = []
    diagnostics.extend(
        _analyse_boundary(
            residual,
            orientation="vertical",
            position=position,
            window=comparison_window,
            absolute_threshold=absolute_threshold,
            ratio_threshold=ratio_threshold,
        )
        for position in vertical
    )
    diagnostics.extend(
        _analyse_boundary(
            residual,
            orientation="horizontal",
            position=position,
            window=comparison_window,
            absolute_threshold=absolute_threshold,
            ratio_threshold=ratio_threshold,
        )
        for position in horizontal
    )

    mean_excesses = np.asarray([item.mean_excess for item in diagnostics], dtype=np.float64)
    p95_excesses = np.asarray([item.p95_excess for item in diagnostics], dtype=np.float64)
    suspicious_fractions = np.asarray(
        [item.suspicious_fraction for item in diagnostics], dtype=np.float64
    )
    coherences = np.asarray([item.signed_coherence for item in diagnostics], dtype=np.float64)

    metrics: dict[str, Any] = {
        "seam_analysis_mode": comparison_mode,
        "seam_boundary_count": len(diagnostics),
        "seam_vertical_boundary_count": len(vertical),
        "seam_horizontal_boundary_count": len(horizontal),
        "seam_mean_boundary_excess_luma": round(float(mean_excesses.mean()), 6),
        "seam_max_boundary_mean_excess_luma": round(float(mean_excesses.max()), 6),
        "seam_max_boundary_p95_excess_luma": round(float(p95_excesses.max()), 6),
        "seam_mean_suspicious_fraction": round(float(suspicious_fractions.mean()), 6),
        "seam_max_suspicious_fraction": round(float(suspicious_fractions.max()), 6),
        "seam_max_signed_coherence": round(float(coherences.max()), 6),
        "seam_absolute_threshold_luma": absolute_threshold,
        "seam_ratio_threshold": ratio_threshold,
        "seam_boundaries": [item.to_dict() for item in diagnostics],
    }

    generated_preview: Path | None = None
    if preview_path is not None:
        generated_preview = _write_preview(
            output_rgb,
            diagnostics,
            preview_path,
            absolute_threshold=absolute_threshold,
        )
    return metrics, generated_preview


def _comparison_image(
    *,
    output_size: tuple[int, int],
    reference_path: Path | None,
    source_path: Path | None,
) -> tuple[Image.Image, str]:
    if reference_path is not None:
        with Image.open(reference_path) as raw_reference:
            reference = ImageOps.exif_transpose(raw_reference).convert("RGB")
            reference.load()
        if reference.size != output_size:
            raise ValueError(
                f"Reference size {reference.size} does not match output size {output_size}"
            )
        return reference, "reference-residual"

    if source_path is not None:
        with Image.open(source_path) as raw_source:
            source = ImageOps.exif_transpose(raw_source).convert("RGB")
            source.load()
        return source.resize(output_size, Image.Resampling.BICUBIC), "bicubic-source-residual"

    return Image.new("RGB", output_size, (0, 0, 0)), "output-only"


def _analyse_boundary(
    residual: np.ndarray,
    *,
    orientation: Orientation,
    position: int,
    window: int,
    absolute_threshold: float,
    ratio_threshold: float,
) -> SeamBoundaryDiagnostic:
    if orientation == "vertical":
        signed = residual[:, position] - residual[:, position - 1]
        gradients = np.abs(np.diff(residual, axis=1))
        boundary_index = position - 1
        local = _parallel_gradients(gradients, boundary_index, axis=1, window=window)
    else:
        signed = residual[position, :] - residual[position - 1, :]
        gradients = np.abs(np.diff(residual, axis=0))
        boundary_index = position - 1
        local = _parallel_gradients(gradients, boundary_index, axis=0, window=window)

    boundary = np.abs(signed)
    if local.size:  # noqa: SIM108 - array fallback is clearer expanded
        local_baseline = np.median(local, axis=0)
    else:
        local_baseline = np.zeros_like(boundary)
    positive_excess = np.maximum(boundary - local_baseline, 0.0)
    ratio = (boundary + 1.0) / (local_baseline + 1.0)
    suspicious = (positive_excess >= absolute_threshold) & (ratio >= ratio_threshold)
    absolute_mean = float(np.mean(boundary))
    coherence = (
        float(abs(np.mean(signed)) / (absolute_mean + 1e-6)) if signed.size else 0.0
    )
    return SeamBoundaryDiagnostic(
        orientation=orientation,
        position_px=position,
        mean_boundary_gradient=absolute_mean,
        mean_local_gradient=float(np.mean(local_baseline)),
        mean_excess=float(np.mean(positive_excess)),
        p95_excess=float(np.percentile(positive_excess, 95)),
        max_excess=float(np.max(positive_excess)),
        suspicious_fraction=float(np.mean(suspicious)),
        signed_coherence=min(1.0, coherence),
    )


def _parallel_gradients(
    gradients: np.ndarray,
    boundary_index: int,
    *,
    axis: int,
    window: int,
) -> np.ndarray:
    limit = gradients.shape[axis]
    indices = [
        index
        for index in range(max(0, boundary_index - window), min(limit, boundary_index + window + 1))
        if index != boundary_index
    ]
    if not indices:
        sample_shape = gradients.shape[0] if axis == 1 else gradients.shape[1]
        return np.empty((0, sample_shape), dtype=np.float32)
    if axis == 1:
        return np.stack([gradients[:, index] for index in indices], axis=0)
    return np.stack([gradients[index, :] for index in indices], axis=0)


def _normalise_boundaries(values: Iterable[int], *, limit: int) -> tuple[int, ...]:
    return tuple(sorted({int(value) for value in values if 0 < int(value) < limit}))


def _luma(image: Image.Image) -> np.ndarray:
    rgb = np.asarray(image, dtype=np.float32)
    return rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722


def _write_preview(
    output: Image.Image,
    diagnostics: Sequence[SeamBoundaryDiagnostic],
    destination: Path,
    *,
    absolute_threshold: float,
) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    preview = output.copy()
    preview.thumbnail(_PREVIEW_MAX_SIZE, Image.Resampling.LANCZOS)
    scale_x = preview.width / output.width
    scale_y = preview.height / output.height
    draw = ImageDraw.Draw(preview, "RGBA")
    font = ImageFont.load_default()

    for item in diagnostics:
        severity = min(1.0, item.mean_excess / max(absolute_threshold * 2.0, 1.0))
        alpha = int(100 + 155 * severity)
        width = 1 + int(round(severity * 3))
        if item.orientation == "vertical":
            coordinate = int(round(item.position_px * scale_x))
            draw.line((coordinate, 0, coordinate, preview.height), fill=(220, 55, 55, alpha), width=width)
            label_position = (min(coordinate + 3, max(0, preview.width - 90)), 4)
        else:
            coordinate = int(round(item.position_px * scale_y))
            draw.line((0, coordinate, preview.width, coordinate), fill=(220, 55, 55, alpha), width=width)
            label_position = (4, min(coordinate + 3, max(0, preview.height - 14)))
        label = f"{item.orientation[0].upper()}{item.position_px} Δ{item.mean_excess:.2f}"
        box = draw.textbbox(label_position, label, font=font)
        draw.rectangle(box, fill=(0, 0, 0, 155))
        draw.text(label_position, label, fill=(255, 255, 255, 230), font=font)

    preview.save(destination, format="PNG")
    return destination
