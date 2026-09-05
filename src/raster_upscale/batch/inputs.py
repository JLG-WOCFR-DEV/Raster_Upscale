from __future__ import annotations

import glob
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from raster_upscale.batch.naming import render_output_name
from raster_upscale.image.gainmap import GainMapObservation, observe_jpeg_gain_map
from raster_upscale.image.io import inspect_image, sha256_file

SUPPORTED_IMAGE_SUFFIXES = frozenset({".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"})


@dataclass(frozen=True)
class ResolvedBatchInput:
    source: Path
    source_sha256: str
    width: int
    height: int
    encoded_width: int
    encoded_height: int
    has_alpha: bool
    bit_depth: int | None
    exif_present: bool
    exif_orientation: int | None
    gps_present: bool
    thumbnail_present: bool
    icc_profile_sha256: str | None
    gain_map: GainMapObservation
    relative_source: PurePosixPath


def resolve_batch_inputs(
    specifications: list[str],
    *,
    preserve_tree: bool,
) -> list[ResolvedBatchInput]:
    if not specifications:
        raise ValueError("At least one input file, directory, or glob is required")
    discovered: dict[Path, tuple[Path, Path]] = {}
    for specification in specifications:
        candidates, root = _expand_specification(specification)
        if not candidates:
            raise ValueError(f"Input specification matched no supported images: {specification}")
        for candidate in candidates:
            resolved = candidate.expanduser().resolve()
            discovered.setdefault(resolved, (candidate, root))

    items: list[ResolvedBatchInput] = []
    relative_owners: dict[str, Path] = {}
    for source in sorted(discovered, key=lambda path: path.as_posix().casefold()):
        original, root = discovered[source]
        _reject_symlink_below_root(original, root)
        if source.suffix.lower() not in SUPPORTED_IMAGE_SUFFIXES:
            continue
        metadata = inspect_image(source)
        relative = (
            PurePosixPath(original.relative_to(root).as_posix())
            if preserve_tree
            else PurePosixPath(source.name)
        )
        _validate_relative(relative)
        key = relative.as_posix().casefold()
        owner = relative_owners.get(key)
        if owner is not None and owner != source:
            raise ValueError(
                f"Input naming collision for {relative.as_posix()}: {owner} and {source}"
            )
        relative_owners[key] = source
        items.append(
            ResolvedBatchInput(
                source=source,
                source_sha256=sha256_file(source),
                width=metadata.display_width,
                height=metadata.display_height,
                encoded_width=metadata.width,
                encoded_height=metadata.height,
                has_alpha=metadata.has_alpha,
                bit_depth=metadata.bit_depth,
                exif_present=metadata.exif_present,
                exif_orientation=metadata.exif_orientation,
                gps_present=metadata.gps_present,
                thumbnail_present=metadata.thumbnail_present,
                icc_profile_sha256=metadata.icc_profile_sha256,
                gain_map=observe_jpeg_gain_map(source),
                relative_source=relative,
            )
        )
    if not items:
        raise ValueError("Input specifications contain no supported images")
    return items


def output_relative_path(
    item: ResolvedBatchInput,
    *,
    name_suffix: str,
    extension: str = ".png",
    name_template: str | None = None,
    target_width: int = 0,
    target_height: int = 0,
    index: int = 1,
) -> PurePosixPath:
    if any(character in name_suffix for character in ("/", "\\", "\x00")):
        raise ValueError("name suffix cannot contain path separators or NUL")
    parent = item.relative_source.parent
    if not extension.startswith(".") or any(
        character in extension for character in ("/", "\\", "\x00")
    ):
        raise ValueError("output extension must be a safe filename suffix")
    filename = f"{item.relative_source.stem}{name_suffix}{extension}"
    if name_template is not None:
        filename = render_output_name(
            name_template, name=item.relative_source.stem, width=target_width,
            height=target_height, index=index, extension=extension,
        )
    relative = parent / filename
    _validate_relative(relative)
    return relative


def _expand_specification(specification: str) -> tuple[list[Path], Path]:
    expanded = Path(specification).expanduser()
    if glob.has_magic(str(expanded)):
        root = _glob_root(expanded)
        matches = [Path(match) for match in glob.glob(str(expanded), recursive=True)]
        candidates = _supported_files(matches)
        return candidates, root
    if expanded.is_symlink():
        raise ValueError(f"Batch input cannot be a symbolic link: {expanded}")
    if expanded.is_file():
        return _supported_files([expanded]), expanded.parent
    if expanded.is_dir():
        return _supported_files(expanded.rglob("*")), expanded
    raise ValueError(f"Batch input does not exist: {expanded}")


def _supported_files(paths) -> list[Path]:
    return sorted(
        (
            path
            for path in paths
            if path.is_file() and path.suffix.lower() in SUPPORTED_IMAGE_SUFFIXES
        ),
        key=lambda path: path.as_posix().casefold(),
    )


def _glob_root(pattern: Path) -> Path:
    parts: list[str] = []
    for part in pattern.parts:
        if glob.has_magic(part):
            break
        parts.append(part)
    root = Path(*parts) if parts else Path.cwd()
    if root.is_file():
        root = root.parent
    if not root.exists() or not root.is_dir() or root.is_symlink():
        raise ValueError(f"Glob root is not a regular directory: {root}")
    return root


def _reject_symlink_below_root(path: Path, root: Path) -> None:
    if path.is_symlink():
        raise ValueError(f"Batch input cannot be a symbolic link: {path}")
    current = path.absolute().parent
    root_absolute = root.absolute()
    while current != root_absolute and current != current.parent:
        if current.is_symlink():
            raise ValueError(f"Batch input traverses a symbolic link: {path}")
        current = current.parent


def _validate_relative(path: PurePosixPath) -> None:
    if path.is_absolute() or not path.parts or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError(f"Unsafe relative batch path: {path}")
