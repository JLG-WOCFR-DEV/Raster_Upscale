from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from raster_upscale.benchmark.schema import BenchmarkSessionRecord
from raster_upscale.bundles.schema import EvidenceBundleManifest
from raster_upscale.runs.schema import RunRecord

_SCHEMA_BASE = "https://raster-upscale.local/schemas"


def exported_json_schemas() -> dict[str, dict[str, Any]]:
    models = {
        "run-record-v2.schema.json": RunRecord,
        "benchmark-session-v2.schema.json": BenchmarkSessionRecord,
        "evidence-bundle-v2.schema.json": EvidenceBundleManifest,
    }
    schemas: dict[str, dict[str, Any]] = {}
    for filename, model in models.items():
        schema = model.model_json_schema()
        schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
        schema["$id"] = f"{_SCHEMA_BASE}/{filename}"
        schemas[filename] = schema
    return schemas


def write_json_schemas(destination: Path) -> list[Path]:
    destination.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for filename, schema in exported_json_schemas().items():
        path = destination / filename
        path.write_text(
            json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        written.append(path)
    return written
