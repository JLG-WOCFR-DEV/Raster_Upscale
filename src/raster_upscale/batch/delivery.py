from __future__ import annotations

import math
import os
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from raster_upscale.batch.schema import (
    DeliveryArtifact,
    DeliveryFormat,
    DeliverySpec,
)
from raster_upscale.image.gainmap import GainMapObservation, observe_jpeg_gain_map
from raster_upscale.image.io import ImageMetadata, inspect_image, sha256_file
from raster_upscale.image.png16 import read_png16, write_png16
from raster_upscale.image.tiff16 import read_tiff16, write_tiff16
from raster_upscale.storage import publish_file_atomic

_FORMAT_PROPERTIES = {
    DeliveryFormat.PNG: (".png", "image/png", "PNG"),
    DeliveryFormat.JPEG: (".jpg", "image/jpeg", "JPEG"),
    DeliveryFormat.WEBP: (".webp", "image/webp", "WEBP"),
    DeliveryFormat.TIFF: (".tif", "image/tiff", "TIFF"),
}
_TIFF_STRUCTURAL_TAGS = frozenset(
    {
        256,
        257,
        258,
        259,
        262,
        273,
        277,
        278,
        279,
        282,
        283,
        284,
        296,
        317,
        338,
        339,
        34675,
    }
)


def resolve_delivery_spec(
    *,
    output_format: DeliveryFormat,
    quality: int | None,
    bit_depth: int,
) -> DeliverySpec:
    if bit_depth == 16:
        if output_format not in {DeliveryFormat.PNG, DeliveryFormat.TIFF}:
            raise ValueError("native16 delivery refuses JPEG/WebP")
        if quality is not None:
            raise ValueError(f"--quality is not applicable to {output_format.value} delivery")
        extension, media_type, _ = _FORMAT_PROPERTIES[output_format]
        return DeliverySpec(
            format=output_format,
            extension=extension,
            media_type=media_type,
            bit_depth=16,
            quality=None,
            color_transform="none",
            icc_profile_policy="preserve",
            metadata_policy="safe",
            orientation_policy="require-normalized-strip-tag",
            exif_policy="strip",
            gps_policy="strip",
            thumbnail_policy="strip",
            resolution_policy="set-requested-only",
            gain_map_policy="strip",
            alpha_policy="preserve",
            encoding_parameters=_encoding_parameters(output_format, None),
        )
    if bit_depth != 8:
        raise ValueError(
            "Only verified 8-bit or native16 lossless delivery is available"
        )
    if quality is not None and not 1 <= quality <= 100:
        raise ValueError("delivery quality must be between 1 and 100")
    if output_format in {DeliveryFormat.PNG, DeliveryFormat.TIFF}:
        if quality is not None:
            raise ValueError(f"--quality is not applicable to {output_format.value} delivery")
        resolved_quality = None
    else:
        resolved_quality = quality if quality is not None else 95
    extension, media_type, _ = _FORMAT_PROPERTIES[output_format]
    alpha_policy = "reject" if output_format is DeliveryFormat.JPEG else "preserve"
    return DeliverySpec(
        format=output_format,
        extension=extension,
        media_type=media_type,
        bit_depth=8,
        quality=resolved_quality,
        color_transform="none",
        icc_profile_policy="preserve",
        metadata_policy="safe",
        orientation_policy="require-normalized-strip-tag",
        exif_policy="strip",
        gps_policy="strip",
        thumbnail_policy="strip",
        resolution_policy="set-requested-only",
        gain_map_policy="strip",
        alpha_policy=alpha_policy,
        encoding_parameters=_encoding_parameters(output_format, resolved_quality),
    )


def encode_delivery_atomic(
    canonical: Path,
    destination: Path,
    spec: DeliverySpec,
    *,
    resolution_ppi: float | None = None,
    source_gain_map: GainMapObservation | None = None,
    overwrite: bool = True,
) -> DeliveryArtifact:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = _temporary_path(destination)
    try:
        artifact = _encode_delivery(
            canonical,
            temporary,
            spec,
            recorded_path=destination,
            resolution_ppi=resolution_ppi,
            source_gain_map=(
                source_gain_map
                if source_gain_map is not None
                else observe_jpeg_gain_map(canonical)
            ),
        )
        publish_file_atomic(temporary, destination, overwrite=overwrite)
        if sha256_file(destination) != artifact.sha256:
            raise RuntimeError("published delivery differs from its encoded temporary file")
        return artifact
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def recover_matching_delivery(
    canonical: Path,
    destination: Path,
    spec: DeliverySpec,
    *,
    resolution_ppi: float | None = None,
    source_gain_map: GainMapObservation | None = None,
) -> DeliveryArtifact | None:
    """Verify a crash-window output against a fresh deterministic encoding."""
    if destination.is_symlink() or not destination.is_file():
        return None
    temporary = _temporary_path(destination)
    try:
        expected = _encode_delivery(
            canonical,
            temporary,
            spec,
            recorded_path=destination,
            resolution_ppi=resolution_ppi,
            source_gain_map=(
                source_gain_map
                if source_gain_map is not None
                else observe_jpeg_gain_map(canonical)
            ),
        )
        if sha256_file(destination) != expected.sha256:
            return None
        actual = inspect_image(destination)
        if (
            actual.format != _FORMAT_PROPERTIES[spec.format][2]
            or actual.width != expected.width
            or actual.height != expected.height
        ):
            return None
        return expected
    finally:
        temporary.unlink(missing_ok=True)


def verify_delivery_artifact(artifact: DeliveryArtifact) -> None:
    """Read-only verification of published bytes and metadata, without re-encoding."""
    artifact = DeliveryArtifact.model_validate(artifact.model_dump(mode="json"))
    if artifact.verification_status != "verified":
        raise ValueError("legacy delivery artifacts require their original verification protocol")
    path = Path(artifact.path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("delivery output must be a regular file, not a symbolic link")
    if sha256_file(path) != artifact.sha256:
        raise ValueError("delivery output SHA-256 differs from its evidence")
    output = inspect_image(path)
    if (
        output.format != _FORMAT_PROPERTIES[artifact.format][2]
        or output.width != artifact.width or output.height != artifact.height
        or output.mode != artifact.mode or output.has_alpha != artifact.has_alpha
        or output.bit_depth != artifact.bit_depth
        or output.icc_profile_sha256 != artifact.output_icc_profile_sha256
        or output.icc_profile_bytes != artifact.output_icc_profile_bytes
        or output.exif_orientation != artifact.output_orientation
        or output.gps_present != artifact.output_gps_present
        or output.thumbnail_present != artifact.output_thumbnail_present
        or _application_exif_present(path, artifact.format) != artifact.exif_present
        or observe_jpeg_gain_map(path) != artifact.output_gain_map
    ):
        raise ValueError("delivery output metadata differs from its evidence")
    if artifact.requested_resolution_ppi is not None:
        actual_ppi = _output_resolution_ppi(path)
        if actual_ppi is None or artifact.output_resolution_ppi is None or any(
            not math.isclose(actual_ppi, expected, rel_tol=0, abs_tol=0.02)
            for expected in (artifact.requested_resolution_ppi, artifact.output_resolution_ppi)
        ):
            raise ValueError("delivery output PPI differs from its evidence")


def _encode_delivery(
    canonical: Path,
    destination: Path,
    spec: DeliverySpec,
    *,
    recorded_path: Path,
    resolution_ppi: float | None,
    source_gain_map: GainMapObservation | None,
) -> DeliveryArtifact:
    transformations: list[dict[str, Any]] = []
    canonical_metadata = inspect_image(canonical)
    if canonical_metadata.exif_orientation not in {None, 1}:
        raise ValueError(
            "delivery requires pixels normalized upstream and refuses a non-neutral EXIF orientation"
        )
    if spec.bit_depth == 16:
        return _encode_native16_delivery(
            canonical,
            destination,
            spec,
            recorded_path=recorded_path,
            resolution_ppi=resolution_ppi,
            source_gain_map=source_gain_map,
            canonical_metadata=canonical_metadata,
        )
    if canonical_metadata.bit_depth not in {None, 8}:
        raise ValueError("8-bit delivery refuses a 16-bit master; silent 16-to-8 is not admitted")
    with Image.open(canonical) as source:
        source.load()
        source_icc = source.info.get("icc_profile") or b""
        source_mode = source.mode
        if spec.format is DeliveryFormat.JPEG:
            if "A" in source.getbands():
                raise ValueError("JPEG delivery rejects alpha; choose PNG, WebP, or TIFF")
            image = source if source.mode in {"L", "RGB"} else source.convert("RGB")
        elif source.mode in {"L", "LA", "RGB", "RGBA"}:
            image = source
        else:
            image = source.convert("RGB")
        if image.mode != source_mode:
            transformations.append(
                {
                    "operation": "mode-conversion",
                    "parameters": {"from": source_mode, "to": image.mode},
                }
            )
        image = image.copy()
        image.info.clear()
        save_kwargs = dict(spec.encoding_parameters)
        if source_icc:
            save_kwargs["icc_profile"] = source_icc
        if resolution_ppi is not None:
            if spec.format is DeliveryFormat.WEBP:
                raise ValueError("WebP delivery cannot carry verified PPI metadata")
            save_kwargs["dpi"] = (resolution_ppi, resolution_ppi)
        _, _, pillow_format = _FORMAT_PROPERTIES[spec.format]
        image.save(destination, format=pillow_format, **save_kwargs)

    output = inspect_image(destination)
    output_gain_map = observe_jpeg_gain_map(destination)
    if spec.gain_map_policy == "strip" and output_gain_map.present:
        raise RuntimeError("safe delivery unexpectedly retained a gain map")
    application_exif_present = _application_exif_present(destination, spec.format)
    output_resolution_ppi = (
        _output_resolution_ppi(destination) if resolution_ppi is not None else None
    )
    if (
        output.width != canonical_metadata.width
        or output.height != canonical_metadata.height
    ):
        raise RuntimeError("delivery encoder changed canonical geometry")
    if source_icc and output.icc_profile_sha256 != canonical_metadata.icc_profile_sha256:
        raise RuntimeError("delivery encoder did not preserve the canonical ICC profile")
    if spec.alpha_policy == "preserve" and output.has_alpha != canonical_metadata.has_alpha:
        raise RuntimeError("delivery encoder did not preserve the canonical alpha channel")
    if spec.metadata_policy == "safe" and application_exif_present:
        raise RuntimeError("safe delivery unexpectedly retained EXIF metadata")
    if output.exif_orientation is not None:
        raise RuntimeError("safe delivery unexpectedly retained an EXIF orientation tag")
    if output.gps_present:
        raise RuntimeError("safe delivery unexpectedly retained GPS metadata")
    if output.thumbnail_present:
        raise RuntimeError("safe delivery unexpectedly retained an embedded thumbnail")
    if resolution_ppi is not None and (
        output_resolution_ppi is None
        or not math.isclose(
            output_resolution_ppi,
            resolution_ppi,
            rel_tol=0,
            abs_tol=0.02,
        )
    ):
        raise RuntimeError("delivery encoder did not preserve requested PPI metadata")
    transformations.extend(
        [
            {
                "operation": "encode",
                "parameters": {
                    "format": spec.format.value,
                    "bit_depth": spec.bit_depth,
                    "quality": spec.quality,
                    **spec.encoding_parameters,
                },
            },
            {
                "operation": "metadata",
                "parameters": {
                    "policy": spec.metadata_policy,
                    "orientation": spec.orientation_policy,
                    "exif": spec.exif_policy,
                    "gps": spec.gps_policy,
                    "thumbnail": spec.thumbnail_policy,
                    "icc_profile": spec.icc_profile_policy,
                    "resolution": spec.resolution_policy,
                    "gain_map": spec.gain_map_policy,
                    "resolution_ppi": resolution_ppi,
                },
            },
        ]
    )
    return DeliveryArtifact(
        path=str(recorded_path),
        sha256=sha256_file(destination),
        format=spec.format,
        media_type=spec.media_type,
        width=output.width,
        height=output.height,
        mode=output.mode,
        has_alpha=output.has_alpha,
        bit_depth=spec.bit_depth,
        quality=spec.quality,
        color_transform=spec.color_transform,
        icc_profile_policy=spec.icc_profile_policy,
        source_icc_profile_sha256=canonical_metadata.icc_profile_sha256,
        output_icc_profile_sha256=output.icc_profile_sha256,
        output_icc_profile_bytes=output.icc_profile_bytes,
        requested_resolution_ppi=resolution_ppi,
        output_resolution_ppi=output_resolution_ppi,
        metadata_policy=spec.metadata_policy,
        exif_present=application_exif_present,
        orientation_policy=spec.orientation_policy,
        exif_policy=spec.exif_policy,
        gps_policy=spec.gps_policy,
        thumbnail_policy=spec.thumbnail_policy,
        resolution_policy=spec.resolution_policy,
        source_bit_depth=canonical_metadata.bit_depth,
        source_exif_present=canonical_metadata.exif_present,
        source_orientation=canonical_metadata.exif_orientation,
        source_gps_present=canonical_metadata.gps_present,
        source_thumbnail_present=canonical_metadata.thumbnail_present,
        output_orientation=output.exif_orientation,
        output_gps_present=output.gps_present,
        output_thumbnail_present=output.thumbnail_present,
        source_gain_map=source_gain_map,
        output_gain_map=output_gain_map,
        metadata_detail_status="complete",
        alpha_policy=spec.alpha_policy,
        transformations=transformations,
        encoding_parameters=spec.encoding_parameters,
        verification_status="verified",
    )


def _encode_native16_delivery(
    canonical: Path,
    destination: Path,
    spec: DeliverySpec,
    *,
    recorded_path: Path,
    resolution_ppi: float | None,
    source_gain_map: GainMapObservation | None,
    canonical_metadata: ImageMetadata,
) -> DeliveryArtifact:
    if resolution_ppi is not None:
        raise ValueError("native16 delivery does not yet carry verified PPI metadata")
    if canonical_metadata.bit_depth != 16:
        raise ValueError("native16 delivery requires a verified 16-bit master")
    source = read_png16(canonical)
    if spec.format is DeliveryFormat.PNG:
        write_png16(destination, source.pixels, icc_profile=source.icc_profile)
        decoded = read_png16(destination)
    else:
        destination.unlink(missing_ok=True)
        write_tiff16(destination, source)
        decoded = read_tiff16(destination)
    if (
        not np.array_equal(decoded.pixels, source.pixels)
        or decoded.icc_profile != source.icc_profile
    ):
        raise RuntimeError("native16 delivery failed native sample/ICC verification")
    output = inspect_image(destination)
    if output.bit_depth != 16:
        raise RuntimeError("native16 delivery encoder did not preserve 16-bit samples")
    output_gain_map = observe_jpeg_gain_map(destination)
    application_exif_present = _application_exif_present(destination, spec.format)
    if (
        output.width != canonical_metadata.width
        or output.height != canonical_metadata.height
    ):
        raise RuntimeError("delivery encoder changed canonical geometry")
    if source.icc_profile and output.icc_profile_sha256 != canonical_metadata.icc_profile_sha256:
        raise RuntimeError("delivery encoder did not preserve the canonical ICC profile")
    if spec.alpha_policy == "preserve" and output.has_alpha != canonical_metadata.has_alpha:
        raise RuntimeError("delivery encoder did not preserve the canonical alpha channel")
    if spec.metadata_policy == "safe" and application_exif_present:
        raise RuntimeError("safe delivery unexpectedly retained EXIF metadata")
    if output.exif_orientation is not None:
        raise RuntimeError("safe delivery unexpectedly retained an EXIF orientation tag")
    if output.gps_present:
        raise RuntimeError("safe delivery unexpectedly retained GPS metadata")
    if output.thumbnail_present:
        raise RuntimeError("safe delivery unexpectedly retained an embedded thumbnail")
    transformations = [
        {
            "operation": "encode",
            "parameters": {
                "format": spec.format.value,
                "bit_depth": spec.bit_depth,
                "quality": spec.quality,
                **spec.encoding_parameters,
            },
        },
        {
            "operation": "metadata",
            "parameters": {
                "policy": spec.metadata_policy,
                "orientation": spec.orientation_policy,
                "exif": spec.exif_policy,
                "gps": spec.gps_policy,
                "thumbnail": spec.thumbnail_policy,
                "icc_profile": spec.icc_profile_policy,
                "resolution": spec.resolution_policy,
                "gain_map": spec.gain_map_policy,
                "resolution_ppi": resolution_ppi,
            },
        },
    ]
    return DeliveryArtifact(
        path=str(recorded_path),
        sha256=sha256_file(destination),
        format=spec.format,
        media_type=spec.media_type,
        width=output.width,
        height=output.height,
        mode=output.mode,
        has_alpha=output.has_alpha,
        bit_depth=spec.bit_depth,
        quality=spec.quality,
        color_transform=spec.color_transform,
        icc_profile_policy=spec.icc_profile_policy,
        source_icc_profile_sha256=canonical_metadata.icc_profile_sha256,
        output_icc_profile_sha256=output.icc_profile_sha256,
        output_icc_profile_bytes=output.icc_profile_bytes,
        requested_resolution_ppi=resolution_ppi,
        output_resolution_ppi=None,
        metadata_policy=spec.metadata_policy,
        exif_present=application_exif_present,
        orientation_policy=spec.orientation_policy,
        exif_policy=spec.exif_policy,
        gps_policy=spec.gps_policy,
        thumbnail_policy=spec.thumbnail_policy,
        resolution_policy=spec.resolution_policy,
        source_bit_depth=canonical_metadata.bit_depth,
        source_exif_present=canonical_metadata.exif_present,
        source_orientation=canonical_metadata.exif_orientation,
        source_gps_present=canonical_metadata.gps_present,
        source_thumbnail_present=canonical_metadata.thumbnail_present,
        output_orientation=output.exif_orientation,
        output_gps_present=output.gps_present,
        output_thumbnail_present=output.thumbnail_present,
        source_gain_map=source_gain_map,
        output_gain_map=output_gain_map,
        metadata_detail_status="complete",
        alpha_policy=spec.alpha_policy,
        transformations=transformations,
        encoding_parameters=spec.encoding_parameters,
        verification_status="verified",
    )


def _encoding_parameters(
    output_format: DeliveryFormat,
    quality: int | None,
) -> dict[str, Any]:
    if output_format is DeliveryFormat.PNG:
        return {"compress_level": 9, "optimize": False}
    if output_format is DeliveryFormat.JPEG:
        return {
            "quality": quality,
            "subsampling": 0,
            "optimize": False,
            "progressive": False,
        }
    if output_format is DeliveryFormat.WEBP:
        return {"quality": quality, "lossless": False, "method": 6, "exact": True}
    return {"compression": "tiff_deflate"}


def _temporary_path(destination: Path) -> Path:
    descriptor, temporary_name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=destination.suffix,
    )
    os.close(descriptor)
    return Path(temporary_name)


def _application_exif_present(path: Path, output_format: DeliveryFormat) -> bool:
    with Image.open(path) as image:
        tags = set(image.getexif())
    if output_format is DeliveryFormat.TIFF:
        tags -= _TIFF_STRUCTURAL_TAGS
    return bool(tags)


def _output_resolution_ppi(path: Path) -> float | None:
    with Image.open(path) as image:
        dpi = image.info.get("dpi")
    if not isinstance(dpi, tuple) or len(dpi) < 2:
        return None
    horizontal, vertical = float(dpi[0]), float(dpi[1])
    if not math.isclose(horizontal, vertical, rel_tol=0, abs_tol=0.02):
        raise RuntimeError("delivery encoder produced asymmetric resolution metadata")
    return (horizontal + vertical) / 2
