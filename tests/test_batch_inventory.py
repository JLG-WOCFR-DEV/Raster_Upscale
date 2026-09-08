from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image
from typer.testing import CliRunner

from raster_upscale.batch.inputs import inventory_batch_sources
from raster_upscale.cli import app


def _image(path: Path, color: tuple[int, int, int]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 6), color).save(path)
    return path


def _symlink(target: Path, destination: Path, *, directory: bool = False) -> Path:
    try:
        destination.symlink_to(target, target_is_directory=directory)
    except OSError as exc:
        pytest.skip(f"symlinks are unavailable: {exc}")
    return destination


def test_inventory_nested_directory_preserves_tree(tmp_path: Path) -> None:
    first = _image(tmp_path / "a" / "first.png", (1, 2, 3))
    second = _image(tmp_path / "b" / "nested" / "second.jpg", (4, 5, 6))
    (tmp_path / "ignored.txt").write_text("not an image", encoding="utf-8")

    inventory = inventory_batch_sources(str(tmp_path), recursive=True, preserve_tree=True)

    assert [item.relative_source.as_posix() for item in inventory.items] == [
        "a/first.png",
        "b/nested/second.jpg",
    ]
    assert {item.path for item in inventory.items} == {first.resolve(), second.resolve()}
    assert inventory.rejections == ()
    assert inventory.truncated is False
    assert inventory.recursive is True


def test_inventory_without_recursive_keeps_only_direct_files(tmp_path: Path) -> None:
    top = _image(tmp_path / "top.png", (1, 1, 1))
    _image(tmp_path / "nested" / "hidden.png", (2, 2, 2))

    inventory = inventory_batch_sources(str(tmp_path), recursive=False)

    assert [item.path for item in inventory.items] == [top.resolve()]
    assert inventory.recursive is False


def test_inventory_equal_names_preserved_in_tree_and_collide_when_flat(tmp_path: Path) -> None:
    first = _image(tmp_path / "one" / "same.png", (1, 2, 3))
    second = _image(tmp_path / "two" / "same.png", (4, 5, 6))

    tree = inventory_batch_sources(str(tmp_path), recursive=True, preserve_tree=True)
    assert {item.path for item in tree.items} == {first.resolve(), second.resolve()}
    assert tree.rejections == ()

    flat = inventory_batch_sources(str(tmp_path), recursive=True, preserve_tree=False)
    assert len(flat.items) == 1
    assert any(rejection.code == "collision" for rejection in flat.rejections)


def test_inventory_refuses_symlink_file_and_keeps_the_real_image(tmp_path: Path) -> None:
    source = _image(tmp_path / "real.png", (1, 2, 3))
    _symlink(source, tmp_path / "alias.png")

    inventory = inventory_batch_sources(str(tmp_path), recursive=False)

    assert [item.path for item in inventory.items] == [source.resolve()]
    assert any(rejection.code == "symlink" for rejection in inventory.rejections)


def test_inventory_refuses_symlink_folder_specification(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    _image(real / "a.png", (1, 2, 3))
    alias = _symlink(real, tmp_path / "alias", directory=True)

    inventory = inventory_batch_sources(str(alias), recursive=True)

    assert inventory.items == ()
    assert inventory.rejections[0].code == "symlink"


def test_inventory_refuses_symlink_subdirectory(tmp_path: Path) -> None:
    nested = tmp_path / "nested"
    nested.mkdir()
    _image(nested / "inside.png", (9, 9, 9))
    _image(tmp_path / "top.png", (3, 3, 3))
    _symlink(nested, tmp_path / "linked", directory=True)

    inventory = inventory_batch_sources(str(tmp_path), recursive=True)

    assert [item.relative_source.as_posix() for item in inventory.items] == [
        "nested/inside.png",
        "top.png",
    ]
    assert any(rejection.code == "symlink" for rejection in inventory.rejections)


def test_inventory_empty_folder(tmp_path: Path) -> None:
    folder = tmp_path / "empty"
    folder.mkdir()

    inventory = inventory_batch_sources(str(folder), recursive=True)

    assert inventory.items == ()
    assert [rejection.code for rejection in inventory.rejections] == ["empty"]


def test_inventory_caps_accepted_images_and_reports_overflow(tmp_path: Path) -> None:
    for index in range(5):
        _image(tmp_path / f"{index}.png", (index, index, index))

    inventory = inventory_batch_sources(str(tmp_path), recursive=False, limit=3)

    assert len(inventory.items) == 3
    assert inventory.truncated is True
    assert inventory.limit == 3
    assert any(rejection.code == "limit" for rejection in inventory.rejections)


def test_inventory_lists_invalid_png_without_inspecting_pixels(tmp_path: Path) -> None:
    bogus = tmp_path / "broken.png"
    bogus.write_bytes(b"not-a-png")

    inventory = inventory_batch_sources(str(tmp_path), recursive=False)

    assert [item.relative_source.as_posix() for item in inventory.items] == ["broken.png"]
    assert inventory.rejections == ()


def test_inventory_visit_bound_stops_unbounded_scans(tmp_path: Path) -> None:
    for index in range(6):
        _image(tmp_path / f"{index}.png", (1, 2, 3))

    inventory = inventory_batch_sources(str(tmp_path), recursive=False, max_visited=2)

    assert inventory.truncated is True
    assert inventory.visited > 2
    assert len(inventory.items) <= 2
    assert any(rejection.code == "limit" for rejection in inventory.rejections)


def test_batch_inventory_json_envelope_is_partial_when_rejections_exist(tmp_path: Path) -> None:
    _image(tmp_path / "keep.png", (1, 2, 3))
    _symlink(tmp_path / "keep.png", tmp_path / "alias.png")

    result = CliRunner().invoke(
        app,
        ["batch", "inventory", str(tmp_path), "--json"],
        prog_name="raster-upscale",
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["command"] == "batch.inventory"
    assert payload["status"] == "partial"
    assert payload["error"] is None
    assert payload["result"]["recursive"] is False
    assert payload["result"]["items"][0]["relative_source"] == "keep.png"
    assert payload["result"]["rejections"][0]["code"] == "symlink"


def test_batch_inventory_json_succeeds_for_a_nested_recursive_scan(tmp_path: Path) -> None:
    _image(tmp_path / "nested" / "leaf.webp", (8, 8, 8))

    result = CliRunner().invoke(
        app,
        ["batch", "inventory", str(tmp_path), "--recursive", "--json"],
        prog_name="raster-upscale",
    )

    payload = json.loads(result.stdout)
    assert result.exit_code == 0, result.output
    assert payload["status"] == "succeeded"
    assert payload["result"]["items"][0]["relative_source"] == "nested/leaf.webp"
    assert payload["result"]["truncated"] is False
