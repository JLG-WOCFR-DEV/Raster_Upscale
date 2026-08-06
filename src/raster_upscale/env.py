"""Environment helpers with temporary legacy UPSCALE_LAB_* fallbacks."""

from __future__ import annotations

import os


def getenv(name: str, default: str | None = None) -> str | None:
    """Read RASTER_UPSCALE_* first, then legacy UPSCALE_LAB_* if present."""
    value = os.environ.get(name)
    if value is not None and value != "":
        return value
    if name.startswith("RASTER_UPSCALE_"):
        legacy = "UPSCALE_LAB_" + name[len("RASTER_UPSCALE_") :]
        legacy_val = os.environ.get(legacy)
        if legacy_val is not None and legacy_val != "":
            return legacy_val
    return default
