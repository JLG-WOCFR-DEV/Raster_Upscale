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
    if operation == "anisotropic_blur":
        return _anisotropic_blur(
            image,
            radius=float(parameters.get("radius", 1.5)),
            ratio=float(parameters.get("ratio", 3.0)),
            angle_deg=float(parameters.get("angle_deg", 0.0)),
        )
    if operation == "poisson_noise":
        return _poisson_noise(
            image,
            rng,
            scale=float(parameters.get("scale", 32.0)),
        )
    if operation == "double_jpeg":
        return _double_jpeg(
            image,
            quality=int(parameters.get("quality", 60)),
            second_quality=int(parameters.get("second_quality", 50)),
            subsampling=int(parameters.get("subsampling", 2)),
        )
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


def _poisson_noise(
    image: Image.Image,
    rng: np.random.Generator,
    *,
    scale: float,
) -> Image.Image:
    """Photon-count Poisson noise. ``scale`` is the expected count at white (255)."""
    if scale <= 0:
        raise ValueError("poisson_noise scale must be positive")
    alpha = image.getchannel("A") if "A" in image.getbands() else None
    rgb = np.asarray(image.convert("RGB"), dtype=np.float32)
    lam = np.clip(rgb / 255.0 * scale, 0.0, None)
    noisy = rng.poisson(lam).astype(np.float32) * (255.0 / scale)
    result = Image.fromarray(np.clip(noisy, 0, 255).astype(np.uint8), mode="RGB")
    if alpha is not None:
        result.putalpha(alpha)
    return result


def _double_jpeg(
    image: Image.Image,
    *,
    quality: int,
    second_quality: int,
    subsampling: int,
) -> Image.Image:
    first = _jpeg_roundtrip(image, quality=quality, subsampling=subsampling)
    return _jpeg_roundtrip(first, quality=second_quality, subsampling=subsampling)


def _anisotropic_blur(
    image: Image.Image,
    *,
    radius: float,
    ratio: float,
    angle_deg: float,
) -> Image.Image:
    """Oriented Gaussian blur. ``ratio`` is major/minor sigma (must be >= 1)."""
    if radius <= 0:
        return image.copy()
    if ratio < 1.0:
        raise ValueError("anisotropic_blur ratio must be >= 1")
    alpha = image.getchannel("A") if "A" in image.getbands() else None
    kernel = _oriented_gaussian_kernel(radius=radius, ratio=ratio, angle_deg=angle_deg)
    result = _convolve_rgb(image.convert("RGB"), kernel)
    if alpha is not None:
        result.putalpha(alpha)
    return result


def _oriented_gaussian_kernel(
    *,
    radius: float,
    ratio: float,
    angle_deg: float,
    truncate: float = 3.0,
) -> np.ndarray:
    sigma_major = max(float(radius), 1e-3)
    sigma_minor = max(sigma_major / float(ratio), 1e-3)
    half = int(np.ceil(truncate * sigma_major))
    yy, xx = np.mgrid[-half : half + 1, -half : half + 1]
    theta = np.deg2rad(float(angle_deg))
    cos_t = float(np.cos(theta))
    sin_t = float(np.sin(theta))
    xr = cos_t * xx + sin_t * yy
    yr = -sin_t * xx + cos_t * yy
    kernel = np.exp(-0.5 * ((xr / sigma_major) ** 2 + (yr / sigma_minor) ** 2))
    total = float(kernel.sum())
    if total <= 0:
        raise ValueError("anisotropic blur kernel is empty")
    return (kernel / total).astype(np.float32)


def _convolve_rgb(image: Image.Image, kernel: np.ndarray) -> Image.Image:
    from numpy.lib.stride_tricks import sliding_window_view

    arr = np.asarray(image.convert("RGB"), dtype=np.float32)
    kh, kw = int(kernel.shape[0]), int(kernel.shape[1])
    pad_y, pad_x = kh // 2, kw // 2
    padded = np.pad(arr, ((pad_y, pad_y), (pad_x, pad_x), (0, 0)), mode="edge")
    windows = sliding_window_view(padded, (kh, kw), axis=(0, 1))
    out = np.einsum("hwcij,ij->hwc", windows, kernel.astype(np.float32))
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGB")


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
