from pathlib import Path

from upscale_lab.adapters.base import RuntimeContext
from upscale_lab.adapters.external import ExternalProcessAdapter
from upscale_lab.manifests.repository import ManifestRepository


def test_pisasr_availability_explains_missing_isolated_python(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.delenv("UPSCALE_LAB_PISASR_PYTHON", raising=False)
    manifest = ManifestRepository().get("pisasr")
    available, reason = ExternalProcessAdapter().availability(
        manifest,
        RuntimeContext(device="cuda", dtype="fp16", run_directory=tmp_path),
    )
    assert available is False
    assert "UPSCALE_LAB_PISASR_PYTHON" in reason
