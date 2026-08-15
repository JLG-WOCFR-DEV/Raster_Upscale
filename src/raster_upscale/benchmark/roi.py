from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageChops, ImageEnhance

from raster_upscale.metrics.reference import compute_reference_metrics
from raster_upscale.runs.schema import RunRecord


def attach_roi_artifacts(
    run_directory: Path,
    record: RunRecord,
    rois: list[dict[str, Any]],
) -> None:
    """Extract post-inference regions using target-image coordinates."""
    if not rois or "reference_normalized" not in record.artifacts:
        return
    if record.geometry is None:
        raise ValueError("ROI extraction requires run geometry")

    input_path = run_directory / record.artifacts["input_normalized"]
    output_path = run_directory / record.artifacts["output"]
    reference_path = run_directory / record.artifacts["reference_normalized"]
    roi_directory = run_directory / "artifacts" / "rois"
    roi_directory.mkdir(parents=True, exist_ok=True)

    metrics: dict[str, Any] = {}
    with (
        Image.open(input_path) as input_image,
        Image.open(output_path) as output_image,
        Image.open(reference_path) as reference_image,
    ):
        input_image.load()
        output_image.load()
        reference_image.load()
        for raw_roi in rois:
            roi_id = _safe_id(str(raw_roi["id"]))
            label = str(raw_roi.get("label") or roi_id)
            x = int(raw_roi["x"])
            y = int(raw_roi["y"])
            width = int(raw_roi["width"])
            height = int(raw_roi["height"])
            target_box = _validated_target_box(
                x,
                y,
                width,
                height,
                reference_image.width,
                reference_image.height,
            )
            input_box = _map_box(
                target_box,
                reference_image.size,
                input_image.size,
            )

            output_crop = output_image.crop(target_box)
            reference_crop = reference_image.crop(target_box)
            input_crop = input_image.crop(input_box).resize(
                (width, height), Image.Resampling.NEAREST
            )

            input_destination = roi_directory / f"{roi_id}-input.png"
            output_destination = roi_directory / f"{roi_id}-output.png"
            reference_destination = roi_directory / f"{roi_id}-reference.png"
            difference_destination = roi_directory / f"{roi_id}-difference.png"

            _save_png(input_crop, input_destination, input_image.info.get("icc_profile"))
            _save_png(output_crop, output_destination, output_image.info.get("icc_profile"))
            _save_png(
                reference_crop,
                reference_destination,
                reference_image.info.get("icc_profile"),
            )
            _save_difference(reference_crop, output_crop, difference_destination)

            prefix = f"roi_{roi_id}"
            record.artifacts[f"{prefix}_input"] = input_destination.relative_to(
                run_directory
            ).as_posix()
            record.artifacts[f"{prefix}_output"] = output_destination.relative_to(
                run_directory
            ).as_posix()
            record.artifacts[f"{prefix}_reference"] = reference_destination.relative_to(
                run_directory
            ).as_posix()
            record.artifacts[f"{prefix}_difference"] = difference_destination.relative_to(
                run_directory
            ).as_posix()
            metrics[roi_id] = {
                "label": label,
                "box": {"x": x, "y": y, "width": width, "height": height},
                **compute_reference_metrics(output_destination, reference_destination),
            }

    record.quality_metrics["roi_metrics"] = metrics


def _validated_target_box(
    x: int,
    y: int,
    width: int,
    height: int,
    image_width: int,
    image_height: int,
) -> tuple[int, int, int, int]:
    if min(x, y) < 0 or min(width, height) <= 0:
        raise ValueError("ROI coordinates and dimensions are invalid")
    right = x + width
    bottom = y + height
    if right > image_width or bottom > image_height:
        raise ValueError(
            f"ROI {x},{y},{width},{height} exceeds {image_width}×{image_height}"
        )
    return x, y, right, bottom


def _map_box(
    box: tuple[int, int, int, int],
    source_size: tuple[int, int],
    destination_size: tuple[int, int],
) -> tuple[int, int, int, int]:
    source_width, source_height = source_size
    destination_width, destination_height = destination_size
    scale_x = destination_width / source_width
    scale_y = destination_height / source_height
    left, top, right, bottom = box
    mapped = (
        max(0, math.floor(left * scale_x)),
        max(0, math.floor(top * scale_y)),
        min(destination_width, math.ceil(right * scale_x)),
        min(destination_height, math.ceil(bottom * scale_y)),
    )
    if mapped[0] >= mapped[2] or mapped[1] >= mapped[3]:
        raise ValueError("ROI collapses when mapped to the input image")
    return mapped


def _save_png(image: Image.Image, path: Path, icc_profile: bytes | None) -> None:
    kwargs: dict[str, Any] = {}
    if icc_profile:
        kwargs["icc_profile"] = icc_profile
    image.save(path, format="PNG", **kwargs)


def _save_difference(
    reference: Image.Image,
    output: Image.Image,
    destination: Path,
) -> None:
    difference = ImageChops.difference(reference.convert("RGB"), output.convert("RGB"))
    difference = ImageEnhance.Contrast(difference).enhance(4.0)
    array = np.asarray(difference, dtype=np.uint16)
    array = np.clip(array + 8, 0, 255).astype(np.uint8)
    Image.fromarray(array, mode="RGB").save(destination, format="PNG")


def _safe_id(value: str) -> str:
    safe = re.sub(r"[^a-zA-Z0-9-]+", "-", value).strip("-").lower()
    return safe[:48] or "region"
