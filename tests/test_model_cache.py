import hashlib
import io
import json
import ssl
import time
import urllib.request
from pathlib import Path

import pytest

from raster_upscale.manifests.repository import ManifestRepository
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


def _multi_asset_manifest(payload: bytes) -> ModelManifest:
    original = ManifestRepository().get("mflux-seedvr2-3b")
    assets = [
        asset.model_copy(
            update={
                "source": f"https://example.invalid/{asset.id}.safetensors",
                "filename": f"{asset.id}.safetensors",
                "size_bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
                "license": "TEST-LICENCE",
            }
        )
        for asset in original.assets
    ]
    return original.model_copy(
        update={"model": original.model.model_copy(update={"assets": assets})}
    )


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
    assert receipt["file_mtime_ns"] == installed.stat().st_mtime_ns

    refreshed = store.verify(manifest)
    assert refreshed.state is AssetState.VALID
    refreshed_receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert refreshed_receipt["acquisition"] == "verification"


def test_model_cache_manages_complete_multi_asset_directories(tmp_path: Path) -> None:
    payload = _safetensors_payload()
    manifest = _multi_asset_manifest(payload)
    source = tmp_path / "asset.safetensors"
    source.write_bytes(payload)
    store = ModelAssetStore(tmp_path / "cache")

    with pytest.raises(ModelAssetError, match="Required assets.*not verified"):
        store.require_asset_directory(manifest)
    with pytest.raises(LicenseAcceptanceError):
        store.install_asset(
            manifest,
            manifest.assets[0].id,
            source,
            accepted_license=None,
        )

    installed = [
        store.install_asset(
            manifest,
            asset.id,
            source,
            accepted_license="TEST-LICENCE",
        )
        for asset in manifest.assets
    ]

    assert store.require_asset_directory(manifest) == store.root / manifest.id
    assert all(status.state is AssetState.VALID for status in store.verify_assets(manifest))
    for asset, path in zip(manifest.assets, installed, strict=True):
        receipt = json.loads(
            path.with_suffix(path.suffix + ".receipt.json").read_text(encoding="utf-8")
        )
        assert receipt["asset_id"] == asset.id
        assert receipt["security"]["expected_sha256"] == asset.sha256
        assert receipt["security"]["expected_size_bytes"] == asset.size_bytes

    installed[1].write_bytes(b"corrupt")
    with pytest.raises(ModelAssetError, match=manifest.assets[1].id):
        store.require_asset_directory(manifest)

    assert store.remove(manifest) is True
    assert all(not path.exists() for path in installed)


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


def test_fetch_resumes_matching_partial_download_with_range_and_if_range(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = _safetensors_payload()
    manifest = _manifest(payload)
    store = ModelAssetStore(tmp_path / "cache")
    requests: list[urllib.request.Request] = []

    class Response(io.BytesIO):
        def __init__(
            self,
            body: bytes,
            *,
            status: int,
            headers: dict[str, str],
        ) -> None:
            super().__init__(body)
            self.status = status
            self.headers = headers

        def __enter__(self):
            return self

        def __exit__(self, *_args: object) -> None:
            self.close()

    responses = iter(
        [
            Response(
                payload[:5],
                status=200,
                headers={"Content-Length": str(len(payload)), "ETag": '"fixture"'},
            ),
            Response(
                payload[5:],
                status=206,
                headers={
                    "Content-Length": str(len(payload) - 5),
                    "Content-Range": f"bytes 5-{len(payload) - 1}/{len(payload)}",
                    "ETag": '"fixture"',
                },
            ),
        ]
    )

    def fake_urlopen(request: urllib.request.Request, *, timeout: int, context):
        assert timeout == 60
        assert context.check_hostname is True
        assert context.verify_mode == ssl.CERT_REQUIRED
        requests.append(request)
        return next(responses)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(ModelAssetError, match="kept for the next fetch"):
        store.fetch(
            manifest,
            accepted_license="TEST-LICENCE",
        )

    partial = store.path_for(manifest).with_suffix(".safetensors.part")
    assert partial.read_bytes() == payload[:5]
    assert partial.with_suffix(".part.json").is_file()

    installed = store.fetch(
        manifest,
        accepted_license="TEST-LICENCE",
    )

    assert installed.read_bytes() == payload
    assert requests[0].get_header("Range") is None
    assert requests[1].get_header("Range") == "bytes=5-"
    assert requests[1].get_header("If-range") == '"fixture"'
    assert not partial.exists()
    assert not partial.with_suffix(".part.json").exists()


def test_fetch_asset_resumes_and_publishes_verified_multi_asset(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = _safetensors_payload()
    manifest = _multi_asset_manifest(payload)
    asset = manifest.assets[0]
    store = ModelAssetStore(tmp_path / "cache")
    requests: list[urllib.request.Request] = []
    progress: list[tuple[int, int | None]] = []

    class Response(io.BytesIO):
        def __init__(
            self,
            body: bytes,
            *,
            status: int,
            headers: dict[str, str],
        ) -> None:
            super().__init__(body)
            self.status = status
            self.headers = headers

        def geturl(self) -> str:
            return asset.source

        def __enter__(self):
            return self

        def __exit__(self, *_args: object) -> None:
            self.close()

    responses = iter(
        [
            Response(
                payload[:5],
                status=200,
                headers={"Content-Length": str(len(payload)), "ETag": '"asset"'},
            ),
            Response(
                payload[5:],
                status=206,
                headers={
                    "Content-Length": str(len(payload) - 5),
                    "Content-Range": f"bytes 5-{len(payload) - 1}/{len(payload)}",
                    "ETag": '"asset"',
                },
            ),
        ]
    )

    def fake_urlopen(request: urllib.request.Request, *, timeout: int, context):
        assert timeout == 60
        assert context.check_hostname is True
        assert context.verify_mode == ssl.CERT_REQUIRED
        requests.append(request)
        return next(responses)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(ModelAssetError, match="kept for the next fetch"):
        store.fetch_asset(
            manifest,
            asset.id,
            accepted_license="TEST-LICENCE",
        )

    installed = store.fetch_asset(
        manifest,
        asset.id,
        accepted_license="TEST-LICENCE",
        progress=lambda current, total: progress.append((current, total)),
    )

    assert installed == store.path_for_asset(manifest, asset.id)
    assert installed.read_bytes() == payload
    assert requests[1].get_header("Range") == "bytes=5-"
    assert requests[1].get_header("If-range") == '"asset"'
    assert progress[0] == (5, len(payload))
    receipt = json.loads(
        installed.with_suffix(installed.suffix + ".receipt.json").read_text(encoding="utf-8")
    )
    assert receipt["asset_id"] == asset.id
    assert receipt["acquisition"] == "download"


def test_hugging_face_asset_url_is_pinned_to_revision_and_filename() -> None:
    manifest = ManifestRepository().get("mflux-seedvr2-3b")
    asset = manifest.assets[0]

    assert ModelAssetStore.download_url_for_artifact(asset) == (
        "https://huggingface.co/numz/SeedVR2_comfyUI/resolve/"
        "09ced71023636e9bc8cdf9cdecfb2625d1e691e8/"
        "seedvr2_ema_3b_fp16.safetensors?download=true"
    )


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


def test_external_asset_directory_accepts_verified_files_and_symlinks(tmp_path: Path) -> None:
    payload = _safetensors_payload()
    manifest = _multi_asset_manifest(payload)
    store = ModelAssetStore(tmp_path / "cache")
    missing = tmp_path / "empty"
    missing.mkdir()
    with pytest.raises(ModelAssetError, match="not verified"):
        store.verify_external_asset_directory(manifest, missing)

    blobs = tmp_path / "blobs"
    blobs.mkdir()
    blob = blobs / "payload.safetensors"
    blob.write_bytes(payload)
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    for asset in manifest.assets:
        assert asset.filename is not None
        (snapshot / asset.filename).symlink_to(blob)

    assert store.verify_external_asset_directory(manifest, snapshot) == snapshot.resolve()
