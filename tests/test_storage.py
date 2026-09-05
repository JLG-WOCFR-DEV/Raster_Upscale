from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest

from raster_upscale.storage import publish_file_atomic, write_json_atomic


def test_atomic_json_replace_never_exposes_partial_destination(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    destination = tmp_path / "state.json"
    original = {"generation": 1}
    destination.write_text(json.dumps(original), encoding="utf-8")

    def crash_before_replace(source, target) -> None:
        assert Path(source).is_file()
        assert Path(target) == destination
        raise OSError("synthetic crash before replace")

    monkeypatch.setattr("raster_upscale.storage.os.replace", crash_before_replace)
    with pytest.raises(OSError, match="synthetic crash"):
        write_json_atomic(destination, {"generation": 2})

    assert json.loads(destination.read_text(encoding="utf-8")) == original
    assert list(tmp_path.glob(".state.json.*.tmp")) == []


def test_atomic_json_fsyncs_file_and_parent_directory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    destination = tmp_path / "state.json"
    real_fsync = os.fsync
    fsynced_modes: list[str] = []

    def observe_fsync(descriptor: int) -> None:
        mode = os.fstat(descriptor).st_mode
        fsynced_modes.append("directory" if stat.S_ISDIR(mode) else "file")
        real_fsync(descriptor)

    monkeypatch.setattr("raster_upscale.storage.os.fsync", observe_fsync)
    write_json_atomic(destination, {"generation": 2})

    assert json.loads(destination.read_text(encoding="utf-8")) == {"generation": 2}
    expected = ["file"] if os.name == "nt" else ["file", "directory"]
    assert fsynced_modes == expected


def test_atomic_json_parent_fsync_failure_leaves_complete_new_document(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    destination = tmp_path / "state.json"
    destination.write_text(json.dumps({"generation": 1}), encoding="utf-8")

    def crash_after_replace(directory: Path) -> None:
        assert directory == tmp_path
        raise OSError("synthetic crash after replace")

    monkeypatch.setattr("raster_upscale.storage._fsync_directory", crash_after_replace)
    with pytest.raises(OSError, match="synthetic crash after replace"):
        write_json_atomic(destination, {"generation": 2})

    assert json.loads(destination.read_text(encoding="utf-8")) == {"generation": 2}
    assert list(tmp_path.glob(".state.json.*.tmp")) == []


def test_atomic_file_publication_fsyncs_with_a_windows_compatible_handle(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    staging = tmp_path / ".evidence.zip.part"
    destination = tmp_path / "evidence.zip"
    staging.write_bytes(b"zip payload")
    real_open = Path.open
    opened_modes: list[str] = []

    def observe_open(path: Path, mode: str = "r", *args, **kwargs):
        if path == staging:
            opened_modes.append(mode)
        return real_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", observe_open)
    publish_file_atomic(staging, destination)

    assert opened_modes == ["r+b"]
    assert destination.read_bytes() == b"zip payload"
    assert not staging.exists()


@pytest.mark.parametrize("occupied", [True, False])
def test_exclusive_atomic_file_publication_never_replaces(tmp_path: Path, occupied: bool) -> None:
    staging = tmp_path / ".image.part"
    destination = tmp_path / "image.png"
    staging.write_bytes(b"new")
    if occupied:
        destination.write_bytes(b"existing")
        with pytest.raises(FileExistsError):
            publish_file_atomic(staging, destination, overwrite=False)
        assert destination.read_bytes() == b"existing"
        assert staging.read_bytes() == b"new"
    else:
        publish_file_atomic(staging, destination, overwrite=False)
        assert destination.read_bytes() == b"new"
        assert not staging.exists()


def test_exclusive_publication_does_not_fall_back_when_links_unsupported(tmp_path: Path, monkeypatch) -> None:
    staging = tmp_path / ".image.part"
    destination = tmp_path / "image.png"
    staging.write_bytes(b"new")

    def unsupported(*args, **kwargs):
        raise OSError("hard links unsupported")

    monkeypatch.setattr(os, "link", unsupported)
    with pytest.raises(OSError, match="unsupported"):
        publish_file_atomic(staging, destination, overwrite=False)
    assert not destination.exists()
    assert staging.read_bytes() == b"new"
