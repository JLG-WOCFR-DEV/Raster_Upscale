from __future__ import annotations

import glob
import os
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from raster_upscale.batch.identity import canonical_identity_key
from raster_upscale.batch.naming import render_output_name
from raster_upscale.image.gainmap import GainMapObservation, observe_jpeg_gain_map
from raster_upscale.image.io import (
    UNSUPPORTED_TIFF_VARIANT_CODE,
    UnsupportedImageVariantError,
    inspect_image,
    sha256_file,
    unsupported_image_variant,
)

SUPPORTED_IMAGE_SUFFIXES = frozenset({".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"})
MAX_BATCH_INVENTORY_ITEMS = 200
MAX_BATCH_INVENTORY_VISITED = 4_000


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
    for source in sorted(
        discovered,
        key=lambda path: (canonical_identity_key(path), path.as_posix()),
    ):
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
        key = canonical_identity_key(relative.as_posix())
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
            name_template,
            name=item.relative_source.stem,
            width=target_width,
            height=target_height,
            index=index,
            extension=extension,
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
        key=lambda path: (canonical_identity_key(path), path.as_posix()),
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


@dataclass(frozen=True)
class BatchInventoryItem:
    path: Path
    relative_source: PurePosixPath


@dataclass(frozen=True)
class BatchInventoryRejection:
    path: str
    code: str
    message: str


@dataclass(frozen=True)
class BatchInventory:
    items: tuple[BatchInventoryItem, ...]
    rejections: tuple[BatchInventoryRejection, ...]
    truncated: bool
    recursive: bool
    limit: int
    visited: int

    def as_machine_result(self) -> dict[str, object]:
        return {
            "items": [
                {"path": str(item.path), "relative_source": item.relative_source.as_posix()}
                for item in self.items
            ],
            "rejections": [
                {"path": rejection.path, "code": rejection.code, "message": rejection.message}
                for rejection in self.rejections
            ],
            "truncated": self.truncated,
            "recursive": self.recursive,
            "limit": self.limit,
            "visited": self.visited,
        }


def inventory_batch_sources(
    specification: str,
    *,
    recursive: bool = False,
    preserve_tree: bool = True,
    limit: int = MAX_BATCH_INVENTORY_ITEMS,
    max_visited: int = MAX_BATCH_INVENTORY_VISITED,
) -> BatchInventory:
    if limit < 1:
        raise ValueError("inventory limit must be at least 1")
    if max_visited < 1:
        raise ValueError("inventory visit bound must be at least 1")

    items: list[BatchInventoryItem] = []
    rejections: list[BatchInventoryRejection] = []
    truncated = False
    visited = 0
    owners: dict[str, Path] = {}
    overflow = 0

    expanded = Path(specification).expanduser()
    if expanded.is_symlink():
        return BatchInventory(
            items=(),
            rejections=(
                BatchInventoryRejection(
                    path=str(expanded),
                    code="symlink",
                    message=f"Batch input cannot be a symbolic link: {expanded}",
                ),
            ),
            truncated=False,
            recursive=recursive,
            limit=limit,
            visited=0,
        )
    if not expanded.exists():
        return BatchInventory(
            items=(),
            rejections=(
                BatchInventoryRejection(
                    path=str(expanded),
                    code="missing",
                    message=f"Batch input does not exist: {expanded}",
                ),
            ),
            truncated=False,
            recursive=recursive,
            limit=limit,
            visited=0,
        )

    if expanded.is_file():
        candidates = [expanded]
        root = expanded.parent
        visited = 1
    elif expanded.is_dir():
        candidates, truncated, visited, skipped = _bounded_directory_files(
            expanded, recursive=recursive, max_visited=max_visited
        )
        rejections.extend(skipped)
        root = expanded
    else:
        return BatchInventory(
            items=(),
            rejections=(
                BatchInventoryRejection(
                    path=str(expanded),
                    code="missing",
                    message=f"Batch input does not exist: {expanded}",
                ),
            ),
            truncated=False,
            recursive=recursive,
            limit=limit,
            visited=0,
        )

    if truncated:
        rejections.append(
            BatchInventoryRejection(
                path=str(expanded),
                code="limit",
                message=f"Scan borné après {max_visited} entrées.",
            )
        )

    for candidate in candidates:
        if candidate.is_symlink():
            if len(items) < limit:
                rejections.append(
                    BatchInventoryRejection(
                        path=str(candidate),
                        code="symlink",
                        message=f"Batch input cannot be a symbolic link: {candidate}",
                    )
                )
            continue
        if len(items) >= limit:
            if candidate.is_file() and candidate.suffix.lower() in SUPPORTED_IMAGE_SUFFIXES:
                overflow += 1
            continue
        try:
            resolved = candidate.expanduser().resolve()
            _reject_symlink_below_root(candidate, root)
        except ValueError as error:
            rejections.append(
                BatchInventoryRejection(path=str(candidate), code="symlink", message=str(error))
            )
            continue
        if not resolved.is_file() or resolved.suffix.lower() not in SUPPORTED_IMAGE_SUFFIXES:
            continue
        variant = unsupported_image_variant(resolved)
        if variant is not None:
            rejections.append(
                BatchInventoryRejection(
                    path=str(resolved),
                    code=UNSUPPORTED_TIFF_VARIANT_CODE,
                    message=str(UnsupportedImageVariantError(resolved, variant)),
                )
            )
            continue
        relative = (
            PurePosixPath(candidate.relative_to(root).as_posix())
            if preserve_tree
            else PurePosixPath(resolved.name)
        )
        try:
            _validate_relative(relative)
        except ValueError as error:
            rejections.append(
                BatchInventoryRejection(path=str(resolved), code="unsafe", message=str(error))
            )
            continue
        key = canonical_identity_key(relative.as_posix())
        owner = owners.get(key)
        if owner is not None:
            if owner != resolved:
                rejections.append(
                    BatchInventoryRejection(
                        path=str(resolved),
                        code="collision",
                        message=(
                            "Input naming collision for "
                            f"{relative.as_posix()}: {owner} and {resolved}"
                        ),
                    )
                )
            continue
        owners[key] = resolved
        items.append(BatchInventoryItem(path=resolved, relative_source=relative))

    items.sort(
        key=lambda item: (
            canonical_identity_key(item.relative_source.as_posix()),
            canonical_identity_key(item.path),
            str(item.path),
        )
    )
    if overflow:
        truncated = True
        rejections.append(
            BatchInventoryRejection(
                path=str(expanded),
                code="limit",
                message=f"{overflow} image(s) au-delà de la limite de {limit}.",
            )
        )
    if (
        expanded.is_dir()
        and not items
        and not any(
            rejection.code in {"collision", "symlink", "unsafe", "missing"}
            for rejection in rejections
        )
    ):
        rejections.append(
            BatchInventoryRejection(
                path=str(expanded),
                code="empty",
                message="Aucune image prise en charge dans ce dossier.",
            )
        )

    return BatchInventory(
        items=tuple(items),
        rejections=tuple(rejections),
        truncated=truncated,
        recursive=recursive,
        limit=limit,
        visited=visited,
    )


def _bounded_directory_files(
    directory: Path, *, recursive: bool, max_visited: int
) -> tuple[list[Path], bool, int, list[BatchInventoryRejection]]:
    found: list[Path] = []
    skipped: list[BatchInventoryRejection] = []
    visited = 0
    truncated = False
    if recursive:
        for dirpath, dirnames, filenames in os.walk(directory, followlinks=False):
            current = Path(dirpath)
            linked = sorted(name for name in dirnames if (current / name).is_symlink())
            for name in linked:
                visited += 1
                if visited > max_visited:
                    return found, True, visited, skipped
                linked_path = current / name
                skipped.append(
                    BatchInventoryRejection(
                        path=str(linked_path),
                        code="symlink",
                        message=f"Batch input cannot be a symbolic link: {linked_path}",
                    )
                )
            dirnames[:] = sorted(name for name in dirnames if not (current / name).is_symlink())
            for name in sorted(filenames):
                visited += 1
                if visited > max_visited:
                    return found, True, visited, skipped
                found.append(current / name)
    else:
        try:
            entries = sorted(
                directory.iterdir(),
                key=lambda path: (canonical_identity_key(path), path.as_posix()),
            )
        except OSError:
            return [], False, 0, skipped
        for entry in entries:
            visited += 1
            if visited > max_visited:
                return found, True, visited, skipped
            found.append(entry)
    return found, truncated, visited, skipped
