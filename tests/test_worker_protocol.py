from __future__ import annotations

import os
from pathlib import Path

from raster_upscale.workers.protocol import (
    WorkerResponse,
    WorkerStatus,
    read_response,
    write_response,
)


def test_write_response_publishes_with_atomic_replace(
    tmp_path: Path,
    monkeypatch,
) -> None:
    destination = tmp_path / "worker" / "response.json"
    real_replace = os.replace
    observed: list[tuple[Path, Path]] = []

    def observe_replace(source, target) -> None:
        source_path = Path(source)
        target_path = Path(target)
        assert source_path.parent == destination.parent
        assert source_path != destination
        assert source_path.is_file()
        assert not destination.exists()
        observed.append((source_path, target_path))
        real_replace(source, target)

    monkeypatch.setattr("raster_upscale.workers.protocol.os.replace", observe_replace)

    write_response(
        destination,
        WorkerResponse(
            protocol_version=2,
            request_id="atomic-1",
            status=WorkerStatus.FAILED,
        ),
    )

    assert observed
    assert observed[0][1] == destination
    assert read_response(destination).request_id == "atomic-1"
    assert list(destination.parent.glob("*.tmp")) == []
