import hashlib
import io
import json
import time
from pathlib import Path

import pytest

from raster_upscale.manifests.schema import ModelManifest
from raster_upscale.models.cache import (
    AssetState,
    LicenseAcceptanceError,
    ModelAssetError,
    ModelAssetStore,
)


def _manifest(payload: bytes) -> ModelManifest:
    return ModelManifest.model_validate(
        {
            "schema_version": 1,
            "id": "fixture-model",
            "display_name": "Fixture model",
            "family": "fixture",
            "status": "experimental",
            "adapter": "spandrel",
            "implementation": {
                "repository": None,
                "revision": "test",
                "code_license": "MIT",
                "python": ">=3.11",
            },
            "checkpoint": {
                "source": "https://example.invalid/model.safetensors",
                "filename": "model.safetensors",
                "size_bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
                "license": "TEST-LICENCE",
                "redistributable": False,
                "commercial_use": False,
            },
            "capabilities": {
                "scales": [4],
                "arbitrary_target_size": True,
                "devices": ["cpu"],
                "dtypes": ["fp32"],
                "deterministic_seed": True,
                "alpha": "unsupported",
                "tiling": {},
            },
            "parameters": {},
        }
    )


def _safetensors_payload() -> bytes:
    header = b"{}"
    return len(header).to_bytes(8, "little") + header


def test_model_cache_installs_and_verifies_pinned_file(tmp_path: Path) -> None:
    payload = _safetensors_payload()
    manifest = _manifest(payload)
    source = tmp_path / "downloaded.safetensors"
    source.write_bytes(payload)
    store = ModelAssetStore(tmp_path / "cache")

    with pytest.raises(LicenseAcceptanceError):
        store.install(manifest, source, accepted_license=None)

    installed = store.install(
        manifest,
        source,
        accepted_license="TEST-LICENCE",
    )
    status = store.inspect(manifest)

    assert status.state is AssetState.VALID
    assert status.path == installed
    assert status.actual_sha256 == manifest.checkpoint.sha256
    assert store.require(manifest) == installed
    receipt_path = installed.with_suffix(installed.suffix + ".receipt.json")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert receipt["security"]["trust_decision"] == "preferred"
    assert receipt["security"]["scanner"] == "safetensors-header-v1"


def test_model_cache_rejects_hash_mismatch(tmp_path: Path) -> None:
    manifest = _manifest(b"expected")
    source = tmp_path / "wrong.safetensors"
    source.write_bytes(b"not expected")
    store = ModelAssetStore(tmp_path / "cache")

    with pytest.raises(ModelAssetError, match="size mismatch|SHA-256 mismatch"):
        store.install(
            manifest,
            source,
            accepted_license="TEST-LICENCE",
        )

    assert store.inspect(manifest).state is AssetState.MISSING


def test_copy_download_aborts_when_exceeding_declared_size(tmp_path: Path) -> None:
    destination = tmp_path / "too-large.part"
    source = io.BytesIO(b"0123456789abcdef")

    with pytest.raises(ModelAssetError, match="exceeded declared size"):
        ModelAssetStore._copy_download(
            source,
            destination,
            total=8,
            max_bytes=8,
            progress=None,
        )
    assert destination.is_file()
    assert destination.stat().st_size <= 8


def test_copy_download_rejects_short_payload(tmp_path: Path) -> None:
    destination = tmp_path / "too-short.part"
    source = io.BytesIO(b"short")

    with pytest.raises(ModelAssetError, match="Download size mismatch"):
        ModelAssetStore._copy_download(
            source,
            destination,
            total=10,
            max_bytes=10,
            progress=None,
        )


def test_copy_download_caps_payload_when_declared_size_is_unknown(tmp_path: Path) -> None:
    destination = tmp_path / "unknown-size.part"
    source = io.BytesIO(b"0123456789abcdef")

    with pytest.raises(ModelAssetError, match="download limit"):
        ModelAssetStore._copy_download(
            source,
            destination,
            total=None,
            max_bytes=None,
            hard_max_bytes=8,
            progress=None,
        )

    assert destination.stat().st_size <= 8


def test_stale_lock_is_cleared_for_dead_pid(tmp_path: Path) -> None:
    store = ModelAssetStore(tmp_path / "cache")
    destination = tmp_path / "cache" / "fixture-model" / "model.safetensors"
    destination.parent.mkdir(parents=True)
    lock_path = destination.with_suffix(destination.suffix + ".lock")
    lock_path.write_text("pid=999999 time=1.0\n", encoding="utf-8")
    # Use a PID that is extremely unlikely to exist.
    assert store._clear_stale_lock(lock_path) is True
    assert not lock_path.exists()

    lock_path.write_text(f"pid={__import__('os').getpid()} time={time.time()}\n", encoding="utf-8")
    assert store._clear_stale_lock(lock_path) is False
    assert lock_path.exists()
