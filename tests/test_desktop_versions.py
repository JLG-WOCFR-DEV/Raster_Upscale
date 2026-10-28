from __future__ import annotations

import json
import tomllib
from pathlib import Path

from raster_upscale import __version__
from raster_upscale.release import project_version


def test_declared_core_and_desktop_versions_match_their_manifests() -> None:
    root = Path(__file__).resolve().parents[1]
    core = project_version(root)
    package = json.loads((root / "app" / "package.json").read_text(encoding="utf-8"))["version"]
    with (root / "app" / "src-tauri" / "Cargo.toml").open("rb") as stream:
        cargo = tomllib.load(stream)["package"]
    tauri = json.loads((root / "app" / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8"))
    with (root / "app" / "src-tauri" / "Cargo.lock").open("rb") as stream:
        lock = tomllib.load(stream)["package"]
    locked = next(item for item in lock if item["name"] == "raster-upscale-evidence-app")

    assert core == __version__ == "0.5.0"
    assert cargo["name"] == "raster-upscale-evidence-app"
    assert package == cargo["version"] == tauri["version"] == locked["version"] == "0.2.0"
    # Distinct numbers are the current policy, not a compatibility proof.
    assert package != core


def test_release_matrix_prep_quotes_the_declared_versions() -> None:
    root = Path(__file__).resolve().parents[1]
    text = (root / "docs" / "RELEASE_MATRIX_PREP_2026-09-08.md").read_text(encoding="utf-8")
    assert "`0.5.0`" in text
    assert "`0.1.0`" in text
    assert "Aucune version n’est figée" in text
    assert "200 images Lanczos **exécutées**" in text
    assert "moteur par item" in text
    assert "GitHub Actions" in text


def test_package_script_injects_the_build_identity_read_by_build_rs() -> None:
    root = Path(__file__).resolve().parents[1]
    script = (root / "scripts" / "macos" / "build-app.sh").read_text(encoding="utf-8")
    build_rs = (root / "app" / "src-tauri" / "build.rs").read_text(encoding="utf-8")
    for name in (
        "RASTER_UPSCALE_BUILD_REVISION",
        "RASTER_UPSCALE_BUILD_TREE_STATE",
        "RASTER_UPSCALE_BUILD_DATE_UTC",
    ):
        assert f'"{name}"' in build_rs
        assert f"export {name}" in script
    assert '"build_identity"' in script
    assert "grep -aqF" in script
