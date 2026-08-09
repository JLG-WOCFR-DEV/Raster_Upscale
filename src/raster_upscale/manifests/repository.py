from __future__ import annotations

from collections.abc import Iterable
from importlib import resources
from pathlib import Path

import yaml

from raster_upscale.manifests.schema import ModelManifest


class ManifestError(RuntimeError):
    """Raised when a built-in or user manifest is invalid."""


class ManifestRepository:
    def __init__(self, extra_directories: Iterable[Path] = ()) -> None:
        self._extra_directories = tuple(extra_directories)
        self._cache: dict[str, ModelManifest] | None = None

    def all(self, *, refresh: bool = False) -> dict[str, ModelManifest]:
        if self._cache is not None and not refresh:
            return dict(self._cache)

        manifests: dict[str, ModelManifest] = {}
        builtin = resources.files("raster_upscale.manifests.builtin")
        for entry in builtin.iterdir():
            if entry.name.endswith((".yaml", ".yml")):
                raw = yaml.safe_load(entry.read_text(encoding="utf-8"))
                manifest = self._parse(raw, entry.name)
                manifests[manifest.id] = manifest

        for directory in self._extra_directories:
            if not directory.exists():
                continue
            for path in sorted((*directory.glob("*.yaml"), *directory.glob("*.yml"))):
                raw = yaml.safe_load(path.read_text(encoding="utf-8"))
                manifest = self._parse(raw, str(path))
                manifests[manifest.id] = manifest

        self._cache = manifests
        return dict(manifests)

    def get(self, model_id: str) -> ModelManifest:
        try:
            return self.all()[model_id]
        except KeyError as exc:
            available = ", ".join(sorted(self.all()))
            raise ManifestError(f"Unknown model '{model_id}'. Available: {available}") from exc

    @staticmethod
    def _parse(raw: object, source: str) -> ModelManifest:
        try:
            return ModelManifest.model_validate(raw)
        except Exception as exc:  # Pydantic provides the detailed nested error.
            raise ManifestError(f"Invalid manifest {source}: {exc}") from exc
