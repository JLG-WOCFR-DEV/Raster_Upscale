from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "G25_INSTALL_UNINSTALL_2026-09-11.md"
SCRIPT = ROOT / "scripts" / "macos" / "inspect-local-bundle.sh"
TAURI = ROOT / "app" / "src-tauri" / "tauri.conf.json"


def test_g25_pack_is_linked_and_refuses_commercial_distribution() -> None:
    text = DOC.read_text(encoding="utf-8")
    index = (ROOT / "docs" / "INDEX.md").read_text(encoding="utf-8")
    guide = (ROOT / "docs" / "GUIDE_UTILISATEUR.md").read_text(encoding="utf-8")
    assert "G25_INSTALL_UNINSTALL_2026-09-11.md" in index
    assert "G25_INSTALL_UNINSTALL_2026-09-11.md" in guide
    folded = text.casefold()
    assert "aucune publication" in folded
    assert "aucune notarisation" in folded
    assert "0 identité valide" in text
    assert "github actions" in folded
    assert "ne pas" in folded and ".raster-upscale-evidence" in text
    assert "dev.wocfr.raster-upscale-evidence" in text
    assert "553ddb2a9fcc0d025d9020e78d43062e21ef19993cd3ddee7ca4f04801afb262" in text
    identifier = json.loads(TAURI.read_text(encoding="utf-8"))["identifier"]
    assert identifier == "dev.wocfr.raster-upscale-evidence"
    assert identifier in text


def test_inspect_script_refuses_notarization_and_maps_preserved_paths() -> None:
    assert SCRIPT.is_file()
    text = SCRIPT.read_text(encoding="utf-8")
    assert "Never sign, notarize" in text or "notarize" in text
    refused = subprocess.run(
        [str(SCRIPT), "--notarize"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert refused.returncode == 2
    assert "refused" in refused.stderr.casefold()
    inspect = subprocess.run(
        [str(SCRIPT)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert inspect.returncode == 0
    combined = inspect.stdout + inspect.stderr
    assert "preserve=.raster-upscale-evidence" in combined
    assert "Application Support/dev.wocfr.raster-upscale-evidence" in combined
    assert "not a notarization" in combined.casefold() or "notaris" in combined.casefold()
