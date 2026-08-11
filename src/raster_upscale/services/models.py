from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from raster_upscale.adapters.base import RuntimeContext
from raster_upscale.adapters.registry import AdapterRegistry
from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.manifests.schema import ModelManifest
from raster_upscale.models.cache import ModelAssetStore
from raster_upscale.models.readiness import (
    ModelReadiness,
    inspect_model_readiness,
    inspect_model_storage,
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ModelCatalogEntry(StrictModel):
    id: str
    status: str
    adapter: str
    model_contract: dict[str, Any]
    runtime_contract: dict[str, Any]
    asset_state: str
    asset_path: str | None
    runtime_available: bool
    runtime_detail: str
    readiness: ModelReadiness

    @property
    def asset_label(self) -> str:
        if not self.readiness.assets:
            return "none"
        if self.readiness.verified:
            return "verified"
        if self.readiness.installed:
            return "installed"
        return ",".join(
            dict.fromkeys(item.state.value for item in self.readiness.assets if item.required)
        )

    @property
    def runtime_label(self) -> str:
        if self.readiness.runtime_ready:
            return "ready"
        return ",".join(condition.value for condition in self.readiness.conditions)


class ModelCatalogSnapshot(StrictModel):
    models: list[ModelCatalogEntry]
    count: int
    cache: str


class ModelDetails(StrictModel):
    model: ModelManifest
    readiness: ModelReadiness


class ModelCatalogService:
    def __init__(
        self,
        cache_dir: Path | None = None,
        *,
        run_directory: Path | None = None,
        repository: ManifestRepository | None = None,
        adapters: AdapterRegistry | None = None,
    ) -> None:
        self.repository = repository or ManifestRepository()
        self.adapters = adapters or AdapterRegistry()
        self.store = ModelAssetStore(cache_dir)
        self.runtime = RuntimeContext(
            device="auto",
            dtype="auto",
            run_directory=(run_directory or Path.cwd()).resolve(),
        )

    def list(self) -> ModelCatalogSnapshot:
        storage_totals = inspect_model_storage(self.store)
        entries = [
            self._entry(manifest, storage_totals=storage_totals)
            for _, manifest in sorted(self.repository.all().items())
        ]
        return ModelCatalogSnapshot(
            models=entries,
            count=len(entries),
            cache=str(self.store.root),
        )

    def show(self, model_id: str) -> ModelDetails:
        manifest = self.repository.get(model_id)
        return ModelDetails(
            model=manifest,
            readiness=inspect_model_readiness(
                manifest,
                store=self.store,
                adapter=self.adapters.get(manifest.adapter),
                runtime=self.runtime,
            ),
        )

    def validate(self) -> int:
        return len(self.repository.all(refresh=True))

    def _entry(
        self,
        manifest: ModelManifest,
        *,
        storage_totals: tuple[int, int],
    ) -> ModelCatalogEntry:
        readiness = inspect_model_readiness(
            manifest,
            store=self.store,
            adapter=self.adapters.get(manifest.adapter),
            runtime=self.runtime,
            storage_totals=storage_totals,
        )
        asset = self.store.inspect(manifest, verify_hash=False)
        return ModelCatalogEntry(
            id=manifest.id,
            status=manifest.status.value,
            adapter=manifest.adapter.value,
            model_contract={
                "family": manifest.model.family,
                "domains": [domain.value for domain in manifest.model.domains],
                "native_scales": manifest.model.native_scales,
                "arbitrary_target_size": manifest.model.arbitrary_target_size,
                "channels": manifest.model.channels.model_dump(mode="json"),
                "tiling": manifest.model.tiling.model_dump(mode="json"),
                "controls": sorted(manifest.model.controls),
            },
            runtime_contract=manifest.runtime.model_dump(mode="json"),
            asset_state=asset.state.value,
            asset_path=str(asset.path) if asset.path else None,
            runtime_available=readiness.runtime_available,
            runtime_detail=readiness.runtime_detail,
            readiness=readiness,
        )
