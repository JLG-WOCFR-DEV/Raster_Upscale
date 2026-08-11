from __future__ import annotations

from importlib.resources import files

import yaml

from raster_upscale.backends.schema import BackendCatalog


class BackendCatalogRepository:
    def load(self) -> BackendCatalog:
        resource = files("raster_upscale.backends").joinpath("builtin-v1.yaml")
        return BackendCatalog.model_validate(yaml.safe_load(resource.read_text(encoding="utf-8")))
