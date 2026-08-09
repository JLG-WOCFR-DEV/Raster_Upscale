from __future__ import annotations

import io
import json
import tarfile
import zipfile
from pathlib import Path

import pytest

from raster_upscale.release import prepare_release, project_version, validate_release_identity


def _metadata(version: str) -> bytes:
    return f"Metadata-Version: 2.4\nName: raster-upscale\nVersion: {version}\n\n".encode()


def _fake_distributions(root: Path, version: str = "0.5.0") -> Path:
    dist = root / "dist"
    dist.mkdir()
    wheel = dist / f"raster_upscale-{version}-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr(f"raster_upscale-{version}.dist-info/METADATA", _metadata(version))
    sdist = dist / f"raster_upscale-{version}.tar.gz"
    with tarfile.open(sdist, "w:gz") as archive:
        payload = _metadata(version)
        info = tarfile.TarInfo(f"raster_upscale-{version}/PKG-INFO")
        info.size = len(payload)
        info.mtime = 0
        archive.addfile(info, io.BytesIO(payload))
    return dist


def test_release_identity_matches_both_version_sources() -> None:
    root = Path(__file__).parents[1]
    assert project_version(root) == "0.5.0"
    assert validate_release_identity(root, tag="v0.5.0") == "0.5.0"
    with pytest.raises(ValueError, match="does not match project version"):
        validate_release_identity(root, tag="v0.5.1")


def test_release_manifest_is_derived_from_exact_canonical_artifacts(tmp_path: Path) -> None:
    root = Path(__file__).parents[1]
    dist = _fake_distributions(tmp_path)
    commit = "a" * 40

    outputs = prepare_release(
        root,
        dist_directory=dist,
        tag="v0.5.0",
        commit=commit,
    )

    manifest = json.loads(outputs.manifest.read_text(encoding="utf-8"))
    assert manifest["commit"] == commit
    assert manifest["tag"] == "v0.5.0"
    assert {item["kind"] for item in manifest["artifacts"]} == {"wheel", "sdist"}
    checksums = outputs.checksums.read_text(encoding="utf-8")
    for artifact in outputs.artifacts:
        assert f"{artifact.sha256}  {artifact.filename}" in checksums
        assert artifact.sha256 in outputs.validation_report.read_text(encoding="utf-8")


def test_release_manifest_rejects_noncanonical_or_relabelled_files(tmp_path: Path) -> None:
    root = Path(__file__).parents[1]
    dist = _fake_distributions(tmp_path)
    (dist / "extra.whl").write_bytes(b"not canonical")
    with pytest.raises(ValueError, match="unexpected"):
        prepare_release(
            root,
            dist_directory=dist,
            tag="v0.5.0",
            commit="b" * 40,
        )

    (dist / "extra.whl").unlink()
    wheel = dist / "raster_upscale-0.5.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("raster_upscale-0.5.0.dist-info/METADATA", _metadata("0.5.1"))
    with pytest.raises(ValueError, match="unexpected version"):
        prepare_release(
            root,
            dist_directory=dist,
            tag="v0.5.0",
            commit="b" * 40,
        )
