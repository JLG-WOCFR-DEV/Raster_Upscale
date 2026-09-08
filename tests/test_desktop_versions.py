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
    assert package == cargo["version"] == tauri["version"] == locked["version"] == "0.1.0"
    # Distinct numbers are the current policy, not a compatibility proof.
    assert package != core
