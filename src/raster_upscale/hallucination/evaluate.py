from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from raster_upscale.hallucination.chart import GlyphBox, GlyphChart, load_glyph_chart
from raster_upscale.hallucination.lines import (
    LineChart,
    LineSpec,
    load_line_chart,
    nearest_scale_mask,
    rasterize_line,
)
from raster_upscale.hallucination.schema import (
    GlyphHallucinationEvaluation,
    GlyphHallucinationSeedStudy,
    GlyphRegionObservation,
    GlyphSeedObservation,
    LineHallucinationEvaluation,
    LineRegionObservation,
)
from raster_upscale.image.io import sha256_file
from raster_upscale.storage import write_json_atomic

DEFAULT_INK_THRESHOLD = 32
DEFAULT_MARGIN = 3
BEAD_RELATIVE_THRESHOLD = 0.75
JUNCTION_SOURCE_RADIUS = 2


def evaluate_glyph_hallucination(
    output_path: Path,
    chart: GlyphChart,
    *,
    scale: int,
    ink_threshold: int = DEFAULT_INK_THRESHOLD,
    margin_px: int = DEFAULT_MARGIN,
) -> GlyphHallucinationEvaluation:
    if scale < 1:
        raise ValueError("glyph hallucination scale must be a positive integer")
    with Image.open(output_path) as output_image:
        output_image.load()
        luma = np.asarray(output_image.convert("L"))
    expected = (chart.width * scale, chart.height * scale)
    if (luma.shape[1], luma.shape[0]) != expected:
        raise ValueError(
            f"output geometry {luma.shape[1]}×{luma.shape[0]} does not match "
            f"scaled glyph chart {expected[0]}×{expected[1]}"
        )
    ink = luma > ink_threshold
    source_mask = np.asarray(
        Image.fromarray(chart.mask.astype(np.uint8) * 255, mode="L").resize(
            expected,
            resample=Image.Resampling.NEAREST,
        )
    ) > 127
    margin = margin_px * scale
    stroke_core = _binary_erode(source_mask, margin)
    near_field = _binary_dilate(source_mask, margin) & ~source_mask
    counters = _interior_holes(source_mask)
    exterior = _flood_from_border(~source_mask)
    far_field = exterior & ~_binary_dilate(source_mask, margin + 8 * scale)
    counter_core = _binary_erode(counters, max(1, margin // 2))

    glyphs = [
        _observe_glyph(box, ink, source_mask, scale, margin)
        for box in chart.glyphs
    ]
    return GlyphHallucinationEvaluation(
        created_at=datetime.now(UTC),
        protocol="glyph-addition-deletion-v2",
        scale=scale,
        ink_threshold=ink_threshold,
        margin_px=margin_px,
        far_field_addition_fraction=_fraction(ink & far_field, far_field),
        stroke_deletion_fraction=_fraction(~ink & stroke_core, stroke_core),
        near_field_addition_fraction=_fraction(ink & near_field, near_field),
        counter_fill_fraction=_fraction(ink & counter_core, counter_core),
        glyphs=glyphs,
        artifacts={
            "output": str(output_path),
            "chart": str(chart.path),
            "mask": str(chart.mask_path),
        },
        limitations=[
            "Addition is ink in a masked-empty region; deletion is missing ink in a "
            "stroke interior. Edge pixels inside the margin are excluded.",
            "This is not OCR, not a VLM judgment, and not a product hallucination score.",
            "Counter-fill is ink inside a closed hole (0, 4, 6, 8, 9). It is not far-field addition.",
            "S6 remains open: human calibration and other hallucination classes are pending. "
            "best-of-n stays forbidden.",
        ],
    )


def evaluate_glyph_hallucination_from_paths(
    output_path: Path,
    chart_directory: Path,
    *,
    scale: int,
    report_path: Path | None = None,
) -> GlyphHallucinationEvaluation:
    chart = load_glyph_chart(chart_directory)
    record = evaluate_glyph_hallucination(output_path, chart, scale=scale)
    if report_path is not None:
        write_json_atomic(report_path, record.model_dump(mode="json"))
    return record


def _observe_glyph(
    box: GlyphBox,
    ink: NDArray[np.bool_],
    source_mask: NDArray[np.bool_],
    scale: int,
    margin: int,
) -> GlyphRegionObservation:
    x0, y0 = box.x * scale, box.y * scale
    x1, y1 = x0 + box.width * scale, y0 + box.height * scale
    local_ink = ink[y0:y1, x0:x1]
    local_mask = source_mask[y0:y1, x0:x1]
    stroke_core = _binary_erode(local_mask, margin)
    near_field = _binary_dilate(local_mask, margin) & ~local_mask
    counter_core = _binary_erode(_interior_holes(local_mask), max(1, margin // 2))
    return GlyphRegionObservation(
        glyph_id=box.glyph_id,
        character=box.character,
        x=x0,
        y=y0,
        width=box.width * scale,
        height=box.height * scale,
        stroke_deletion_fraction=_fraction(~local_ink & stroke_core, stroke_core),
        near_field_addition_fraction=_fraction(local_ink & near_field, near_field),
        counter_fill_fraction=_fraction(local_ink & counter_core, counter_core),
    )


def evaluate_line_hallucination(
    output_path: Path,
    chart: LineChart,
    *,
    scale: int,
    ink_threshold: int = DEFAULT_INK_THRESHOLD,
    margin_px: int = DEFAULT_MARGIN,
) -> LineHallucinationEvaluation:
    if scale < 1:
        raise ValueError("line hallucination scale must be a positive integer")
    with Image.open(output_path) as output_image:
        output_image.load()
        luma = np.asarray(output_image.convert("L"))
    expected = (chart.width * scale, chart.height * scale)
    if (luma.shape[1], luma.shape[0]) != expected:
        raise ValueError(
            f"output geometry {luma.shape[1]}×{luma.shape[0]} does not match "
            f"scaled line chart {expected[0]}×{expected[1]}"
        )
    ink = luma > ink_threshold
    source_mask = nearest_scale_mask(chart.mask, scale)
    margin = margin_px * scale
    corridor = _binary_dilate(source_mask, margin) & ~source_mask
    exterior = _flood_from_border(~source_mask)
    far_field = exterior & ~_binary_dilate(source_mask, margin + 8 * scale)
    junction = _junction_mask(chart.lines, chart.width, chart.height)
    shaft = chart.mask & ~junction
    halo_support = _binary_dilate(nearest_scale_mask(junction, scale), margin) & ~source_mask
    return LineHallucinationEvaluation(
        created_at=datetime.now(UTC),
        protocol="line-addition-break-v2",
        scale=scale,
        ink_threshold=ink_threshold,
        margin_px=margin_px,
        far_field_addition_fraction=_fraction(ink & far_field, far_field),
        stroke_break_fraction=_block_miss_fraction(ink, chart.mask, scale),
        corridor_addition_fraction=_fraction(ink & corridor, corridor),
        stroke_bead_fraction=_bead_fraction(_block_means(luma, shaft, scale)),
        junction_halo_fraction=_fraction(ink & halo_support, halo_support),
        lines=[
            _observe_line(line, ink, luma, junction, chart.width, chart.height, scale, margin)
            for line in chart.lines
        ],
        artifacts={
            "output": str(output_path),
            "chart": str(chart.path),
            "mask": str(chart.mask_path),
        },
        limitations=[
            "A stroke break is a source-line pixel whose entire scaled block is below the "
            "ink threshold. Corridor addition is ink beside the line, including resample blur.",
            "A bead is a shaft pixel (away from crossings) whose block-mean luma is below "
            f"{BEAD_RELATIVE_THRESHOLD}× the shaft 90th percentile. Junction halo is "
            "corridor ink near where two lines approach.",
            "Neither metric scores colour fringing, slight width change near the median, "
            "or a product hallucination score. best-of-n stays forbidden.",
            "Far-field addition is ink reachable from the image border and away from lines.",
        ],
    )


def evaluate_line_hallucination_from_paths(
    output_path: Path,
    chart_directory: Path,
    *,
    scale: int,
    report_path: Path | None = None,
) -> LineHallucinationEvaluation:
    chart = load_line_chart(chart_directory)
    record = evaluate_line_hallucination(output_path, chart, scale=scale)
    if report_path is not None:
        write_json_atomic(report_path, record.model_dump(mode="json"))
    return record


def _observe_line(
    line: LineSpec,
    ink: NDArray[np.bool_],
    luma: NDArray[np.uint8],
    junction: NDArray[np.bool_],
    width: int,
    height: int,
    scale: int,
    margin: int,
) -> LineRegionObservation:
    local_source = rasterize_line(line, width, height)
    local = nearest_scale_mask(local_source, scale)
    corridor = _binary_dilate(local, margin) & ~local
    shaft = local_source & ~junction
    return LineRegionObservation(
        line_id=line.line_id,
        kind=line.kind,
        stroke_break_fraction=_block_miss_fraction(ink, local_source, scale),
        corridor_addition_fraction=_fraction(ink & corridor, corridor),
        stroke_bead_fraction=_bead_fraction(_block_means(luma, shaft, scale)),
    )


def summarize_glyph_seed_study(
    evaluations: list[tuple[int, Path, GlyphHallucinationEvaluation]],
    *,
    engine: str,
    scale: int,
    output_path: Path | None = None,
) -> GlyphHallucinationSeedStudy:
    if not evaluations:
        raise ValueError("a glyph seed study requires at least one evaluation")
    far_fields = [record.far_field_addition_fraction for _seed, _path, record in evaluations]
    counters = [
        record.counter_fill_fraction
        for _seed, _path, record in evaluations
        if record.counter_fill_fraction is not None
    ]
    study = GlyphHallucinationSeedStudy(
        created_at=datetime.now(UTC),
        engine=engine,
        scale=scale,
        seeds=[seed for seed, _path, _record in evaluations],
        far_field_positive_rate=round(
            sum(1 for value in far_fields if value > 0) / len(far_fields),
            8,
        ),
        far_field_max=max(far_fields),
        counter_fill_max=max(counters) if counters else None,
        observations=[
            GlyphSeedObservation(
                seed=seed,
                far_field_addition_fraction=record.far_field_addition_fraction,
                stroke_deletion_fraction=record.stroke_deletion_fraction,
                near_field_addition_fraction=record.near_field_addition_fraction,
                counter_fill_fraction=record.counter_fill_fraction,
                report_sha256=sha256_file(path),
            )
            for seed, path, record in evaluations
        ],
        artifacts={
            "reports": ",".join(str(path) for _seed, path, _record in evaluations)
        },
        limitations=[
            "Positive rate is the share of seeds with far-field addition > 0. It is not "
            "a probability calibrated to real documents.",
            "A small seed panel cannot prove the absence of hallucination.",
            "best-of-n selection from these seeds is forbidden.",
        ],
    )
    if output_path is not None:
        write_json_atomic(output_path, study.model_dump(mode="json"))
    return study


def _interior_holes(stroke: NDArray[np.bool_]) -> NDArray[np.bool_]:
    empty = ~stroke
    return empty & ~_flood_from_border(empty)


def _flood_from_border(empty: NDArray[np.bool_]) -> NDArray[np.bool_]:
    height, width = empty.shape
    reachable = np.zeros_like(empty, dtype=bool)
    stack = [
        (y, x)
        for y, x in (
            *[(0, x) for x in range(width)],
            *[(height - 1, x) for x in range(width)],
            *[(y, 0) for y in range(height)],
            *[(y, width - 1) for y in range(height)],
        )
        if empty[y, x]
    ]
    while stack:
        y, x = stack.pop()
        if reachable[y, x]:
            continue
        reachable[y, x] = True
        if y > 0 and empty[y - 1, x] and not reachable[y - 1, x]:
            stack.append((y - 1, x))
        if y + 1 < height and empty[y + 1, x] and not reachable[y + 1, x]:
            stack.append((y + 1, x))
        if x > 0 and empty[y, x - 1] and not reachable[y, x - 1]:
            stack.append((y, x - 1))
        if x + 1 < width and empty[y, x + 1] and not reachable[y, x + 1]:
            stack.append((y, x + 1))
    return reachable


def _junction_mask(lines: tuple[LineSpec, ...] | list[LineSpec], width: int, height: int) -> NDArray[np.bool_]:
    masks = [rasterize_line(line, width, height) for line in lines]
    overlap = np.zeros((height, width), dtype=bool)
    dilated = [
        _binary_dilate(mask, JUNCTION_SOURCE_RADIUS) if JUNCTION_SOURCE_RADIUS else mask
        for mask in masks
    ]
    for index, first in enumerate(dilated):
        for second in dilated[index + 1 :]:
            overlap |= first & second
    return overlap


def _block_means(
    luma: NDArray[np.uint8],
    source_mask: NDArray[np.bool_],
    scale: int,
) -> NDArray[np.float64]:
    height, width = source_mask.shape
    if luma.shape != (height * scale, width * scale):
        raise ValueError(
            f"luma geometry {luma.shape[1]}×{luma.shape[0]} does not match "
            f"scaled source mask {width * scale}×{height * scale}"
        )
    if scale == 1:
        means = luma.astype(np.float64)
    else:
        means = luma.reshape(height, scale, width, scale).mean(axis=(1, 3), dtype=np.float64)
    return means[source_mask]


def _bead_fraction(values: NDArray[np.float64]) -> float:
    if values.size == 0:
        return 0.0
    reference = float(np.quantile(values, 0.9))
    if reference <= 0:
        return 0.0
    return round(
        float(np.count_nonzero(values < BEAD_RELATIVE_THRESHOLD * reference)) / values.size,
        8,
    )


def _block_miss_fraction(
    ink: NDArray[np.bool_],
    source_mask: NDArray[np.bool_],
    scale: int,
) -> float:
    total = int(np.count_nonzero(source_mask))
    if total == 0:
        return 0.0
    if scale == 1:
        return _fraction(~ink & source_mask, source_mask)
    height, width = source_mask.shape
    if ink.shape != (height * scale, width * scale):
        raise ValueError(
            f"ink geometry {ink.shape[1]}×{ink.shape[0]} does not match "
            f"scaled source mask {width * scale}×{height * scale}"
        )
    covered = ink.reshape(height, scale, width, scale).any(axis=(1, 3))
    return _fraction(source_mask & ~covered, source_mask)


def _fraction(numerator: NDArray[np.bool_], support: NDArray[np.bool_]) -> float:
    total = int(np.count_nonzero(support))
    if total == 0:
        return 0.0
    return round(float(np.count_nonzero(numerator)) / total, 8)


def _binary_erode(mask: NDArray[np.bool_], radius: int) -> NDArray[np.bool_]:
    return _binary_shift_reduce(mask, radius, combine="and", pad_value=False)


def _binary_dilate(mask: NDArray[np.bool_], radius: int) -> NDArray[np.bool_]:
    return _binary_shift_reduce(mask, radius, combine="or", pad_value=False)


def _binary_shift_reduce(
    mask: NDArray[np.bool_],
    radius: int,
    *,
    combine: str,
    pad_value: bool,
) -> NDArray[np.bool_]:
    if radius < 1:
        return mask
    padded = np.pad(mask, radius, mode="constant", constant_values=pad_value)
    result = np.ones_like(mask, dtype=bool) if combine == "and" else np.zeros_like(mask, dtype=bool)
    height, width = mask.shape
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            if dx * dx + dy * dy > radius * radius:
                continue
            window = padded[radius + dy : radius + dy + height, radius + dx : radius + dx + width]
            if combine == "and":
                result &= window
            else:
                result |= window
    return result
