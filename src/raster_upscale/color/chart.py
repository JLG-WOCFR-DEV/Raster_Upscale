from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageCms

from raster_upscale.color.icc import (
    adobe_rgb_profile,
    display_p3_profile,
    freeze_icc_creation_datetime,
)
from raster_upscale.image.io import inspect_image
from raster_upscale.image.png16 import read_rgb16_png, write_rgb16_png
from raster_upscale.storage import write_json_atomic

ColorProfileName = Literal["srgb", "display-p3", "adobe-rgb"]

PATCH_EDGE = 48
PATCH_MARGIN = 8
CHART_COLUMNS = 4
ENCODED_PATCHES: tuple[tuple[str, tuple[int, int, int]], ...] = (
    ("black", (0, 0, 0)),
    ("white", (255, 255, 255)),
    ("red", (220, 16, 24)),
    ("green", (16, 180, 64)),
    ("blue", (32, 64, 220)),
    ("gray", (128, 128, 128)),
    ("yellow", (220, 200, 32)),
    ("cyan", (16, 180, 200)),
)


@dataclass(frozen=True)
class ColorPatch:
    patch_id: str
    encoded_rgb: tuple[int, int, int]
    x: int
    y: int
    width: int
    height: int

    def interior(self, margin: int = PATCH_MARGIN) -> ColorPatch:
        if self.width <= margin * 2 or self.height <= margin * 2:
            raise ValueError(f"patch {self.patch_id} is too small for a {margin}px interior")
        return ColorPatch(
            patch_id=self.patch_id,
            encoded_rgb=self.encoded_rgb,
            x=self.x + margin,
            y=self.y + margin,
            width=self.width - margin * 2,
            height=self.height - margin * 2,
        )

    def scaled(self, scale: int) -> ColorPatch:
        if scale < 1:
            raise ValueError("patch scale must be a positive integer")
        return ColorPatch(
            patch_id=self.patch_id,
            encoded_rgb=self.encoded_rgb,
            x=self.x * scale,
            y=self.y * scale,
            width=self.width * scale,
            height=self.height * scale,
        )


@dataclass(frozen=True)
class ColorChart:
    profile_name: ColorProfileName
    bit_depth: Literal[8, 16]
    width: int
    height: int
    patches: tuple[ColorPatch, ...]
    icc_profile: bytes
    path: Path


def profile_bytes(name: ColorProfileName) -> bytes:
    if name == "srgb":
        return freeze_icc_creation_datetime(
            ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        )
    if name == "display-p3":
        return display_p3_profile()
    if name == "adobe-rgb":
        return adobe_rgb_profile()
    raise ValueError(f"unsupported color chart profile {name!r}")


def write_color_chart(
    path: Path,
    *,
    profile_name: ColorProfileName,
    bit_depth: Literal[8, 16] = 8,
    patch_edge: int = PATCH_EDGE,
) -> ColorChart:
    if patch_edge <= PATCH_MARGIN * 2:
        raise ValueError("patch edge must leave a uniform interior")
    rows = (len(ENCODED_PATCHES) + CHART_COLUMNS - 1) // CHART_COLUMNS
    width = CHART_COLUMNS * patch_edge
    height = rows * patch_edge
    pixels_8 = np.zeros((height, width, 3), dtype=np.uint8)
    patches: list[ColorPatch] = []
    for index, (patch_id, color) in enumerate(ENCODED_PATCHES):
        row, column = divmod(index, CHART_COLUMNS)
        x = column * patch_edge
        y = row * patch_edge
        pixels_8[y : y + patch_edge, x : x + patch_edge] = color
        patches.append(
            ColorPatch(
                patch_id=patch_id,
                encoded_rgb=color,
                x=x,
                y=y,
                width=patch_edge,
                height=patch_edge,
            )
        )
    icc = profile_bytes(profile_name)
    if bit_depth == 8:
        Image.fromarray(pixels_8, mode="RGB").save(path, icc_profile=icc)
    else:
        write_rgb16_png(path, _uint8_to_uint16(pixels_8), icc_profile=icc)
    chart = ColorChart(
        profile_name=profile_name,
        bit_depth=bit_depth,
        width=width,
        height=height,
        patches=tuple(patches),
        icc_profile=icc,
        path=path,
    )
    write_chart_sidecar(chart)
    return chart


def chart_sidecar_path(image_path: Path) -> Path:
    return image_path.with_name(f"{image_path.stem}.chart.json")


def write_chart_sidecar(chart: ColorChart) -> Path:
    destination = chart_sidecar_path(chart.path)
    write_json_atomic(
        destination,
        {
            "schema_version": 1,
            "document_type": "color-chart",
            "profile_name": chart.profile_name,
            "bit_depth": chart.bit_depth,
            "width": chart.width,
            "height": chart.height,
            "patches": [
                {
                    "patch_id": patch.patch_id,
                    "encoded_rgb": list(patch.encoded_rgb),
                    "x": patch.x,
                    "y": patch.y,
                    "width": patch.width,
                    "height": patch.height,
                }
                for patch in chart.patches
            ],
        },
    )
    return destination


def load_color_chart(path: Path) -> ColorChart:
    sidecar = chart_sidecar_path(path)
    if not sidecar.is_file():
        raise ValueError(f"color chart sidecar is missing: {sidecar}")
    payload = json.loads(sidecar.read_text(encoding="utf-8"))
    if payload.get("document_type") != "color-chart":
        raise ValueError(f"not a color chart sidecar: {sidecar}")
    if payload.get("schema_version") != 1:
        raise ValueError(f"unsupported color chart schema: {sidecar}")
    profile_name = payload["profile_name"]
    if profile_name not in {"srgb", "display-p3", "adobe-rgb"}:
        raise ValueError(f"unsupported color chart profile {profile_name!r}")
    bit_depth = payload["bit_depth"]
    if bit_depth not in {8, 16}:
        raise ValueError(f"unsupported color chart bit depth {bit_depth!r}")
    patches = tuple(
        ColorPatch(
            patch_id=str(item["patch_id"]),
            encoded_rgb=(
                int(item["encoded_rgb"][0]),
                int(item["encoded_rgb"][1]),
                int(item["encoded_rgb"][2]),
            ),
            x=int(item["x"]),
            y=int(item["y"]),
            width=int(item["width"]),
            height=int(item["height"]),
        )
        for item in payload["patches"]
    )
    return ColorChart(
        profile_name=cast(ColorProfileName, profile_name),
        bit_depth=cast(Literal[8, 16], bit_depth),
        width=int(payload["width"]),
        height=int(payload["height"]),
        patches=patches,
        icc_profile=_embedded_icc(path),
        path=path,
    )


def _embedded_icc(path: Path) -> bytes:
    metadata = inspect_image(path)
    if metadata.bit_depth == 16:
        loaded = read_rgb16_png(path)
        if loaded.icc_profile is None:
            raise ValueError(f"color chart is missing an ICC profile: {path}")
        return loaded.icc_profile
    with Image.open(path) as image:
        image.load()
        payload = image.info.get("icc_profile")
    if not isinstance(payload, bytes) or not payload:
        raise ValueError(f"color chart is missing an ICC profile: {path}")
    return payload


def write_nearest_reference(
    path: Path,
    chart: ColorChart,
    *,
    scale: int,
    bit_depth: Literal[8, 16],
) -> Path:
    if scale < 1:
        raise ValueError("reference scale must be a positive integer")
    width = chart.width * scale
    height = chart.height * scale
    pixels_8 = np.zeros((height, width, 3), dtype=np.uint8)
    for patch in chart.patches:
        target = patch.scaled(scale)
        pixels_8[
            target.y : target.y + target.height,
            target.x : target.x + target.width,
        ] = patch.encoded_rgb
    if bit_depth == 8:
        Image.fromarray(pixels_8, mode="RGB").save(path, icc_profile=chart.icc_profile)
    else:
        write_rgb16_png(path, _uint8_to_uint16(pixels_8), icc_profile=chart.icc_profile)
    return path


def crop_profiled_rgb(source: Path, destination: Path, patch: ColorPatch) -> Path:
    metadata = inspect_image(source)
    if metadata.mode != "RGB":
        raise ValueError("color chart crops require RGB images")
    box = (patch.x, patch.y, patch.x + patch.width, patch.y + patch.height)
    if metadata.bit_depth == 16:
        loaded = read_rgb16_png(source)
        if loaded.icc_profile is None:
            raise ValueError("16-bit color crop requires an embedded ICC profile")
        pixels = loaded.pixels[box[1] : box[3], box[0] : box[2]]
        if pixels.shape[0] != patch.height or pixels.shape[1] != patch.width:
            raise ValueError("16-bit color crop does not match the requested patch")
        write_rgb16_png(destination, pixels, icc_profile=loaded.icc_profile)
        return destination
    with Image.open(source) as image:
        image.load()
        icc = image.info.get("icc_profile")
        if not isinstance(icc, bytes) or not icc:
            raise ValueError("8-bit color crop requires an embedded ICC profile")
        cropped = image.crop(box)
        cropped.save(destination, format="PNG", icc_profile=icc)
    return destination


def write_interior_mosaic(
    source: Path,
    destination: Path,
    patches: tuple[ColorPatch, ...],
    *,
    scale: int,
    margin: int = PATCH_MARGIN,
) -> Path:
    interiors = [patch.scaled(scale).interior(margin * scale) for patch in patches]
    first = interiors[0]
    metadata = inspect_image(source)
    mosaic_width = first.width * len(interiors)
    mosaic_height = first.height
    if metadata.bit_depth == 16:
        loaded = read_rgb16_png(source)
        if loaded.icc_profile is None:
            raise ValueError("16-bit mosaic requires an embedded ICC profile")
        mosaic = np.zeros((mosaic_height, mosaic_width, 3), dtype=np.uint16)
        for index, interior in enumerate(interiors):
            tile = _extract(loaded.pixels, interior)
            mosaic[:, index * first.width : (index + 1) * first.width] = tile
        write_rgb16_png(destination, mosaic, icc_profile=loaded.icc_profile)
        return destination
    with Image.open(source) as image:
        image.load()
        icc = image.info.get("icc_profile")
        if not isinstance(icc, bytes) or not icc:
            raise ValueError("8-bit mosaic requires an embedded ICC profile")
        pixels = np.asarray(image)
        mosaic = np.zeros((mosaic_height, mosaic_width, 3), dtype=pixels.dtype)
        for index, interior in enumerate(interiors):
            mosaic[:, index * first.width : (index + 1) * first.width] = _extract(pixels, interior)
        Image.fromarray(mosaic, mode="RGB").save(destination, icc_profile=icc)
    return destination


def _extract(pixels: NDArray[np.generic], patch: ColorPatch) -> NDArray[np.generic]:
    tile = pixels[patch.y : patch.y + patch.height, patch.x : patch.x + patch.width]
    if tile.shape[0] != patch.height or tile.shape[1] != patch.width:
        raise ValueError(f"cannot extract patch {patch.patch_id} from image")
    return tile


def _uint8_to_uint16(pixels: NDArray[np.uint8]) -> NDArray[np.uint16]:
    return (pixels.astype(np.uint16) * 257).astype(np.uint16)
