from __future__ import annotations

from upscale_lab.adapters.base import ModelAdapter
from upscale_lab.adapters.external import ExternalProcessAdapter
from upscale_lab.adapters.lanczos import LanczosAdapter
from upscale_lab.adapters.spandrel import SpandrelAdapter
from upscale_lab.manifests.schema import AdapterKind


class AdapterRegistry:
    def __init__(self) -> None:
        self._adapters: dict[AdapterKind, ModelAdapter] = {
            AdapterKind.LANCZOS: LanczosAdapter(),
            AdapterKind.SPANDREL: SpandrelAdapter(),
            AdapterKind.EXTERNAL: ExternalProcessAdapter(),
        }

    def get(self, kind: AdapterKind) -> ModelAdapter:
        return self._adapters[kind]
