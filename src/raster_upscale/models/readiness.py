from __future__ import annotations

import json
import os
import shutil
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from raster_upscale.adapters.base import ModelAdapter, RuntimeContext
from raster_upscale.image.io import sha256_file
from raster_upscale.manifests.schema import (
    ArtifactSpec,
    ModelAssetRole,
    ModelManifest,
)
from raster_upscale.models.cache import ModelAssetStore


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DeclaredAssetState(StrEnum):
    VERIFIED = "verified"
    INSTALLED_UNVERIFIED = "installed-unverified"
    MISSING = "missing"
    UNPINNED = "unpinned"
    EXTERNAL = "external"
    CORRUPT = "corrupt"


class LicenseStatus(StrEnum):
    RESOLVED = "resolved"
    REVIEW_REQUIRED = "review-required"
    UNKNOWN = "unknown"


class ModelCondition(StrEnum):
    INSTALLED = "installed"
    VERIFIED = "verified"
    RUNTIME_READY = "runtime-ready"
    MISSING_ASSETS = "missing-assets"
    LICENSE_UNRESOLVED = "licence-unresolved"
    RUNTIME_UNAVAILABLE = "runtime-unavailable"


class AssetReadiness(StrictModel):
    id: str
    role: ModelAssetRole
    required: bool
    state: DeclaredAssetState
    source: str
    revision: str | None = None
    sha256: str | None = None
    filename: str | None = None
    path: str | None = None
    size_bytes: int | None = Field(default=None, ge=0)
    installed_size_bytes: int | None = Field(default=None, ge=0)
    serialization: str | None = None
    trust: Literal["preferred", "isolated-only", "review-required", "unknown"]
    license: str
    license_url: str | None = None
    license_status: LicenseStatus
    redistributable: bool | None = None
    commercial_use: bool | None = None
    verification_basis: str | None = None
    reason: str | None = None


class LicenseReadiness(StrictModel):
    code: list[dict[str, Any]] = Field(default_factory=list)
    weights: list[dict[str, Any]] = Field(default_factory=list)
    base_models: list[dict[str, Any]] = Field(default_factory=list)
    vae: list[dict[str, Any]] = Field(default_factory=list)
    tokenizer: list[dict[str, Any]] = Field(default_factory=list)
    data: list[dict[str, Any]] = Field(default_factory=list)
    other: list[dict[str, Any]] = Field(default_factory=list)


class StorageReadiness(StrictModel):
    cache_root: str
    cache_size_bytes: int = Field(ge=0)
    free_space_bytes: int = Field(ge=0)
    required_download_bytes: int | None = Field(default=None, ge=0)
    fits_available_space: bool | None = None


class ModelReadiness(StrictModel):
    schema_version: Literal[1] = 1
    model_id: str
    conditions: list[ModelCondition]
    installed: bool
    verified: bool
    runtime_ready: bool
    runtime_available: bool
    runtime_detail: str
    license_resolved: bool
    assets: list[AssetReadiness]
    licenses: LicenseReadiness
    storage: StorageReadiness


def inspect_model_readiness(
    manifest: ModelManifest,
    *,
    store: ModelAssetStore,
    adapter: ModelAdapter,
    runtime: RuntimeContext,
    verify_hash: bool = False,
    storage_totals: tuple[int, int] | None = None,
) -> ModelReadiness:
    available, runtime_detail = adapter.availability(manifest, runtime)
    assets = [
        _inspect_asset(
            manifest,
            store,
            asset_id=asset_id,
            role=role,
            artifact=artifact,
            verify_hash=verify_hash,
        )
        for asset_id, role, artifact in _declared_assets(manifest)
    ]
    required = [asset for asset in assets if asset.required]
    installed = all(
        asset.state in {DeclaredAssetState.VERIFIED, DeclaredAssetState.EXTERNAL}
        for asset in required
    )
    verified = all(asset.state is DeclaredAssetState.VERIFIED for asset in required)
    if not required:
        installed = verified = True
    license_resolved = all(
        asset.license_status is LicenseStatus.RESOLVED for asset in required
    )
    runtime_ready = available and verified and license_resolved
    conditions: list[ModelCondition] = []
    if installed:
        conditions.append(ModelCondition.INSTALLED)
    if verified:
        conditions.append(ModelCondition.VERIFIED)
    if runtime_ready:
        conditions.append(ModelCondition.RUNTIME_READY)
    if any(
        asset.state
        in {
            DeclaredAssetState.MISSING,
            DeclaredAssetState.UNPINNED,
            DeclaredAssetState.INSTALLED_UNVERIFIED,
            DeclaredAssetState.CORRUPT,
        }
        for asset in required
    ):
        conditions.append(ModelCondition.MISSING_ASSETS)
    if not license_resolved:
        conditions.append(ModelCondition.LICENSE_UNRESOLVED)
    if not available:
        conditions.append(ModelCondition.RUNTIME_UNAVAILABLE)

    required_sizes = [
        asset.size_bytes
        for asset in required
        if asset.state in {DeclaredAssetState.MISSING, DeclaredAssetState.UNPINNED}
    ]
    required_download_bytes = (
        sum(size for size in required_sizes if size is not None)
        if required_sizes and all(size is not None for size in required_sizes)
        else (0 if not required_sizes else None)
    )
    cache_size, free_space = storage_totals or inspect_model_storage(store)
    storage = StorageReadiness(
        cache_root=str(store.root),
        cache_size_bytes=cache_size,
        free_space_bytes=free_space,
        required_download_bytes=required_download_bytes,
        fits_available_space=(
            required_download_bytes <= free_space
            if required_download_bytes is not None
            else None
        ),
    )
    return ModelReadiness(
        model_id=manifest.id,
        conditions=conditions,
        installed=installed,
        verified=verified,
        runtime_ready=runtime_ready,
        runtime_available=available,
        runtime_detail=runtime_detail,
        license_resolved=license_resolved,
        assets=assets,
        licenses=_licenses(manifest, assets),
        storage=storage,
    )


def inspect_model_storage(store: ModelAssetStore) -> tuple[int, int]:
    return _tree_size(store.root), _free_space(store.root)


def _declared_assets(
    manifest: ModelManifest,
) -> list[tuple[str, ModelAssetRole, ArtifactSpec]]:
    if manifest.assets:
        return [(asset.id, asset.role, asset) for asset in manifest.assets]
    declared: list[tuple[str, ModelAssetRole, ArtifactSpec]] = []
    if manifest.checkpoint is not None:
        declared.append(("checkpoint", ModelAssetRole.CHECKPOINT, manifest.checkpoint))
    declared.extend(
        (f"base-model-{index}", ModelAssetRole.BASE_MODEL, artifact)
        for index, artifact in enumerate(manifest.base_models, start=1)
    )
    return declared


def _inspect_asset(
    manifest: ModelManifest,
    store: ModelAssetStore,
    *,
    asset_id: str,
    role: ModelAssetRole,
    artifact: ArtifactSpec,
    verify_hash: bool,
) -> AssetReadiness:
    license_status = _license_status(artifact)
    trust = _trust(artifact)
    path: Path | None = None
    actual_size: int | None = None
    basis: str | None = None
    reason: str | None = None
    if not artifact.filename or not artifact.sha256:
        state = (
            DeclaredAssetState.EXTERNAL
            if not artifact.required
            else DeclaredAssetState.UNPINNED
        )
        reason = "asset is externally managed" if not artifact.required else (
            "required asset lacks filename or SHA-256"
        )
    elif Path(artifact.filename).name != artifact.filename:
        state = DeclaredAssetState.CORRUPT
        reason = "manifest filename is unsafe"
    else:
        path = store.root / manifest.id / artifact.filename
        try:
            is_file = path.is_file()
        except OSError:
            is_file = None
            state = DeclaredAssetState.INSTALLED_UNVERIFIED
            reason = "asset store is not readable"
        if is_file is False:
            state = DeclaredAssetState.MISSING
        elif is_file is True:
            try:
                actual_size = path.stat().st_size
            except OSError:
                state = DeclaredAssetState.INSTALLED_UNVERIFIED
                reason = "installed asset metadata is not readable"
            if actual_size is not None and (
                artifact.size_bytes is not None and actual_size != artifact.size_bytes
            ):
                state = DeclaredAssetState.CORRUPT
                reason = "installed size does not match the manifest"
            elif actual_size is not None and verify_hash:
                try:
                    matches_hash = sha256_file(path) == artifact.sha256.lower()
                except OSError:
                    state = DeclaredAssetState.INSTALLED_UNVERIFIED
                    reason = "installed asset content is not readable"
                else:
                    if matches_hash:
                        state = DeclaredAssetState.VERIFIED
                        basis = "full-sha256"
                    else:
                        state = DeclaredAssetState.CORRUPT
                        reason = "installed SHA-256 does not match the manifest"
            elif actual_size is not None and _receipt_matches(path, artifact):
                state = DeclaredAssetState.VERIFIED
                basis = "receipt+size+mtime_ns"
            elif actual_size is not None:
                state = DeclaredAssetState.INSTALLED_UNVERIFIED
                reason = "run models verify to refresh the integrity receipt"
    return AssetReadiness(
        id=asset_id,
        role=role,
        required=artifact.required,
        state=state,
        source=artifact.source,
        revision=artifact.revision,
        sha256=artifact.sha256,
        filename=artifact.filename,
        path=str(path) if path is not None else None,
        size_bytes=artifact.size_bytes,
        installed_size_bytes=actual_size,
        serialization=artifact.serialization,
        trust=trust,
        license=artifact.license,
        license_url=artifact.license_url,
        license_status=license_status,
        redistributable=artifact.redistributable,
        commercial_use=artifact.commercial_use,
        verification_basis=basis,
        reason=reason,
    )


def _receipt_matches(path: Path, artifact: ArtifactSpec) -> bool:
    receipt_path = path.with_suffix(path.suffix + ".receipt.json")
    try:
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        stat = path.stat()
    except (OSError, ValueError, TypeError):
        return False
    return (
        receipt.get("sha256") == artifact.sha256
        and receipt.get("size_bytes") == stat.st_size
        and receipt.get("file_mtime_ns") == stat.st_mtime_ns
    )


def _license_status(artifact: ArtifactSpec) -> LicenseStatus:
    lowered = artifact.license.strip().lower()
    if not lowered or lowered in {"unknown", "unresolved"}:
        return LicenseStatus.UNKNOWN
    if "review-required" in lowered or artifact.commercial_use is None:
        return LicenseStatus.REVIEW_REQUIRED
    return LicenseStatus.RESOLVED


def _trust(artifact: ArtifactSpec) -> Literal[
    "preferred", "isolated-only", "review-required", "unknown"
]:
    if artifact.serialization == "safetensors":
        return "preferred"
    if artifact.serialization == "pickle":
        return "isolated-only"
    if artifact.serialization in {"directory", "other"}:
        return "review-required"
    return "unknown"


def _licenses(
    manifest: ModelManifest,
    assets: list[AssetReadiness],
) -> LicenseReadiness:
    grouped: dict[str, list[dict[str, Any]]] = {
        "code": [
            {
                "id": "implementation-code",
                "license": manifest.implementation.code_license,
                "repository": manifest.implementation.repository,
                "revision": manifest.implementation.revision,
                "status": "resolved",
            }
        ],
        "weights": [],
        "base_models": [],
        "vae": [],
        "tokenizer": [],
        "data": [],
        "other": [],
    }
    mapping = {
        ModelAssetRole.CHECKPOINT: "weights",
        ModelAssetRole.BASE_MODEL: "base_models",
        ModelAssetRole.VAE: "vae",
        ModelAssetRole.TOKENIZER: "tokenizer",
        ModelAssetRole.OTHER: "other",
    }
    for asset in assets:
        bucket = mapping.get(asset.role, "other")
        grouped[bucket].append(
            {
                "id": asset.id,
                "license": asset.license,
                "license_url": asset.license_url,
                "status": asset.license_status.value,
                "redistributable": asset.redistributable,
                "commercial_use": asset.commercial_use,
            }
        )
    return LicenseReadiness.model_validate(grouped)


def _free_space(path: Path) -> int:
    candidate = path
    while candidate != candidate.parent:
        try:
            if candidate.exists():
                break
        except OSError:
            pass
        candidate = candidate.parent
    try:
        return shutil.disk_usage(candidate).free
    except OSError:
        return 0


def _tree_size(root: Path) -> int:
    try:
        is_directory = root.is_dir()
    except OSError:
        return 0
    if not is_directory:
        return 0
    total = 0
    for directory, names, filenames in os.walk(root, followlinks=False):
        base = Path(directory)
        names[:] = [name for name in names if not (base / name).is_symlink()]
        for filename in filenames:
            path = base / filename
            if not path.is_symlink():
                try:
                    total += path.stat().st_size
                except OSError:
                    continue
    return total
