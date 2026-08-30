from __future__ import annotations

import hashlib
import importlib.metadata
from pathlib import Path
from unittest.mock import patch

import pytest

from raster_upscale.conflicts import ConflictPolicy
from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.manifests.schema import ModelManifest
from raster_upscale.models.cache import AssetState, ModelAssetStore
from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent
from raster_upscale.services import diagnostics
from raster_upscale.services.models import ModelAssetService, ModelCatalogService
from raster_upscale.services.recipes import RecipeService


class _FixedManifestRepository(ManifestRepository):
    def __init__(self, manifest: ModelManifest) -> None:
        self.manifest = manifest

    def get(self, model_id: str) -> ModelManifest:
        assert model_id == self.manifest.id
        return self.manifest


def test_diagnostics_service_has_stable_shape_without_optional_packages(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        diagnostics.importlib.metadata,
        "version",
        lambda package: (_ for _ in ()).throw(importlib.metadata.PackageNotFoundError(package)),
    )
    monkeypatch.setattr(diagnostics.importlib.util, "find_spec", lambda package: None)
    monkeypatch.setattr(diagnostics, "default_model_cache", lambda: tmp_path / "models")
    monkeypatch.setattr(
        diagnostics,
        "probe_judge_readiness",
        lambda: {"ready_count": 0, "total": 0, "judges": {}},
    )

    report = diagnostics.inspect_environment()
    payload = report.model_dump(mode="json")

    assert set(payload["packages"]) == set(diagnostics._PACKAGES)
    assert payload["accelerators"] == {
        "cuda_available": False,
        "cuda_device_count": 0,
        "cuda_devices": [],
        "mps_available": False,
        "mlx_available": False,
    }
    assert payload["source_identity"]["source_identity_sha256"]
    assert [receipt["backend_family"] for receipt in payload["hardware_receipts"]] == [
        "cpu"
    ]
    assert payload["hardware_receipts"][0]["scope"] == "inventory"
    assert payload["hardware_receipt_errors"] == []
    assert payload["model_cache"] == str(tmp_path / "models")


def test_model_catalog_service_is_cli_independent(tmp_path: Path) -> None:
    service = ModelCatalogService(tmp_path / "cache", run_directory=tmp_path)

    snapshot = service.list()
    details = service.show("lanczos")

    assert snapshot.count == len(snapshot.models)
    assert [entry.id for entry in snapshot.models] == sorted(entry.id for entry in snapshot.models)
    lanczos = next(entry for entry in snapshot.models if entry.id == "lanczos")
    assert lanczos.asset_label == "none"
    assert lanczos.runtime_label == "ready"
    assert details.model.id == "lanczos"
    assert details.readiness.runtime_ready is True
    assert service.validate() == snapshot.count


def test_model_catalog_reports_an_inaccessible_asset_store(tmp_path: Path) -> None:
    service = ModelCatalogService(tmp_path / "cache", run_directory=tmp_path)

    with patch.object(service.store, "inspect", side_effect=PermissionError("denied")):
        snapshot = service.list()

    managed = next(
        entry for entry in snapshot.models if entry.id == "realplksr-nomos-webphoto-4x"
    )
    assert managed.asset_state == "unavailable"
    assert managed.readiness.installed is False


def test_model_asset_service_owns_mutations_without_cli(tmp_path: Path) -> None:
    payload = len(b"{}").to_bytes(8, "little") + b"{}"
    original = ManifestRepository().get("osediff")
    checkpoint = original.checkpoint.model_copy(
        update={
            "source": "https://example.invalid/model.safetensors",
            "filename": "model.safetensors",
            "size_bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "license": "TEST-LICENCE",
        }
    )
    manifest = original.model_copy(
        update={"model": original.model.model_copy(update={"checkpoint": checkpoint})}
    )
    repository = _FixedManifestRepository(manifest)
    source = tmp_path / "source.safetensors"
    source.write_bytes(payload)
    store = ModelAssetStore(tmp_path / "cache")
    service = ModelAssetService(repository=repository, store=store)

    context = service.fetch_context(manifest.id)
    installed = service.install(
        manifest.id,
        source,
        accepted_license="TEST-LICENCE",
    )
    verification = service.verify(manifest.id)

    assert context.source == checkpoint.source
    assert context.cache == store.root
    assert installed.status.state is AssetState.VALID
    assert installed.path == service.verified_path(manifest.id)
    assert verification.valid is True
    assert verification.statuses[0].asset_id == "checkpoint"
    assert verification.statuses[0].actual_sha256 == checkpoint.sha256

    removal = service.remove(manifest.id)
    assert removal.path == store.root / manifest.id
    assert removal.removed is True
    assert service.remove(manifest.id).removed is False


def test_recipe_service_owns_conflicts_and_canonical_validation(tmp_path: Path) -> None:
    destination = tmp_path / "archive.json"
    service = RecipeService()

    dry_run = service.export(
        model_id="lanczos",
        intent=UpscaleIntent.FAITHFUL,
        domain=RecipeDomain.ARCHIVE,
        parameters={},
        output=destination,
        on_conflict=ConflictPolicy.FAIL,
        dry_run=True,
    )
    assert dry_run.dry_run is True
    assert not destination.exists()

    exported = service.export(
        model_id="lanczos",
        intent=UpscaleIntent.FAITHFUL,
        domain=RecipeDomain.ARCHIVE,
        parameters={},
        output=destination,
        on_conflict=ConflictPolicy.FAIL,
    )
    skipped = service.export(
        model_id="lanczos",
        intent=UpscaleIntent.FAITHFUL,
        domain=RecipeDomain.ARCHIVE,
        parameters={},
        output=destination,
        on_conflict=ConflictPolicy.SKIP,
    )
    validated = service.validate(destination)

    assert exported.path == destination.resolve()
    assert exported.recipe.recipe_hash == validated.recipe_hash
    assert skipped.skipped is True
    assert validated.domain is RecipeDomain.ARCHIVE
