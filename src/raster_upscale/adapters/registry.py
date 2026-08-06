from __future__ import annotations

from raster_upscale.adapters.base import ModelAdapter
from raster_upscale.adapters.external import ExternalProcessAdapter
from raster_upscale.adapters.lanczos import LanczosAdapter
from raster_upscale.adapters.spandrel import SpandrelAdapter
from raster_upscale.manifests.schema import AdapterKind


class AdapterRegistry:
    def __init__(self) -> None:
        self._adapters: dict[AdapterKind, ModelAdapter] = {
            AdapterKind.LANCZOS: LanczosAdapter(),
            AdapterKind.SPANDREL: SpandrelAdapter(),
            AdapterKind.EXTERNAL: ExternalProcessAdapter(),
        }

    def get(self, kind: AdapterKind) -> ModelAdapter:
        return self._adapters[kind]
