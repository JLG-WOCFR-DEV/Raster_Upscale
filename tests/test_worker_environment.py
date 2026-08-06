from pathlib import Path

from raster_upscale.adapters.base import RuntimeContext
from raster_upscale.adapters.external import ExternalProcessAdapter
from raster_upscale.manifests.repository import ManifestRepository


def test_pisasr_availability_explains_missing_isolated_python(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.delenv("RASTER_UPSCALE_PISASR_PYTHON", raising=False)
    manifest = ManifestRepository().get("pisasr")
    available, reason = ExternalProcessAdapter().availability(
        manifest,
        RuntimeContext(device="cuda", dtype="fp16", run_directory=tmp_path),
    )
    assert available is False
    assert "RASTER_UPSCALE_PISASR_PYTHON" in reason
