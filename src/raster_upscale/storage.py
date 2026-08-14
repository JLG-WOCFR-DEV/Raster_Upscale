from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


def write_json_atomic(path: Path, payload: Any) -> None:
    """Durably publish a JSON document without exposing a partial destination."""
    document = json.dumps(payload, indent=2, ensure_ascii=False)
    write_text_atomic(path, document)


def write_text_atomic(path: Path, content: str, *, encoding: str = "utf-8") -> None:
    """Write, fsync and atomically replace a text file, then fsync its directory."""
    destination = path.expanduser()
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".tmp",
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding=encoding) as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, destination)
        _fsync_directory(destination.parent)
    except BaseException:
        temporary_path.unlink(missing_ok=True)
        raise


def publish_file_atomic(source: Path, destination: Path) -> None:
    """Durably replace destination with an already-written sibling file."""
    staged = source.expanduser().absolute()
    target = destination.expanduser().absolute()
    if staged.parent != target.parent:
        raise ValueError("atomic publication requires a sibling staging file")
    if staged.is_symlink() or not staged.is_file():
        raise ValueError("atomic publication requires a regular staging file")
    # Windows FlushFileBuffers (used by os.fsync) rejects a read-only handle.
    # The staging file is ours and is about to be atomically replaced, so open it
    # read/write without modifying its contents.
    with staged.open("r+b") as stream:
        os.fsync(stream.fileno())
    os.replace(staged, target)
    _fsync_directory(target.parent)


def _fsync_directory(directory: Path) -> None:
    # Windows does not expose portable directory handles through os.open. The replace is
    # still atomic there; POSIX additionally persists the directory entry before return.
    if os.name == "nt":
        return
    descriptor = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
