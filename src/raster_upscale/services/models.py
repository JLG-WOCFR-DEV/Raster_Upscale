from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from raster_upscale.adapters.base import RuntimeContext
from raster_upscale.adapters.registry import AdapterRegistry
from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.manifests.schema import ModelManifest
from raster_upscale.models.admission import (
    ModelAdmissionReport,
    evaluate_model_admission,
    load_admission_assessment,
)
from raster_upscale.models.cache import (
    AssetState,
    AssetStatus,
    ModelAssetError,
    ModelAssetStore,
    ProgressCallback,
)
from raster_upscale.models.readiness import (
    ModelReadiness,
    inspect_model_readiness,
    inspect_model_storage,
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ModelCatalogEntry(StrictModel):
    id: str
    display_name: str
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


class ModelFetchContext(StrictModel):
    model_id: str
    source: str
    cache: Path


class ModelAssetFetchContext(StrictModel):
    model_id: str
    asset_id: str
    source: str
    cache: Path
    size_bytes: int | None
    license: str


class ManagedAssetStatus(StrictModel):
    model_id: str
    asset_id: str | None = None
    state: AssetState
    path: Path | None
    expected_sha256: str | None
    actual_sha256: str | None
    expected_size_bytes: int | None
    actual_size_bytes: int | None
    reason: str | None

    @classmethod
    def from_status(
        cls,
        status: AssetStatus,
        *,
        asset_id: str | None = None,
    ) -> ManagedAssetStatus:
        return cls(
            model_id=status.model_id,
            asset_id=asset_id,
            state=status.state,
            path=status.path,
            expected_sha256=status.expected_sha256,
            actual_sha256=status.actual_sha256,
            expected_size_bytes=status.expected_size_bytes,
            actual_size_bytes=status.actual_size_bytes,
            reason=status.reason,
        )


class ModelMutationResult(StrictModel):
    path: Path
    status: ManagedAssetStatus


class ModelVerificationResult(StrictModel):
    statuses: list[ManagedAssetStatus]

    @property
    def valid(self) -> bool:
        return bool(self.statuses) and all(
            status.state is AssetState.VALID for status in self.statuses
        )


class ModelRemovalResult(StrictModel):
    path: Path
    removed: bool


class ModelAdmissionService:
    def __init__(self, repository: ManifestRepository | None = None) -> None:
        self.repository = repository or ManifestRepository()

    def evaluate(self, model_id: str, assessment_path: Path) -> ModelAdmissionReport:
        manifest = self.repository.get(model_id)
        assessment, assessment_sha256 = load_admission_assessment(assessment_path)
        return evaluate_model_admission(
            manifest,
            assessment,
            assessment_sha256=assessment_sha256,
        )

    def publish(
        self,
        report: ModelAdmissionReport,
        destination: Path,
        *,
        overwrite: bool,
    ) -> Path:
        from raster_upscale.storage import write_json_atomic

        expanded = destination.expanduser()
        if expanded.is_symlink():
            raise ValueError(f"admission report cannot be a symbolic link: {expanded}")
        resolved = expanded.resolve()
        if resolved.exists() and not overwrite:
            raise ValueError(f"admission report already exists: {resolved}")
        write_json_atomic(resolved, report.model_dump(mode="json"))
        return resolved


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
        try:
            asset = self.store.inspect(manifest, verify_hash=False)
        except OSError:
            asset_state = "unavailable"
            try:
                asset_path = str(self.store.path_for(manifest))
            except ModelAssetError:
                asset_path = None
        else:
            asset_state = asset.state.value
            asset_path = str(asset.path) if asset.path else None
        return ModelCatalogEntry(
            id=manifest.id,
            display_name=manifest.display_name,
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
            asset_state=asset_state,
            asset_path=asset_path,
            runtime_available=readiness.runtime_available,
            runtime_detail=readiness.runtime_detail,
            readiness=readiness,
        )


class ModelAssetService:
    """Manage pinned model assets without coupling operations to a UI adapter."""

    def __init__(
        self,
        cache_dir: Path | None = None,
        *,
        repository: ManifestRepository | None = None,
        store: ModelAssetStore | None = None,
    ) -> None:
        self.repository = repository or ManifestRepository()
        self.store = store or ModelAssetStore(cache_dir)

    def fetch_context(self, model_id: str) -> ModelFetchContext:
        manifest = self.repository.get(model_id)
        return ModelFetchContext(
            model_id=manifest.id,
            source=manifest.checkpoint.source if manifest.checkpoint else "unmanaged",
            cache=self.store.root,
        )

    def fetch(
        self,
        model_id: str,
        *,
        accepted_license: str | None,
        force: bool = False,
        resume: bool = True,
    ) -> ModelMutationResult:
        manifest = self.repository.get(model_id)
        path = self.store.fetch(
            manifest,
            accepted_license=accepted_license,
            force=force,
            resume=resume,
        )
        return ModelMutationResult(
            path=path,
            status=ManagedAssetStatus.from_status(
                self.store.inspect(manifest),
                asset_id="checkpoint",
            ),
        )

    def fetch_asset_context(
        self,
        model_id: str,
        asset_id: str,
    ) -> ModelAssetFetchContext:
        manifest = self.repository.get(model_id)
        asset = self.store.asset(manifest, asset_id)
        return ModelAssetFetchContext(
            model_id=manifest.id,
            asset_id=asset.id,
            source=self.store.download_url_for_artifact(asset),
            cache=self.store.root,
            size_bytes=asset.size_bytes,
            license=asset.license,
        )

    def fetch_asset(
        self,
        model_id: str,
        asset_id: str,
        *,
        accepted_license: str | None,
        force: bool = False,
        resume: bool = True,
        progress: ProgressCallback | None = None,
    ) -> ModelMutationResult:
        manifest = self.repository.get(model_id)
        path = self.store.fetch_asset(
            manifest,
            asset_id,
            accepted_license=accepted_license,
            force=force,
            resume=resume,
            progress=progress,
        )
        return ModelMutationResult(
            path=path,
            status=ManagedAssetStatus.from_status(
                self.store.inspect_asset(manifest, asset_id),
                asset_id=asset_id,
            ),
        )

    def install(
        self,
        model_id: str,
        source_file: Path,
        *,
        accepted_license: str | None,
        force: bool = False,
    ) -> ModelMutationResult:
        manifest = self.repository.get(model_id)
        path = self.store.install(
            manifest,
            source_file,
            accepted_license=accepted_license,
            force=force,
        )
        return ModelMutationResult(
            path=path,
            status=ManagedAssetStatus.from_status(
                self.store.inspect(manifest),
                asset_id="checkpoint",
            ),
        )

    def install_asset(
        self,
        model_id: str,
        asset_id: str,
        source_file: Path,
        *,
        accepted_license: str | None,
        force: bool = False,
    ) -> ModelMutationResult:
        manifest = self.repository.get(model_id)
        path = self.store.install_asset(
            manifest,
            asset_id,
            source_file,
            accepted_license=accepted_license,
            force=force,
        )
        return ModelMutationResult(
            path=path,
            status=ManagedAssetStatus.from_status(
                self.store.inspect_asset(manifest, asset_id),
                asset_id=asset_id,
            ),
        )

    def verify(self, model_id: str) -> ModelVerificationResult:
        manifest = self.repository.get(model_id)
        if manifest.assets:
            assets = self.store.managed_assets(manifest)
            statuses = self.store.verify_assets(manifest)
            return ModelVerificationResult(
                statuses=[
                    ManagedAssetStatus.from_status(status, asset_id=asset.id)
                    for asset, status in zip(assets, statuses, strict=True)
                ]
            )
        return ModelVerificationResult(
            statuses=[
                ManagedAssetStatus.from_status(
                    self.store.verify(manifest),
                    asset_id="checkpoint" if manifest.checkpoint else None,
                )
            ]
        )

    def verified_path(self, model_id: str) -> Path:
        manifest = self.repository.get(model_id)
        if manifest.assets:
            return self.store.require_asset_directory(manifest)
        return self.store.require(manifest)

    def remove(self, model_id: str) -> ModelRemovalResult:
        manifest = self.repository.get(model_id)
        path = self.store.root / manifest.id
        return ModelRemovalResult(
            path=path,
            removed=self.store.remove(manifest),
        )
