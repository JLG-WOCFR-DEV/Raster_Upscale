from __future__ import annotations

import hashlib
import re
import tarfile
import tomllib
import zipfile
from dataclasses import dataclass
from email.parser import BytesParser
from pathlib import Path
from typing import Literal

from raster_upscale.storage import write_json_atomic, write_text_atomic

_VERSION_RE = re.compile(r'^__version__\s*=\s*["\']([^"\']+)["\']\s*$', re.MULTILINE)
_COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")


@dataclass(frozen=True)
class ReleaseArtifact:
    filename: str
    kind: Literal["wheel", "sdist"]
    sha256: str
    size_bytes: int


@dataclass(frozen=True)
class ReleaseOutputs:
    checksums: Path
    manifest: Path
    validation_report: Path
    artifacts: tuple[ReleaseArtifact, ...]


def project_version(project_root: Path) -> str:
    root = project_root.resolve()
    with (root / "pyproject.toml").open("rb") as stream:
        pyproject_version = str(tomllib.load(stream)["project"]["version"])
    init_text = (root / "src" / "raster_upscale" / "__init__.py").read_text(
        encoding="utf-8"
    )
    match = _VERSION_RE.search(init_text)
    if match is None:
        raise ValueError("could not resolve __version__ from raster_upscale/__init__.py")
    package_version = match.group(1)
    if package_version != pyproject_version:
        raise ValueError(
            f"version mismatch: pyproject={pyproject_version}, package={package_version}"
        )
    return pyproject_version


def validate_release_identity(project_root: Path, *, tag: str) -> str:
    version = project_version(project_root)
    expected_tag = f"v{version}"
    if tag != expected_tag:
        raise ValueError(f"release tag {tag!r} does not match project version {expected_tag!r}")
    return version


def prepare_release(
    project_root: Path,
    *,
    dist_directory: Path,
    tag: str,
    commit: str,
) -> ReleaseOutputs:
    version = validate_release_identity(project_root, tag=tag)
    if not _COMMIT_RE.fullmatch(commit):
        raise ValueError("release commit must be a full lowercase 40-character Git SHA")

    dist = dist_directory.resolve()
    expected = {
        f"raster_upscale-{version}-py3-none-any.whl": "wheel",
        f"raster_upscale-{version}.tar.gz": "sdist",
    }
    actual = {
        path.name: path
        for path in dist.iterdir()
        if path.is_file() and path.name not in _generated_names()
    }
    if set(actual) != set(expected):
        missing = sorted(set(expected) - set(actual))
        unexpected = sorted(set(actual) - set(expected))
        raise ValueError(
            f"distribution set is not canonical; missing={missing}, unexpected={unexpected}"
        )

    artifacts: list[ReleaseArtifact] = []
    for filename, kind in sorted(expected.items()):
        path = actual[filename]
        if kind == "wheel":
            _validate_wheel(path, version=version)
        else:
            _validate_sdist(path, version=version)
        artifacts.append(
            ReleaseArtifact(
                filename=filename,
                kind=kind,
                sha256=_sha256_file(path),
                size_bytes=path.stat().st_size,
            )
        )

    checksums_path = dist / "SHA256SUMS"
    manifest_path = dist / "release-manifest.json"
    report_path = dist / "release-validation.md"
    checksums = "".join(
        f"{artifact.sha256}  {artifact.filename}\n" for artifact in artifacts
    )
    write_text_atomic(checksums_path, checksums)
    manifest = {
        "schema_version": 1,
        "project": "raster-upscale",
        "version": version,
        "tag": tag,
        "commit": commit,
        "artifacts": [artifact.__dict__ for artifact in artifacts],
    }
    write_json_atomic(manifest_path, manifest)
    write_text_atomic(
        report_path,
        _validation_report(version=version, tag=tag, commit=commit, artifacts=artifacts),
    )
    return ReleaseOutputs(
        checksums=checksums_path,
        manifest=manifest_path,
        validation_report=report_path,
        artifacts=tuple(artifacts),
    )


def _validate_wheel(path: Path, *, version: str) -> None:
    metadata_name = f"raster_upscale-{version}.dist-info/METADATA"
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if metadata_name not in names:
            raise ValueError(f"wheel is missing canonical metadata: {metadata_name}")
        metadata = BytesParser().parsebytes(archive.read(metadata_name))
    _validate_metadata(metadata, version=version, artifact=path.name)


def _validate_sdist(path: Path, *, version: str) -> None:
    metadata_name = f"raster_upscale-{version}/PKG-INFO"
    with tarfile.open(path, mode="r:gz") as archive:
        member = archive.getmember(metadata_name)
        stream = archive.extractfile(member)
        if stream is None:
            raise ValueError(f"sdist metadata is not a regular file: {metadata_name}")
        metadata = BytesParser().parsebytes(stream.read())
    _validate_metadata(metadata, version=version, artifact=path.name)


def _validate_metadata(metadata, *, version: str, artifact: str) -> None:
    if metadata.get("Name") != "raster-upscale":
        raise ValueError(f"{artifact} has unexpected project name {metadata.get('Name')!r}")
    if metadata.get("Version") != version:
        raise ValueError(f"{artifact} has unexpected version {metadata.get('Version')!r}")


def _validation_report(
    *, version: str, tag: str, commit: str, artifacts: list[ReleaseArtifact]
) -> str:
    rows = "\n".join(
        f"| `{item.filename}` | {item.size_bytes} | `{item.sha256}` |"
        for item in artifacts
    )
    return f"""# Release validation {version}

This record was generated from the exact distribution files attached to `{tag}`.

- Commit: `{commit}`
- Tag/version identity: verified (`{tag}` = `{version}`)
- Artifact set: one universal wheel and one source distribution
- Installation smoke: performed by scripts/release-local.sh outside the source tree
- Publication policy: local artifact generation only; no remote publication was performed

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
{rows}
"""


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _generated_names() -> frozenset[str]:
    return frozenset({"SHA256SUMS", "release-manifest.json", "release-validation.md"})
