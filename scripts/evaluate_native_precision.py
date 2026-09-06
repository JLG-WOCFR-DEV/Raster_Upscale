from __future__ import annotations

import argparse
import hashlib
import json
import platform
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import numpy as np
from PIL import __version__ as pillow_version

from raster_upscale.color.chart import profile_bytes
from raster_upscale.image.io import inspect_image, sha256_file
from raster_upscale.image.png16 import read_png16, write_png16
from raster_upscale.image.precision import resize_native16
from raster_upscale.storage import write_json_atomic


def evaluate_native_precision(
    output_dir: Path,
    *,
    working_space: Literal["profile-encoded", "profile-linear-rgb"] = "profile-encoded",
) -> dict[str, Any]:
    """Synthetic precision/alpha transport evidence, never an AI run or quality rank."""
    if working_space not in {"profile-encoded", "profile-linear-rgb"}:
        raise ValueError("unsupported precision working space")
    output_dir.mkdir(parents=True, exist_ok=False)
    observations: list[dict[str, Any]] = []
    for channels in (3, 4) if working_space == "profile-linear-rgb" else (1, 2, 3, 4):
        profiles = ("srgb", "display-p3", "adobe-rgb") if channels >= 3 else (None,)
        for profile_name in profiles:
            icc = profile_bytes(profile_name) if profile_name else None
            label = f"c{channels}-{profile_name or 'unprofiled-gray'}"
            pixels = np.random.default_rng(19).integers(
                0, 65536, (24, 32, channels), dtype=np.uint16
            )
            if channels in (2, 4):
                pixels[..., -1] = np.linspace(0, 65535, 32).astype(np.uint16)[None, :]
            source_path = output_dir / f"{label}-source.png"
            write_png16(source_path, pixels, icc_profile=icc)
            before = sha256_file(source_path)
            source = read_png16(source_path)
            if not np.array_equal(source.pixels, pixels):
                raise ValueError("source PNG transport changed native samples")
            for width, height in ((32, 24), (64, 48), (16, 12)):
                result = resize_native16(
                    source, width=width, height=height, working_space=working_space
                )
                destination = output_dir / f"{label}-{width}x{height}.png"
                write_png16(destination, result.image.pixels, icc_profile=result.image.icc_profile)
                reopened = read_png16(destination)
                metadata = inspect_image(destination)
                identity = width == 32 and height == 24
                facts = {
                    "native_output_matches_resampler": bool(
                        np.array_equal(reopened.pixels, result.image.pixels)
                    ),
                    "icc_bytes_preserved": reopened.icc_profile == icc,
                    "source_unchanged": sha256_file(source_path) == before,
                    "declared_depth_is_16": metadata.bit_depth == 16,
                    "geometry_matches": reopened.pixels.shape == (height, width, channels),
                }
                if not all(facts.values()):
                    raise ValueError(f"native precision transport failed: {label}: {facts}")
                identity_equal = bool(np.array_equal(reopened.pixels, pixels)) if identity else None
                if identity and not identity_equal:
                    raise ValueError("identity operation changed native samples")
                observations.append(
                    {
                        "case": label,
                        "source": source_path.name,
                        "output": destination.name,
                        "source_sha256": before,
                        "output_sha256": sha256_file(destination),
                        "icc_sha256": hashlib.sha256(icc).hexdigest() if icc else None,
                        "width": width,
                        "height": height,
                        "channels": channels,
                        "working_precision": result.working_precision,
                        "working_space": result.working_space,
                        "curve_roundtrip_max_codes": result.curve_roundtrip_max_codes,
                        "alpha_policy": result.alpha_policy,
                        "identity_samples_equal": identity_equal,
                        "color_samples_outside_8bit_expansion_grid": int(
                            np.count_nonzero(
                                reopened.pixels[..., : channels - int(source.has_alpha)] % 257
                            )
                        ),
                        "clipped_color_samples": result.clipped_color_samples,
                        "clipped_alpha_samples": result.clipped_alpha_samples,
                        "checks": facts,
                    }
                )
    report = {
        "schema_version": 1,
        "protocol": "native16-linear-icc-resample-v1"
        if working_space == "profile-linear-rgb"
        else "native16-transport-resample-v1",
        "working_space": working_space,
        "qualification_status": "experimental-core-only",
        "created_at": datetime.now(UTC).isoformat(),
        "host": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "pillow": pillow_version,
            "numpy": np.__version__,
        },
        "observations": observations,
        "limitations": [
            "Synthetic PNG precision/alpha transport only; not a perceptual or AI quality benchmark.",
            (
                "Resampling operates in the same profile's linear RGB primaries after TRC decoding; no profile conversion, scene-radiance recovery or black-point compensation. Alpha is never gamma decoded."
                if working_space == "profile-linear-rgb"
                else "Resampling operates on profile-encoded samples, not linear light. ICC bytes are copied, not converted."
            ),
            "Float32 Lanczos may ring; clipped samples are counted. Transparent output colour is zero after resize, but identity preserves hidden samples.",
            "Low-bit occupancy is descriptive and cannot alone prove computational precision.",
            "Production runs, delivery exports and AI engines still refuse 16-bit input. This protocol is not an engine run.",
            "TIFF, interlace, animation, EXIF orientation, HDR semantics and profile-free gamma/chromaticity metadata remain unsupported here.",
            "PNG source/target limit: 16,777,216 pixels; no large-image, packaged-app or cross-platform qualification.",
        ],
    }
    write_json_atomic(output_dir / "native-precision.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Exercise experimental native 16-bit PNG transport and float32 resampling locally."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="New directory; existing destinations are never overwritten.",
    )
    parser.add_argument(
        "--working-space",
        choices=("profile-encoded", "profile-linear-rgb"),
        default="profile-encoded",
    )
    args = parser.parse_args()
    report = evaluate_native_precision(args.output_dir, working_space=args.working_space)
    print(
        json.dumps(
            {
                "report": str(args.output_dir / "native-precision.json"),
                "cases": len(report["observations"]),
                "qualification_status": report["qualification_status"],
            }
        )
    )


if __name__ == "__main__":
    main()
