from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TileRegion:
    """One non-overlapping core region plus surrounding read-only context."""

    core_left: int
    core_top: int
    core_right: int
    core_bottom: int
    read_left: int
    read_top: int
    read_right: int
    read_bottom: int

    @property
    def core_width(self) -> int:
        return self.core_right - self.core_left

    @property
    def core_height(self) -> int:
        return self.core_bottom - self.core_top

    @property
    def read_width(self) -> int:
        return self.read_right - self.read_left

    @property
    def read_height(self) -> int:
        return self.read_bottom - self.read_top

    def source_read_box(self) -> tuple[int, int, int, int]:
        return self.read_left, self.read_top, self.read_right, self.read_bottom

    def output_crop_box(self, scale: int) -> tuple[int, int, int, int]:
        _validate_scale(scale)
        left = (self.core_left - self.read_left) * scale
        top = (self.core_top - self.read_top) * scale
        return (
            left,
            top,
            left + self.core_width * scale,
            top + self.core_height * scale,
        )

    def output_destination_box(self, scale: int) -> tuple[int, int, int, int]:
        _validate_scale(scale)
        return (
            self.core_left * scale,
            self.core_top * scale,
            self.core_right * scale,
            self.core_bottom * scale,
        )


def plan_context_tiles(
    width: int,
    height: int,
    *,
    tile_size: int,
    overlap: int,
) -> tuple[TileRegion, ...]:
    """Partition an image into exact cores with clipped context around each core.

    Core regions never overlap and cover the source exactly once. Context regions may
    overlap. After model inference, only the core-aligned output crop is copied into the
    destination. This avoids feathering two separately generated predictions together.
    """

    if width <= 0 or height <= 0:
        raise ValueError("image dimensions must be positive")
    if tile_size < 0:
        raise ValueError("tile_size must be >= 0")
    if overlap < 0:
        raise ValueError("overlap must be >= 0")
    if tile_size == 0:
        return (
            TileRegion(
                core_left=0,
                core_top=0,
                core_right=width,
                core_bottom=height,
                read_left=0,
                read_top=0,
                read_right=width,
                read_bottom=height,
            ),
        )

    regions: list[TileRegion] = []
    for top in range(0, height, tile_size):
        bottom = min(top + tile_size, height)
        for left in range(0, width, tile_size):
            right = min(left + tile_size, width)
            regions.append(
                TileRegion(
                    core_left=left,
                    core_top=top,
                    core_right=right,
                    core_bottom=bottom,
                    read_left=max(0, left - overlap),
                    read_top=max(0, top - overlap),
                    read_right=min(width, right + overlap),
                    read_bottom=min(height, bottom + overlap),
                )
            )
    return tuple(regions)


def _validate_scale(scale: int) -> None:
    if scale <= 0:
        raise ValueError("scale must be a positive integer")
