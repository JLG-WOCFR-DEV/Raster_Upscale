from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

import numpy as np
from jinja2 import Environment, select_autoescape
from PIL import Image, ImageChops, ImageEnhance, ImageOps

from raster_upscale.postprocess.diagnostics import load_postprocess_diagnostics
from raster_upscale.postprocess.schema import (
    DiagnosticCategory,
    PostprocessDiagnosticRecord,
)
from raster_upscale.runs.schema import RunRecord

PREVIEW_MAX_SIZE = (1400, 1000)
_TEMPLATE_ENV = Environment(
    autoescape=select_autoescape(
        enabled_extensions=("html", "xml", "j2"),
        default_for_string=True,
    ),
    auto_reload=False,
)


def build_report(run_directory: Path, record: RunRecord) -> Path:
    artifacts = run_directory / "artifacts"
    artifacts.mkdir(parents=True, exist_ok=True)

    input_path = run_directory / record.artifacts["input_normalized"]
    output_path = run_directory / record.artifacts["output"]
    input_preview = artifacts / "input-preview.png"
    output_preview = artifacts / "output-preview.png"
    difference_preview = artifacts / "difference-preview.png"

    _make_preview(input_path, input_preview)
    _make_preview(output_path, output_preview)
    _make_difference_preview(input_path, output_path, difference_preview)

    record.artifacts.update(
        {
            "input_preview": input_preview.relative_to(run_directory).as_posix(),
            "output_preview": output_preview.relative_to(run_directory).as_posix(),
            "difference_preview": difference_preview.relative_to(run_directory).as_posix(),
        }
    )
    if "reference_normalized" in record.artifacts:
        reference_path = run_directory / record.artifacts["reference_normalized"]
        reference_preview = artifacts / "reference-preview.png"
        reference_difference = artifacts / "reference-difference-preview.png"
        _make_preview(reference_path, reference_preview)
        _make_direct_difference_preview(reference_path, output_path, reference_difference)
        record.artifacts["reference_preview"] = reference_preview.relative_to(
            run_directory
        ).as_posix()
        record.artifacts["reference_difference_preview"] = reference_difference.relative_to(
            run_directory
        ).as_posix()

    template_text = (
        resources.files("raster_upscale.reporting") / "report.html.j2"
    ).read_text(encoding="utf-8")
    template = _TEMPLATE_ENV.from_string(template_text)
    roi_views = _build_roi_views(record)
    postprocess = load_postprocess_diagnostics(run_directory, record)
    postprocess_metric_ids = set(postprocess.metric_values) if postprocess else set()
    scalar_quality_metrics = {
        key: value
        for key, value in record.quality_metrics.items()
        if not isinstance(value, (dict, list)) and key not in postprocess_metric_ids
    }
    scalar_adapter_metrics = {
        key: value
        for key, value in record.adapter_metrics.items()
        if not isinstance(value, (dict, list))
    }
    rendered = template.render(
        run=record.model_dump(mode="json"),
        roi_views=roi_views,
        scalar_quality_metrics=scalar_quality_metrics,
        scalar_adapter_metrics=scalar_adapter_metrics,
        postprocess_groups=_postprocess_groups(postprocess),
        run_json=json.dumps(record.model_dump(mode="json"), indent=2, ensure_ascii=False),
    )
    destination = run_directory / "report.html"
    destination.write_text(rendered, encoding="utf-8")
    return destination


def _postprocess_groups(
    postprocess: PostprocessDiagnosticRecord | None,
) -> list[dict[str, object]]:
    if postprocess is None:
        return []
    labels = {
        DiagnosticCategory.GEOMETRY: "Geometry",
        DiagnosticCategory.ALPHA: "Alpha",
        DiagnosticCategory.ICC: "ICC profile",
        DiagnosticCategory.CLIPPING: "Encoded-RGB clipping",
        DiagnosticCategory.REDGRADATION: "Source redgradation",
        DiagnosticCategory.SEAMS: "Tile seams",
    }
    return [
        {
            "category": category.value,
            "label": labels[category],
            "signals": [
                signal.model_dump(mode="json")
                for signal in postprocess.signals
                if signal.category is category
            ],
        }
        for category in DiagnosticCategory
    ]


def _make_preview(source: Path, destination: Path) -> None:
    with Image.open(source) as image:
        prepared: Image.Image = ImageOps.exif_transpose(image)
        prepared.thumbnail(PREVIEW_MAX_SIZE, Image.Resampling.LANCZOS)
        if prepared.mode not in {"RGB", "RGBA", "L", "LA"}:
            prepared = prepared.convert("RGB")
        prepared.save(destination, format="PNG")


def _make_difference_preview(source: Path, output: Path, destination: Path) -> None:
    with Image.open(output) as output_image:
        output_rgb = output_image.convert("RGB")
        output_rgb.thumbnail(PREVIEW_MAX_SIZE, Image.Resampling.LANCZOS)
        comparison_size = output_rgb.size

    with Image.open(source) as source_image:
        source_rgb = source_image.convert("RGB").resize(comparison_size, Image.Resampling.BICUBIC)

    difference = ImageChops.difference(output_rgb, source_rgb)
    difference = ImageEnhance.Contrast(difference).enhance(4.0)

    # Keep a visible neutral floor so black does not ambiguously mean a failed artifact.
    array = np.asarray(difference, dtype=np.uint16)
    array = np.clip(array + 8, 0, 255).astype(np.uint8)
    Image.fromarray(array, mode="RGB").save(destination, format="PNG")


def _make_direct_difference_preview(
    reference: Path,
    output: Path,
    destination: Path,
) -> None:
    with Image.open(reference) as reference_image, Image.open(output) as output_image:
        reference_rgb = reference_image.convert("RGB")
        output_rgb = output_image.convert("RGB")
        if reference_rgb.size != output_rgb.size:
            raise ValueError("Reference and output sizes must match")
        reference_rgb.thumbnail(PREVIEW_MAX_SIZE, Image.Resampling.LANCZOS)
        output_rgb = output_rgb.resize(reference_rgb.size, Image.Resampling.LANCZOS)
        difference = ImageChops.difference(output_rgb, reference_rgb)
        difference = ImageEnhance.Contrast(difference).enhance(4.0)
        array = np.asarray(difference, dtype=np.uint16)
        array = np.clip(array + 8, 0, 255).astype(np.uint8)
        Image.fromarray(array, mode="RGB").save(destination, format="PNG")


def _build_roi_views(record: RunRecord) -> list[dict[str, object]]:
    views: list[dict[str, object]] = []
    roi_metrics = record.quality_metrics.get("roi_metrics", {})
    if not isinstance(roi_metrics, dict):
        roi_metrics = {}
    for roi in record.context.get("rois", []):
        if not isinstance(roi, dict) or "id" not in roi:
            continue
        roi_id = str(roi["id"])
        prefix = f"roi_{roi_id}"
        required = (
            f"{prefix}_input",
            f"{prefix}_output",
            f"{prefix}_reference",
            f"{prefix}_difference",
        )
        if not all(key in record.artifacts for key in required):
            continue
        views.append(
            {
                "id": roi_id,
                "label": str(roi.get("label") or roi_id),
                "input": record.artifacts[f"{prefix}_input"],
                "output": record.artifacts[f"{prefix}_output"],
                "reference": record.artifacts[f"{prefix}_reference"],
                "difference": record.artifacts[f"{prefix}_difference"],
                "metrics": roi_metrics.get(roi_id, {}),
            }
        )
    return views
