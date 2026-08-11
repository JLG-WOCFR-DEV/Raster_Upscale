from __future__ import annotations

import hashlib
import pickle
from pathlib import Path

import pytest
from pydantic import ValidationError

from raster_upscale.manifests.schema import ModelManifest
from raster_upscale.models.security import ModelSecurityError, assess_model_artifact
from raster_upscale.runs.orchestrator import _resolve_model_path
from raster_upscale.workers import isolation


def _manifest(
    payload: bytes,
    *,
    adapter: str = "external",
    serialization: str = "pickle",
    network_access: str = "deny",
) -> ModelManifest:
    worker = None
    if adapter == "external":
        worker = {
            "protocol_version": 1,
            "command": ["python", "-m", "fixture.worker"],
            "network_access": network_access,
        }
    return ModelManifest.model_validate(
        {
            "schema_version": 1,
            "id": "fixture-model",
            "display_name": "Fixture model",
            "family": "fixture",
            "status": "experimental",
            "adapter": adapter,
            "implementation": {"code_license": "MIT", "revision": "abc123"},
            "checkpoint": {
                "source": "fixture",
                "filename": f"model.{ 'pkl' if serialization == 'pickle' else 'safetensors'}",
                "size_bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
                "license": "TEST",
                "serialization": serialization,
            },
            "capabilities": {
                "scales": [4],
                "devices": ["cpu"],
                "dtypes": ["fp32"],
                "tiling": {},
            },
            "external_worker": worker,
        }
    )


def _safetensors_payload() -> bytes:
    header = b"{}"
    return len(header).to_bytes(8, "little") + header


def test_safetensors_is_scanned_and_preferred(tmp_path: Path) -> None:
    payload = _safetensors_payload()
    path = tmp_path / "model.safetensors"
    path.write_bytes(payload)

    assessment = assess_model_artifact(
        path,
        _manifest(payload, adapter="spandrel", serialization="safetensors"),
    )

    assert assessment.serialization == "safetensors"
    assert assessment.scan_status == "passed"
    assert assessment.integrity_status == "pinned"
    assert assessment.trust_decision == "preferred"


def test_pickle_requires_external_pinned_network_isolated_worker(tmp_path: Path) -> None:
    payload = pickle.dumps({"weights": [1, 2, 3]})
    path = tmp_path / "model.pkl"
    path.write_bytes(payload)

    assessment = assess_model_artifact(
        path,
        _manifest(payload),
        isolation_backend="fixture-isolator",
    )
    assert assessment.risk == "executable-deserialization"
    assert assessment.network_access == "denied"
    assert assessment.trust_decision == "quarantined"

    with pytest.raises(ValidationError, match="pickle checkpoints require an external"):
        _manifest(payload, adapter="spandrel")
    with pytest.raises(ValidationError, match="network_access: deny"):
        _manifest(payload, network_access="allow")
    with pytest.raises(ModelSecurityError, match="OS network-isolation"):
        assess_model_artifact(path, _manifest(payload))


def test_pickle_without_manifest_integrity_is_refused(tmp_path: Path) -> None:
    payload = pickle.dumps({"weights": []})
    path = tmp_path / "model.pkl"
    path.write_bytes(payload)
    manifest = _manifest(payload)
    assert manifest.checkpoint is not None
    unpinned = manifest.model_copy(
        update={
            "model": manifest.model.model_copy(
                update={"checkpoint": manifest.checkpoint.model_copy(update={"sha256": None})}
            )
        }
    )

    with pytest.raises(ModelSecurityError, match="requires both sha256 and size_bytes"):
        assess_model_artifact(path, unpinned, isolation_backend="fixture-isolator")


def test_legacy_in_process_pickle_is_refused_from_its_suffix(tmp_path: Path) -> None:
    payload = pickle.dumps({"weights": []})
    path = tmp_path / "legacy.pth"
    path.write_bytes(payload)
    safe_manifest = _manifest(
        _safetensors_payload(), adapter="spandrel", serialization="safetensors"
    )
    assert safe_manifest.checkpoint is not None
    unmanaged = safe_manifest.model_copy(
        update={
            "model": safe_manifest.model.model_copy(
                update={
                    "checkpoint": safe_manifest.checkpoint.model_copy(
                        update={
                            "filename": None,
                            "sha256": None,
                            "size_bytes": None,
                            "serialization": None,
                        }
                    )
                }
            )
        }
    )

    with pytest.raises(ValueError, match="refused in the application process"):
        _resolve_model_path(unmanaged, path)


def test_manifest_cannot_enable_trust_remote_code() -> None:
    payload = _safetensors_payload()
    raw = _manifest(payload, adapter="spandrel", serialization="safetensors").model_dump()
    raw["model"]["implementation"]["trust_remote_code"] = True

    with pytest.raises(ValidationError, match="trust_remote_code"):
        ModelManifest.model_validate(raw)


def test_network_isolation_wraps_or_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(isolation.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(isolation.shutil, "which", lambda executable: f"/usr/bin/{executable}")
    wrapped, backend = isolation.isolate_worker_command(
        ["python", "-m", "fixture.worker"], network_access="deny"
    )
    assert backend == "macos-sandbox-exec"
    assert wrapped[:3] == ["sandbox-exec", "-p", "(version 1)(allow default)(deny network*)"]

    monkeypatch.setattr(isolation.platform, "system", lambda: "Windows")
    with pytest.raises(RuntimeError, match="requires sandbox-exec"):
        isolation.isolate_worker_command(["python"], network_access="deny")
