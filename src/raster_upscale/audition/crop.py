from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from raster_upscale.audition.schema import AuditionCropArtifact, AuditionRoiPlan
from raster_upscale.image.io import assert_execution_bit_depth, inspect_image, sha256_file


def _save_private_png(image: Image.Image, destination: Path, *, icc: bytes | None) -> None:
    temporary = destination.with_name(
        f".{destination.name}.{os.getpid()}-{uuid.uuid4().hex}.tmp"
    )
    try:
        save_kwargs: dict[str, Any] = {}
        if icc:
            save_kwargs["icc_profile"] = icc
        image.save(temporary, format="PNG", **save_kwargs)
        with temporary.open("rb") as stream:
            os.fsync(stream.fileno())
        if os.name != "nt":
            temporary.chmod(0o600)
        os.replace(temporary, destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def prepare_audition_crop(
    source: Path,
    destination: Path,
    plan: AuditionRoiPlan,
) -> AuditionCropArtifact:
    source = source.expanduser()
    if source.is_symlink() or not source.is_file():
        raise ValueError("audition source must be a regular non-symbolic image")
    source = source.resolve(strict=True)
    source_metadata = inspect_image(source)
    assert_execution_bit_depth(source_metadata.bit_depth, path=source)
    if source_metadata.sha256 != plan.source_sha256:
        raise ValueError("audition source SHA-256 changed after planning")
    if (source_metadata.display_width, source_metadata.display_height) != (
        plan.source_width,
        plan.source_height,
    ):
        raise ValueError("audition source dimensions changed after planning")

    destination = destination.expanduser()
    if not destination.is_absolute():
        raise ValueError("audition crop destination must be absolute")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.parent.is_symlink() or not destination.parent.is_dir():
        raise ValueError("audition crop directory must be a regular directory")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    source_roi_path = destination.with_name("source-roi.png")
    if source_roi_path.exists() or source_roi_path.is_symlink():
        raise FileExistsError(source_roi_path)
    try:
        with Image.open(source) as raw:
            original_orientation = raw.getexif().get(274, 1)
            image = ImageOps.exif_transpose(raw)
            image.load()
            if image.size != (plan.source_width, plan.source_height):
                raise ValueError("audition orientation normalization changed planned geometry")
            crop = image.crop((plan.crop.x, plan.crop.y, plan.crop.right, plan.crop.bottom))
            if crop.mode not in {"L", "LA", "RGB", "RGBA", "I;16", "I"}:
                crop = crop.convert("RGBA" if "A" in crop.getbands() else "RGB")
            source_roi = image.crop((plan.roi.x, plan.roi.y, plan.roi.right, plan.roi.bottom))
            if source_roi.mode not in {"L", "LA", "RGB", "RGBA", "I;16", "I"}:
                source_roi = source_roi.convert(
                    "RGBA" if "A" in source_roi.getbands() else "RGB"
                )
            icc = raw.info.get("icc_profile")
            _save_private_png(crop, destination, icc=icc)
            _save_private_png(source_roi, source_roi_path, icc=icc)
    except Exception:
        destination.unlink(missing_ok=True)
        source_roi_path.unlink(missing_ok=True)
        raise

    crop_metadata = inspect_image(
        destination, orientation_applied=original_orientation not in (None, 1)
    )
    if (crop_metadata.width, crop_metadata.height) != (plan.crop.width, plan.crop.height):
        destination.unlink(missing_ok=True)
        source_roi_path.unlink(missing_ok=True)
        raise RuntimeError("audition crop dimensions differ from the frozen plan")
    source_roi_metadata = inspect_image(source_roi_path)
    if (source_roi_metadata.width, source_roi_metadata.height) != (
        plan.roi.width,
        plan.roi.height,
    ):
        destination.unlink(missing_ok=True)
        source_roi_path.unlink(missing_ok=True)
        raise RuntimeError("audition source ROI differs from the frozen plan")
    return AuditionCropArtifact(
        path=str(destination.resolve(strict=True)),
        source_roi_path=str(source_roi_path.resolve(strict=True)),
        source_sha256=plan.source_sha256,
        plan_sha256=plan.plan_sha256,
        crop_sha256=sha256_file(destination),
        source_roi_sha256=sha256_file(source_roi_path),
        width=crop_metadata.width,
        height=crop_metadata.height,
        has_alpha=crop_metadata.has_alpha,
        icc_profile_sha256=crop_metadata.icc_profile_sha256,
        orientation_applied=crop_metadata.orientation_applied,
    )


def extract_audition_output(
    source: Path,
    destination: Path,
    plan: AuditionRoiPlan,
) -> tuple[str, int, int]:
    source = source.expanduser()
    if source.is_symlink() or not source.is_file():
        raise ValueError("audition candidate output must be a regular non-symbolic image")
    source = source.resolve(strict=True)
    metadata = inspect_image(source)
    expected_size = (plan.crop.width * plan.scale, plan.crop.height * plan.scale)
    if metadata.exif_orientation not in {None, 1}:
        raise ValueError("audition candidate output must already have normalized orientation")
    if (metadata.width, metadata.height) != expected_size:
        raise ValueError("audition candidate output dimensions contradict the frozen crop")
    destination = destination.expanduser()
    if not destination.is_absolute():
        raise ValueError("audition output destination must be absolute")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.parent.is_symlink() or not destination.parent.is_dir():
        raise ValueError("audition output directory must be a regular directory")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    temporary = destination.with_name(f".{destination.name}.{os.getpid()}-{uuid.uuid4().hex}.tmp")
    try:
        with Image.open(source) as image:
            image.load()
            output = image.crop(
                (
                    plan.output_roi.x,
                    plan.output_roi.y,
                    plan.output_roi.right,
                    plan.output_roi.bottom,
                )
            )
            save_kwargs: dict[str, Any] = {}
            icc = image.info.get("icc_profile")
            if icc:
                save_kwargs["icc_profile"] = icc
            output.save(temporary, format="PNG", **save_kwargs)
        with temporary.open("rb") as stream:
            os.fsync(stream.fileno())
        if os.name != "nt":
            temporary.chmod(0o600)
        os.replace(temporary, destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    output_metadata = inspect_image(destination)
    expected_output = (plan.output_roi.width, plan.output_roi.height)
    if (output_metadata.width, output_metadata.height) != expected_output:
        destination.unlink(missing_ok=True)
        raise RuntimeError("audition output extraction differs from the frozen ROI")
    return output_metadata.sha256, output_metadata.width, output_metadata.height
