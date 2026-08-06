from __future__ import annotations

import io
from collections.abc import Iterable
from typing import Any

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from raster_upscale.corpus.schema import DegradationStep


_RESAMPLERS = {
    "nearest": Image.Resampling.NEAREST,
    "box": Image.Resampling.BOX,
    "bilinear": Image.Resampling.BILINEAR,
    "bicubic": Image.Resampling.BICUBIC,
    "lanczos": Image.Resampling.LANCZOS,
}


def apply_degradation(
    source: Image.Image,
    steps: Iterable[DegradationStep],
    *,
    seed: int,
) -> Image.Image:
    image = source.copy()
    rng = np.random.default_rng(seed)
    for step in steps:
        image = _apply_step(image, step.operation, step.parameters, rng)
    return image


def _apply_step(
    image: Image.Image,
    operation: str,
    parameters: dict[str, Any],
    rng: np.random.Generator,
) -> Image.Image:
    if operation == "gaussian_blur":
        return image.filter(ImageFilter.GaussianBlur(float(parameters.get("radius", 1.0))))
    if operation == "downsample":
        factor = float(parameters.get("factor", 4.0))
        if factor <= 0:
            raise ValueError("downsample factor must be positive")
        size = (max(1, round(image.width / factor)), max(1, round(image.height / factor)))
        return image.resize(size, _resampler(parameters.get("resample", "lanczos")))
    if operation == "gaussian_noise":
        return _gaussian_noise(
            image,
            rng,
            sigma=float(parameters.get("sigma", 4.0)),
            monochrome=bool(parameters.get("monochrome", False)),
        )
    if operation == "jpeg_roundtrip":
        return _jpeg_roundtrip(
            image,
            quality=int(parameters.get("quality", 75)),
            subsampling=int(parameters.get("subsampling", 2)),
        )
    if operation == "unsharp_mask":
        return image.filter(
            ImageFilter.UnsharpMask(
                radius=float(parameters.get("radius", 1.5)),
                percent=int(parameters.get("percent", 150)),
                threshold=int(parameters.get("threshold", 2)),
            )
        )
    if operation == "resize_cycle":
        factor = float(parameters.get("factor", 0.7))
        if not 0 < factor < 1:
            raise ValueError("resize_cycle factor must be between 0 and 1")
        reduced = image.resize(
            (max(1, round(image.width * factor)), max(1, round(image.height * factor))),
            _resampler(parameters.get("down", "bicubic")),
        )
        return reduced.resize(image.size, _resampler(parameters.get("up", "bicubic")))
    if operation == "chromatic_aberration":
        return _chromatic_aberration(image, int(parameters.get("pixels", 1)))
    if operation == "posterize":
        alpha = image.getchannel("A") if "A" in image.getbands() else None
        result = ImageOps.posterize(image.convert("RGB"), int(parameters.get("bits", 6)))
        if alpha is not None:
            result.putalpha(alpha)
        return result
    if operation == "contrast":
        return ImageEnhance.Contrast(image).enhance(float(parameters.get("factor", 1.0)))
    raise ValueError(f"Unknown degradation operation: {operation}")


def _resampler(value: Any) -> Image.Resampling:
    try:
        return _RESAMPLERS[str(value)]
    except KeyError as exc:
        raise ValueError(f"Unknown resampler: {value}") from exc


def _gaussian_noise(
    image: Image.Image,
    rng: np.random.Generator,
    *,
    sigma: float,
    monochrome: bool,
) -> Image.Image:
    alpha = image.getchannel("A") if "A" in image.getbands() else None
    rgb = np.asarray(image.convert("RGB"), dtype=np.float32)
    shape = (*rgb.shape[:2], 1 if monochrome else 3)
    noise = rng.normal(0.0, sigma, size=shape).astype(np.float32)
    if monochrome:
        noise = np.repeat(noise, 3, axis=2)
    result = Image.fromarray(np.clip(rgb + noise, 0, 255).astype(np.uint8), mode="RGB")
    if alpha is not None:
        result.putalpha(alpha)
    return result


def _jpeg_roundtrip(image: Image.Image, *, quality: int, subsampling: int) -> Image.Image:
    buffer = io.BytesIO()
    image.convert("RGB").save(
        buffer,
        format="JPEG",
        quality=quality,
        subsampling=subsampling,
        optimize=False,
    )
    buffer.seek(0)
    with Image.open(buffer) as encoded:
        encoded.load()
        return encoded.convert("RGB")


def _chromatic_aberration(image: Image.Image, pixels: int) -> Image.Image:
    if pixels <= 0:
        return image.copy()
    alpha = image.getchannel("A") if "A" in image.getbands() else None
    red, green, blue = image.convert("RGB").split()
    red = _shift(red, pixels)
    blue = _shift(blue, -pixels)
    result = Image.merge("RGB", (red, green, blue))
    if alpha is not None:
        result.putalpha(alpha)
    return result


def _shift(channel: Image.Image, x: int) -> Image.Image:
    shifted = Image.new("L", channel.size)
    shifted.paste(channel, (x, 0))
    if x > 0:
        edge = channel.crop((0, 0, 1, channel.height)).resize((x, channel.height))
        shifted.paste(edge, (0, 0))
    elif x < 0:
        width = -x
        edge = channel.crop((channel.width - 1, 0, channel.width, channel.height))
        shifted.paste(edge.resize((width, channel.height)), (channel.width - width, 0))
    return shifted
