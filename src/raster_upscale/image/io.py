from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps


@dataclass(frozen=True)
class ImageMetadata:
    path: str
    sha256: str
    format: str | None
    width: int
    height: int
    mode: str
    bands: tuple[str, ...]
    has_alpha: bool
    icc_profile_sha256: str | None
    icc_profile_bytes: int
    exif_present: bool
    orientation_applied: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "sha256": self.sha256,
            "format": self.format,
            "width": self.width,
            "height": self.height,
            "mode": self.mode,
            "bands": list(self.bands),
            "has_alpha": self.has_alpha,
            "icc_profile_sha256": self.icc_profile_sha256,
            "icc_profile_bytes": self.icc_profile_bytes,
            "exif_present": self.exif_present,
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
    with Image.open(path) as image:
        icc = image.info.get("icc_profile") or b""
        exif = image.getexif()
        return ImageMetadata(
            path=str(path.resolve()),
            sha256=sha256_file(path),
            format=image.format,
            width=image.width,
            height=image.height,
            mode=image.mode,
            bands=tuple(image.getbands()),
            has_alpha="A" in image.getbands(),
            icc_profile_sha256=hashlib.sha256(icc).hexdigest() if icc else None,
            icc_profile_bytes=len(icc),
            exif_present=bool(exif),
            orientation_applied=orientation_applied,
        )


def prepare_input(source: Path, destination: Path) -> PreparedImage:
    if not source.is_file():
        raise FileNotFoundError(source)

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
