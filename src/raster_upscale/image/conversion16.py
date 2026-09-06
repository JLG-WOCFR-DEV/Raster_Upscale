from __future__ import annotations

import hashlib
import os
import tempfile
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import numpy as np
import tifffile
from PIL import __version__ as pillow_version

from raster_upscale.image.io import sha256_file
from raster_upscale.image.native import Native16Image
from raster_upscale.image.png16 import read_png16, write_png16
from raster_upscale.image.precision import resize_native16
from raster_upscale.image.tiff16 import read_tiff16, write_tiff16
from raster_upscale.storage import write_json_atomic


def convert_native16(
    source: Path,
    output_dir: Path,
    *,
    width: int,
    height: int,
    working_space: Literal["profile-encoded", "profile-linear-rgb"] = "profile-encoded",
) -> dict[str, Any]:
    """Explicit experimental conversion, separate from AI runs and delivery journals."""
    source = source.expanduser().resolve(strict=True)
    output_dir = output_dir.expanduser().absolute()
    if output_dir.exists() or output_dir.is_symlink():
        raise FileExistsError(f"native16 output directory already exists: {output_dir}")
    before = sha256_file(source)
    with source.open("rb") as stream:
        signature = stream.read(8)
    loaded = read_png16(source) if signature == b"\x89PNG\r\n\x1a\n" else read_tiff16(source)
    resized = resize_native16(loaded, width=width, height=height, working_space=working_space)
    if sha256_file(source) != before:
        raise ValueError("native16 source changed while decoding or resizing")
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix=".raster-native16-", dir=output_dir.parent
    ) as temporary:
        staging = Path(temporary)
        png, tiff = staging / "output.png", staging / "output.tif"
        write_png16(png, resized.image.pixels, icc_profile=resized.image.icc_profile)
        write_tiff16(tiff, resized.image)
        files = []
        for path, decoded in ((png, read_png16(png)), (tiff, read_tiff16(tiff))):
            if (
                not np.array_equal(decoded.pixels, resized.image.pixels)
                or decoded.icc_profile != loaded.icc_profile
            ):
                raise ValueError(
                    f"native16 output failed native sample/ICC verification: {path.name}"
                )
            files.append(
                {
                    "name": path.name,
                    "sha256": sha256_file(path),
                    "bytes": path.stat().st_size,
                    "native_samples_verified": True,
                    "icc_verified": True,
                }
            )
        if sha256_file(source) != before:
            raise ValueError("native16 source changed before publication")
        report = {
            "schema_version": 1,
            "document_type": "native16-conversion",
            "status": "succeeded",
            "qualification_status": "experimental-core-only",
            "created_at": datetime.now(UTC).isoformat(),
            "source": {
                "path": str(source),
                "sha256": before,
                "normalized_width": loaded.pixels.shape[1],
                "normalized_height": loaded.pixels.shape[0],
                "normalizations": list(loaded.normalizations),
            },
            "output": {
                "width": width,
                "height": height,
                "channels": resized.image.pixels.shape[2],
                "bit_depth": 16,
                "sample_sha256_le": _pixel_hash(resized.image),
                "icc_sha256": hashlib.sha256(loaded.icc_profile).hexdigest()
                if loaded.icc_profile
                else None,
            },
            "working_space": resized.working_space,
            "working_precision": resized.working_precision,
            "alpha_policy": resized.alpha_policy,
            "curve_roundtrip_max_codes": resized.curve_roundtrip_max_codes,
            "clipped_color_samples": resized.clipped_color_samples,
            "clipped_alpha_samples": resized.clipped_alpha_samples,
            "versions": {
                "tifffile": tifffile.__version__,
                "pillow": pillow_version,
                "numpy": np.__version__,
            },
            "files": files,
            "limitations": [
                "Deterministic experimental conversion, not an AI run or a run-derived delivery set; not indexed by Library.",
                "ICC bytes are preserved, not converted to a destination profile. Encoded mode does not linearize colour; linear mode requires an admitted RGB ICC profile.",
                "Associated TIFF alpha is unassociated with uint16 rounding and cannot recover precision absent from the stored premultiplied samples.",
                "Only ordinary single-page uint16 TIFF/BigTIFF and supported non-interlaced PNG; unsupported colour/metadata semantics fail explicitly.",
                "EXIF/GPS/XMP/text/resolution metadata are not copied. Source orientation is normalized when declared by TIFF.",
                "No crash recovery or queue integration. Outputs are verified before exclusive publication; source hashes describe the checked input, not future file mutations.",
            ],
        }
        write_json_atomic(staging / "native16-conversion.json", report)
        _publish(staging, output_dir)
    return report


def _pixel_hash(image: Native16Image) -> str:
    return hashlib.sha256(image.pixels.astype("<u2").tobytes(order="C")).hexdigest()


def _publish(staging: Path, destination: Path) -> None:
    destination.mkdir()  # Exclusive reservation; never follow an existing directory/symlink.
    published: list[tuple[Path, Path, str]] = []
    try:
        for name in ("output.png", "output.tif", "native16-conversion.json"):
            source, target = staging / name, destination / name
            expected_hash = sha256_file(source)
            os.link(source, target)  # Same parent filesystem; a late rival is never overwritten.
            published.append((source, target, expected_hash))
    except BaseException:
        for source, target, expected_hash in reversed(published):
            try:
                if (
                    not target.is_symlink()
                    and os.path.samestat(source.stat(), target.stat())
                    and sha256_file(target) == expected_hash
                ):
                    target.unlink()
            except OSError:
                pass
        with suppress(OSError):
            destination.rmdir()
            # A nonempty directory containing another process's file is preserved.
        raise
