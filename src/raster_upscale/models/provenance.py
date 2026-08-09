from __future__ import annotations

import hashlib
import importlib.metadata
import json
import platform
import re
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from raster_upscale.manifests.schema import (
    AdapterKind,
    ArtifactSpec,
    ModelAssetRole,
    ModelAssetSpec,
    ModelManifest,
)

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_COMMIT_RE = re.compile(r"^[0-9a-f]{40,64}$", re.IGNORECASE)
_VERSION_RE = re.compile(r"^(?:v|[a-z0-9_.-]+-)?\d+\.\d+(?:\.\d+)?(?:[a-z0-9_.+-]*)$", re.I)
_IGNORED_PARTS = frozenset({".git", "__pycache__", ".mypy_cache", ".pytest_cache"})


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AssetProvenanceRecord(StrictModel):
    id: str
    role: ModelAssetRole
    source: str
    revision: str | None = None
    resolved_path: str | None = None
    digest_kind: Literal["file", "tree"] | None = None
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    declared_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    size_bytes: int | None = Field(default=None, ge=0)
    immutable: bool = False
    verified: bool = False


class EnvironmentProvenanceRecord(StrictModel):
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    details: dict[str, Any]


class ReproducibilityRecord(StrictModel):
    reasons: list[str] = Field(default_factory=list)
    assets: list[AssetProvenanceRecord] = Field(default_factory=list)
    environment: EnvironmentProvenanceRecord | None = None
    worker_environment: EnvironmentProvenanceRecord | None = None


def unqualified_reproducibility(reason: str) -> ReproducibilityRecord:
    return ReproducibilityRecord(reasons=[reason])


def fingerprint_environment(
    *, packages: tuple[str, ...] = (), extra: dict[str, Any] | None = None
) -> EnvironmentProvenanceRecord:
    versions: dict[str, str | None] = {}
    for name in packages:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    details: dict[str, Any] = {
        "os": platform.system(),
        "os_release": platform.release(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "executable": str(Path(sys.executable).resolve()),
        "packages": versions,
    }
    if extra:
        details["runtime"] = extra
    return EnvironmentProvenanceRecord(
        sha256=_canonical_sha256(details),
        details=details,
    )


def fingerprint_path(
    path: Path,
    *,
    asset_id: str,
    role: ModelAssetRole,
    source: str,
    revision: str | None = None,
) -> dict[str, Any]:
    resolved = path.expanduser().resolve(strict=True)
    if resolved.is_file():
        digest, size = _hash_file(resolved)
        kind = "file"
    elif resolved.is_dir():
        digest, size = _hash_tree(resolved)
        kind = "tree"
    else:
        raise ValueError(f"provenance path is not a regular file or directory: {resolved}")
    return {
        "id": asset_id,
        "role": role.value,
        "source": source,
        "revision": revision,
        "resolved_path": str(resolved),
        "digest_kind": kind,
        "sha256": digest,
        "size_bytes": size,
    }


def runtime_provenance_payload(
    *,
    assets: list[dict[str, Any]],
    packages: tuple[str, ...],
    extra_environment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    environment = fingerprint_environment(packages=packages, extra=extra_environment)
    return {
        "assets": assets,
        "environment": environment.model_dump(mode="json"),
    }


def build_reproducibility_record(
    *,
    manifest: ModelManifest,
    parent_environment: dict[str, Any],
    model_path: Path | None,
    model_path_sha256: str | None,
    loaded_model: Any,
) -> ReproducibilityRecord:
    runtime = _runtime_payload(loaded_model)
    runtime_assets = list(runtime.get("assets") or [])
    worker_environment = _parse_environment(runtime.get("environment"))
    environment = EnvironmentProvenanceRecord(
        sha256=_canonical_sha256(parent_environment),
        details=parent_environment,
    )

    if manifest.adapter is not AdapterKind.EXTERNAL:
        runtime_assets.append(_core_code_asset(manifest))
    if model_path is not None and model_path_sha256:
        runtime_assets.append(
            {
                "id": "checkpoint",
                "role": ModelAssetRole.CHECKPOINT.value,
                "source": manifest.checkpoint.source if manifest.checkpoint else "user-supplied",
                "revision": manifest.checkpoint.revision if manifest.checkpoint else None,
                "resolved_path": str(model_path.resolve()),
                "digest_kind": "file",
                "sha256": model_path_sha256,
                "size_bytes": model_path.stat().st_size,
            }
        )

    declarations = _asset_declarations(manifest)
    records: list[AssetProvenanceRecord] = []
    reasons: list[str] = []
    if runtime_error := runtime.get("error"):
        reasons.append(f"worker provenance collection failed: {runtime_error}")

    code_runtime = _find_runtime_asset(
        runtime_assets,
        asset_id="implementation-code",
        role=ModelAssetRole.CODE,
    )
    code_declared = ModelAssetSpec(
        id="implementation-code",
        role=ModelAssetRole.CODE,
        source=manifest.implementation.repository or "raster-upscale-package",
        revision=manifest.implementation.revision,
        license=manifest.implementation.code_license,
        required=True,
    )
    records.append(_resolve_declaration(code_declared, code_runtime, reasons))

    for declaration in declarations:
        runtime_asset = _find_runtime_asset(
            runtime_assets,
            asset_id=declaration.id,
            role=declaration.role,
        )
        records.append(_resolve_declaration(declaration, runtime_asset, reasons))

    if manifest.adapter is AdapterKind.EXTERNAL and worker_environment is None:
        reasons.append("external worker environment fingerprint is missing")

    return ReproducibilityRecord(
        reasons=_deduplicate(reasons),
        assets=records,
        environment=environment,
        worker_environment=worker_environment,
    )


def _asset_declarations(manifest: ModelManifest) -> list[ModelAssetSpec]:
    if manifest.assets:
        return list(manifest.assets)
    assets: list[ModelAssetSpec] = []
    if manifest.checkpoint is not None:
        assets.append(
            _legacy_asset("checkpoint", ModelAssetRole.CHECKPOINT, manifest.checkpoint)
        )
    assets.extend(
        _legacy_asset(f"base-model-{index}", ModelAssetRole.BASE_MODEL, artifact)
        for index, artifact in enumerate(manifest.base_models, start=1)
    )
    return assets


def _legacy_asset(asset_id: str, role: ModelAssetRole, artifact: ArtifactSpec) -> ModelAssetSpec:
    return ModelAssetSpec(
        id=asset_id,
        role=role,
        **artifact.model_dump(mode="python"),
    )


def _resolve_declaration(
    declaration: ModelAssetSpec,
    runtime: dict[str, Any] | None,
    reasons: list[str],
) -> AssetProvenanceRecord:
    actual_sha = str(runtime.get("sha256") or "") if runtime else ""
    if not _SHA256_RE.fullmatch(actual_sha):
        actual_sha = ""
    actual_revision = str(runtime.get("revision") or declaration.revision or "") if runtime else (
        declaration.revision or ""
    )
    revision_immutable = _revision_is_immutable(actual_revision)
    revision_matches = (
        declaration.revision is None
        or _normalise_revision(declaration.revision) == _normalise_revision(actual_revision)
    )
    local_hash_identity = declaration.source in {"user-supplied", "official-project-links"}
    immutable = bool(actual_sha) and revision_matches and (
        revision_immutable or local_hash_identity
    )
    declared_matches = declaration.sha256 is None or declaration.sha256 == actual_sha
    verified = bool(actual_sha) and declared_matches and revision_matches

    if declaration.required:
        if runtime is None:
            reasons.append(f"required {declaration.role.value} asset {declaration.id!r} was not resolved")
        elif not actual_sha:
            reasons.append(f"resolved asset {declaration.id!r} has no SHA-256")
        elif declaration.sha256 and not declared_matches:
            reasons.append(f"resolved asset {declaration.id!r} does not match its declared SHA-256")
        if runtime is not None and not revision_matches:
            reasons.append(
                f"resolved asset {declaration.id!r} revision does not match its declaration"
            )
        if not revision_immutable and not local_hash_identity:
            reasons.append(f"asset {declaration.id!r} has no immutable revision")
    return AssetProvenanceRecord(
        id=declaration.id,
        role=declaration.role,
        source=declaration.source,
        revision=actual_revision or None,
        resolved_path=str(runtime.get("resolved_path")) if runtime and runtime.get("resolved_path") else None,
        digest_kind=runtime.get("digest_kind") if runtime else None,
        sha256=actual_sha or None,
        declared_sha256=declaration.sha256,
        size_bytes=int(runtime["size_bytes"]) if runtime and runtime.get("size_bytes") is not None else None,
        immutable=immutable,
        verified=verified,
    )


def _find_runtime_asset(
    assets: list[dict[str, Any]], *, asset_id: str, role: ModelAssetRole
) -> dict[str, Any] | None:
    for asset in assets:
        if asset.get("id") == asset_id:
            return asset
    matches = [asset for asset in assets if asset.get("role") == role.value]
    return matches[0] if len(matches) == 1 else None


def _runtime_payload(loaded_model: Any) -> dict[str, Any]:
    ready = getattr(loaded_model, "ready_metrics", None)
    if isinstance(ready, dict) and isinstance(ready.get("runtime_provenance"), dict):
        return dict(ready["runtime_provenance"])
    return {}


def _parse_environment(value: Any) -> EnvironmentProvenanceRecord | None:
    if not isinstance(value, dict):
        return None
    try:
        return EnvironmentProvenanceRecord.model_validate(value)
    except ValueError:
        return None


@lru_cache(maxsize=16)
def _core_code_fingerprint(source: str, revision: str | None) -> dict[str, Any]:
    package_root = Path(__file__).resolve().parents[1]
    return fingerprint_path(
        package_root,
        asset_id="implementation-code",
        role=ModelAssetRole.CODE,
        source=source,
        revision=revision,
    )


def _core_code_asset(manifest: ModelManifest) -> dict[str, Any]:
    if manifest.adapter is AdapterKind.SPANDREL:
        package = __import__("spandrel")
        package_path = Path(package.__file__).resolve().parent
        try:
            revision = importlib.metadata.version("spandrel")
        except importlib.metadata.PackageNotFoundError:
            revision = None
        return fingerprint_path(
            package_path,
            asset_id="implementation-code",
            role=ModelAssetRole.CODE,
            source=manifest.implementation.repository or "spandrel-package",
            revision=revision,
        )
    try:
        package_revision = "raster-upscale-" + importlib.metadata.version("raster-upscale")
    except importlib.metadata.PackageNotFoundError:
        package_revision = None
    return _core_code_fingerprint(
        manifest.implementation.repository or "raster-upscale-package",
        package_revision,
    )


def _revision_is_immutable(value: str | None) -> bool:
    if not value:
        return False
    lowered = value.lower()
    if lowered in {"main", "master", "head", "latest"}:
        return False
    return bool(_COMMIT_RE.fullmatch(value) or _VERSION_RE.fullmatch(value))


def _normalise_revision(value: str | None) -> str:
    if not value:
        return ""
    lowered = value.lower()
    for prefix in ("raster-upscale-", "v"):
        if lowered.startswith(prefix):
            lowered = lowered[len(prefix) :]
    return lowered


def _hash_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while chunk := stream.read(8 * 1024 * 1024):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _hash_tree(root: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    total = 0
    files: list[Path] = []
    for path in root.rglob("*"):
        relative = path.relative_to(root)
        if any(part in _IGNORED_PARTS for part in relative.parts):
            continue
        if path.is_symlink() and path.resolve().is_dir():
            continue
        if path.is_file() and path.suffix not in {".pyc", ".pyo"}:
            files.append(path)
    for path in sorted(files, key=lambda item: item.relative_to(root).as_posix()):
        relative = path.relative_to(root).as_posix()
        file_digest, size = _hash_file(path.resolve())
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(str(size).encode("ascii"))
        digest.update(b"\0")
        digest.update(file_digest.encode("ascii"))
        digest.update(b"\n")
        total += size
    return digest.hexdigest(), total


def _canonical_sha256(value: Any) -> str:
    payload = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _deduplicate(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))
