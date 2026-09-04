"""Freeze commercial inputs before importing them into a private benchmark session."""

from __future__ import annotations

import hashlib
import os
import stat
from pathlib import Path, PurePosixPath, PureWindowsPath

MAX_IMAGE_BYTES = 2 * 1024**3
MAX_JSON_BYTES = 4 * 1024**2


def local_artifact(root: Path, relative: str, *, max_bytes: int) -> Path:
    """Resolve a portable file name without following a symbolic link at any level."""
    parts = PurePosixPath(relative)
    windows = PureWindowsPath(relative)
    if (
        not relative
        or relative.strip() != relative
        or "\\" in relative
        or parts.is_absolute()
        or windows.drive
        or any(part in {"", ".", ".."} for part in relative.split("/"))
    ):
        raise ValueError(f"invalid commercial artifact path: {relative!r}")
    current = root
    for part in parts.parts:
        current = current / part
        metadata = current.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise ValueError(f"commercial artifact contains a symbolic link: {relative}")
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > max_bytes:
        raise ValueError(f"commercial artifact is not a bounded regular file: {relative}")
    return current


def copy_verified_artifact(
    root: Path, relative: str, destination: Path, expected_sha256: str, *, max_bytes: int
) -> None:
    """Hash the actual bytes copied, then publish only an exact copy of the checked file."""
    source = local_artifact(root, relative, max_bytes=max_bytes)
    descriptor = os.open(source, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError(f"commercial artifact changed type: {relative}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        copied = 0
        with destination.open("xb") as output:
            os.chmod(destination, 0o600)
            while chunk := stream.read(1024 * 1024):
                copied += len(chunk)
                if copied > max_bytes:
                    raise ValueError(f"commercial artifact exceeds its byte limit: {relative}")
                digest.update(chunk)
                output.write(chunk)
            output.flush()
            os.fsync(output.fileno())
        if digest.hexdigest() != expected_sha256:
            raise ValueError(f"commercial artifact changed during import: {relative}")
