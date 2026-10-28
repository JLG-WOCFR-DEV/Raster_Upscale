from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import ExifTags, Image, ImageOps, TiffImagePlugin

from raster_upscale.image.png16 import declared_png_bit_depth

UNSUPPORTED_TIFF_VARIANT_CODE = "input.unsupported-tiff-variant"
# Pillow 12.3 n'identifie aucun BigTIFF big-endian, en 8 comme en 16 bits (R16-09b).
# Le pont Rust applique la même signature avant tout aperçu ou lancement.
_BIGTIFF_BIG_ENDIAN_SIGNATURE = b"MM\x00\x2b"


class UnsupportedImageVariantError(ValueError):
    code = UNSUPPORTED_TIFF_VARIANT_CODE

    def __init__(self, path: Path, variant: str) -> None:
        self.path = path
        self.variant = variant
        super().__init__(
            "BigTIFF big-endian (ordre des octets Motorola) non pris en charge : "
            f"{path.name}. Réenregistrez l’image en TIFF classique ou en BigTIFF "
            "little-endian, puis réessayez."
        )


def unsupported_image_variant(path: Path) -> str | None:
    try:
        with path.open("rb") as stream:
            signature = stream.read(4)
    except OSError:
        return None
    return "bigtiff-big-endian" if signature == _BIGTIFF_BIG_ENDIAN_SIGNATURE else None


def reject_unsupported_image_variant(path: Path) -> None:
    variant = unsupported_image_variant(path)
    if variant is not None:
        raise UnsupportedImageVariantError(path, variant)


@dataclass(frozen=True)
class ImageMetadata:
    path: str
    sha256: str
    format: str | None
    width: int
    height: int
    display_width: int
    display_height: int
    mode: str
    bit_depth: int | None
    bands: tuple[str, ...]
    has_alpha: bool
    icc_profile_sha256: str | None
    icc_profile_bytes: int
    exif_present: bool
    exif_orientation: int | None
    gps_present: bool
    thumbnail_present: bool
    orientation_applied: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "sha256": self.sha256,
            "format": self.format,
            "width": self.width,
            "height": self.height,
            "display_width": self.display_width,
            "display_height": self.display_height,
            "mode": self.mode,
            "bit_depth": self.bit_depth,
            "bands": list(self.bands),
            "has_alpha": self.has_alpha,
            "icc_profile_sha256": self.icc_profile_sha256,
            "icc_profile_bytes": self.icc_profile_bytes,
            "exif_present": self.exif_present,
            "exif_orientation": self.exif_orientation,
            "gps_present": self.gps_present,
            "thumbnail_present": self.thumbnail_present,
            "orientation_applied": self.orientation_applied,
        }


@dataclass(frozen=True)
class PreparedImage:
    path: Path
    metadata: ImageMetadata


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def inspect_image(path: Path, *, orientation_applied: bool = False) -> ImageMetadata:
    reject_unsupported_image_variant(path)
    with Image.open(path) as image:
        icc = image.info.get("icc_profile") or b""
        exif = image.getexif()
        raw_orientation = exif.get(ExifTags.Base.Orientation)
        orientation = (
            raw_orientation
            if isinstance(raw_orientation, int) and 1 <= raw_orientation <= 8
            else None
        )
        display_width, display_height = (
            (image.height, image.width)
            if orientation in {5, 6, 7, 8}
            else (image.width, image.height)
        )
        return ImageMetadata(
            path=str(path.resolve()),
            sha256=sha256_file(path),
            format=image.format,
            width=image.width,
            height=image.height,
            display_width=display_width,
            display_height=display_height,
            mode=image.mode,
            bit_depth=_inspect_bit_depth(path, image),
            bands=tuple(image.getbands()),
            has_alpha="A" in image.getbands(),
            icc_profile_sha256=hashlib.sha256(icc).hexdigest() if icc else None,
            icc_profile_bytes=len(icc),
            exif_present=bool(exif),
            exif_orientation=orientation,
            gps_present=_ifd_present(exif, ExifTags.IFD.GPSInfo),
            thumbnail_present=_ifd_present(exif, ExifTags.IFD.IFD1),
            orientation_applied=orientation_applied,
        )


def _ifd_present(exif: Image.Exif, ifd: ExifTags.IFD) -> bool:
    try:
        return bool(exif.get_ifd(ifd))
    except (KeyError, TypeError, ValueError, SyntaxError):
        # Malformed optional metadata must not make otherwise decodable pixels unreadable.
        return False


def _inspect_bit_depth(path: Path, image: Image.Image) -> int | None:
    if isinstance(image, TiffImagePlugin.TiffImageFile):
        # RGB/RGBA TIFF can decode to Pillow's 8-bit modes despite 16-bit source
        # samples. Inspect the file declaration before any pixel normalization.
        declared = image.tag_v2.get(258, (1,))  # TIFF BitsPerSample defaults to 1.
        samples = (declared,) if isinstance(declared, int) else declared
        if (
            not isinstance(samples, tuple)
            or not samples
            or any(type(value) is not int or not 1 <= value <= 64 for value in samples)
            or len(set(samples)) != 1
        ):
            raise ValueError("unsupported or inconsistent TIFF BitsPerSample")
        return int(samples[0])
    try:
        declared = declared_png_bit_depth(path)
    except ValueError:
        declared = None
    if declared in {8, 16}:
        return declared
    return _mode_bit_depth(image.mode)


def _mode_bit_depth(mode: str) -> int | None:
    if mode == "1":
        return 1
    if mode.startswith("I;16"):
        return 16
    if mode in {"I", "F"}:
        return 32
    if mode in {"L", "LA", "P", "PA", "RGB", "RGBA", "RGBX", "CMYK", "YCbCr"}:
        return 8
    return None


EXECUTION_BIT_DEPTH_LIMIT = 8


def assert_execution_bit_depth(bit_depth: int | None, *, path: Path | None = None) -> None:
    if bit_depth is None or bit_depth <= EXECUTION_BIT_DEPTH_LIMIT:
        return
    location = f" ({path})" if path is not None else ""
    raise ValueError(
        f"{bit_depth}-bit source pixels are not accepted on the execution path"
        f"{location}; the current pipeline would silently quantize them to 8-bit"
    )


def prepare_input(source: Path, destination: Path) -> PreparedImage:
    if not source.is_file():
        raise FileNotFoundError(source)
    assert_execution_bit_depth(inspect_image(source).bit_depth, path=source)

    destination.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(source) as raw:
        original_exif = raw.getexif()
        original_orientation = original_exif.get(274, 1)
        image = ImageOps.exif_transpose(raw)
        image.load()

        if image.mode not in {"L", "LA", "RGB", "RGBA", "I;16", "I"}:
            image = image.convert("RGBA" if "A" in image.getbands() else "RGB")

        save_kwargs: dict[str, Any] = {}
        icc = raw.info.get("icc_profile")
        if icc:
            save_kwargs["icc_profile"] = icc

        exif = image.getexif()
        if exif:
            exif[274] = 1
            save_kwargs["exif"] = exif.tobytes()

        image.save(destination, format="PNG", **save_kwargs)

    metadata = inspect_image(destination, orientation_applied=original_orientation not in (None, 1))
    return PreparedImage(path=destination, metadata=metadata)


def save_with_source_metadata(image: Image.Image, source_path: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    save_kwargs: dict[str, Any] = {}
    with Image.open(source_path) as source:
        icc = source.info.get("icc_profile")
        if icc:
            save_kwargs["icc_profile"] = icc
    image.save(destination, format="PNG", **save_kwargs)


def image_to_png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
