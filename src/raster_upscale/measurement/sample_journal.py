from __future__ import annotations

from datetime import datetime, timezone  # Python 3.10 worker compatibility.
from pathlib import Path
from typing import Any

from raster_upscale.measurement.schema import PerformanceSampleRecord
from raster_upscale.storage import write_json_atomic


class SampleJournal:
    """A separate, durable attempt log; never a completed performance measurement."""

    def __init__(self, path: Path, identity: dict[str, Any]) -> None:
        if path.exists():
            raise FileExistsError(f"sample journal already exists: {path}")
        self.path = path
        self.payload: dict[str, Any] = {
            "schema_version": 1,
            "document_type": "performance-sample-journal",
            "identity": identity,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),  # noqa: UP017
            "status": "running",
            "samples": [],
            "error": None,
        }
        write_json_atomic(self.path, self.payload)

    def append(self, sample: PerformanceSampleRecord, metrics: dict[str, Any]) -> None:
        self.payload["samples"].append(
            {
                "sample": sample.model_dump(mode="json"),
                "adapter_metrics": metrics,
                "recorded_at_utc": datetime.now(timezone.utc).isoformat(),  # noqa: UP017
            }
        )
        write_json_atomic(self.path, self.payload)

    def finish(self, status: str, error: BaseException | None = None) -> None:
        self.payload["status"] = status
        self.payload["error"] = (
            {"type": type(error).__name__, "message": str(error)} if error else None
        )
        write_json_atomic(self.path, self.payload)
