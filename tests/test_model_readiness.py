from __future__ import annotations

import hashlib
import os
from pathlib import Path
from unittest.mock import patch

from raster_upscale.adapters.base import RuntimeContext
from raster_upscale.adapters.registry import AdapterRegistry
from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.models.cache import ModelAssetStore
from raster_upscale.models.readiness import (
    DeclaredAssetState,
    ModelCondition,
    inspect_model_readiness,
    inspect_model_storage,
)


def _readiness(model_id: str, tmp_path: Path):
    manifest = ManifestRepository().get(model_id)
    return inspect_model_readiness(
        manifest,
        store=ModelAssetStore(tmp_path / "cache"),
        adapter=AdapterRegistry().get(manifest.adapter),
        runtime=RuntimeContext(
            device="auto",
            dtype="auto",
            run_directory=tmp_path,
        ),
    )


def test_readiness_separates_assets_licenses_runtime_and_storage(tmp_path: Path) -> None:
    lanczos = _readiness("lanczos", tmp_path)
    assert lanczos.conditions[:2] == [
        ModelCondition.INSTALLED,
        ModelCondition.VERIFIED,
    ]
    assert lanczos.runtime_ready is True
    assert lanczos.assets == []
    assert lanczos.licenses.code[0]["license"] == "Apache-2.0"
    assert lanczos.licenses.data == []
    assert lanczos.storage.free_space_bytes > 0

    mflux = _readiness("mflux-seedvr2-3b", tmp_path)
    assert ModelCondition.MISSING_ASSETS in mflux.conditions
    assert {asset.role.value for asset in mflux.assets} == {"checkpoint", "vae"}
    assert mflux.storage.required_download_bytes == 7_284_343_622
    assert mflux.licenses.weights[0]["license"] == "Apache-2.0"
    assert mflux.licenses.vae[0]["license"] == "Apache-2.0"

    pisasr = _readiness("pisasr", tmp_path)
    assert ModelCondition.LICENSE_UNRESOLVED in pisasr.conditions
    assert pisasr.assets[0].serialization == "pickle"
    assert pisasr.assets[0].trust == "isolated-only"
    assert pisasr.licenses.base_models[0]["status"] == "review-required"

    realesrgan = _readiness("realesrgan-x4plus-control", tmp_path)
    assert ModelCondition.MISSING_ASSETS in realesrgan.conditions
    assert ModelCondition.LICENSE_UNRESOLVED in realesrgan.conditions
    assert realesrgan.storage.required_download_bytes == 66_857_836
    assert realesrgan.assets[0].trust == "preferred"
    assert realesrgan.assets[0].license_status.value == "review-required"


def test_integrity_receipt_is_invalidated_by_file_timestamp_change(
    tmp_path: Path,
) -> None:
    payload = len(b"{}").to_bytes(8, "little") + b"{}"
    original = ManifestRepository().get("realplksr-nomos-webphoto-4x")
    assert original.checkpoint is not None
    checkpoint = original.checkpoint.model_copy(
        update={
            "source": "https://example.invalid/tiny.safetensors",
            "filename": "tiny.safetensors",
            "size_bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "license": "TEST-LICENCE",
        }
    )
    manifest = original.model_copy(
        update={"model": original.model.model_copy(update={"checkpoint": checkpoint})}
    )
    source = tmp_path / "tiny.safetensors"
    source.write_bytes(payload)
    store = ModelAssetStore(tmp_path / "cache")
    installed = store.install(
        manifest,
        source,
        accepted_license="TEST-LICENCE",
    )
    runtime = RuntimeContext(device="cpu", dtype="fp32", run_directory=tmp_path)
    adapter = AdapterRegistry().get(manifest.adapter)

    fresh = inspect_model_readiness(
        manifest,
        store=store,
        adapter=adapter,
        runtime=runtime,
    )
    assert fresh.assets[0].state is DeclaredAssetState.VERIFIED
    assert fresh.assets[0].verification_basis == "receipt+size+mtime_ns"

    stat = installed.stat()
    os.utime(installed, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
    stale = inspect_model_readiness(
        manifest,
        store=store,
        adapter=adapter,
        runtime=runtime,
    )
    assert stale.assets[0].state is DeclaredAssetState.INSTALLED_UNVERIFIED

    verified = inspect_model_readiness(
        manifest,
        store=store,
        adapter=adapter,
        runtime=runtime,
        verify_hash=True,
    )
    assert verified.assets[0].state is DeclaredAssetState.VERIFIED
    assert verified.assets[0].verification_basis == "full-sha256"


def test_storage_inspection_tolerates_an_inaccessible_cache_root(tmp_path: Path) -> None:
    store = ModelAssetStore(tmp_path / "denied-cache")
    original_is_dir = Path.is_dir

    def deny_cache_root(path: Path) -> bool:
        if path == store.root:
            raise PermissionError("synthetic access denial")
        return original_is_dir(path)

    with patch.object(Path, "is_dir", deny_cache_root):
        cache_size, free_space = inspect_model_storage(store)

    assert cache_size == 0
    assert free_space >= 0


def test_readiness_reports_an_inaccessible_asset_without_crashing(tmp_path: Path) -> None:
    manifest = ManifestRepository().get("realplksr-nomos-webphoto-4x")
    store = ModelAssetStore(tmp_path / "denied-assets")
    expected_asset = store.root / manifest.id / manifest.checkpoint.filename
    original_is_file = Path.is_file

    def deny_asset(path: Path) -> bool:
        if path == expected_asset:
            raise PermissionError("synthetic access denial")
        return original_is_file(path)

    with patch.object(Path, "is_file", deny_asset):
        readiness = inspect_model_readiness(
            manifest,
            store=store,
            adapter=AdapterRegistry().get(manifest.adapter),
            runtime=RuntimeContext(device="cpu", dtype="fp32", run_directory=tmp_path),
        )

    assert readiness.assets[0].state is DeclaredAssetState.INSTALLED_UNVERIFIED
    assert readiness.assets[0].reason == "asset store is not readable"
