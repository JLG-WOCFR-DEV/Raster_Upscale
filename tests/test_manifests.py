from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.manifests.schema import AdapterKind, ModelStatus


def test_all_builtin_manifests_validate() -> None:
    manifests = ManifestRepository().all(refresh=True)
    assert {
        "lanczos",
        "realplksr-spandrel",
        "osediff",
        "pisasr",
        "mflux-seedvr2-3b",
        "worker-reference",
    } <= set(manifests)
    assert manifests["lanczos"].status is ModelStatus.READY
    assert manifests["lanczos"].adapter is AdapterKind.LANCZOS
    assert manifests["pisasr"].parameters["lambda_pix"].default == 1.0
    assert manifests["pisasr"].external_worker is not None
    assert manifests["pisasr"].checkpoint is not None
    assert manifests["pisasr"].checkpoint.serialization == "pickle"
    assert manifests["pisasr"].external_worker.network_access == "deny"
    assert {
        "RASTER_UPSCALE_PISASR_REPO",
        "RASTER_UPSCALE_PISASR_SD21",
    } <= set(manifests["pisasr"].external_worker.environment_passthrough)
    assert (
        "RASTER_UPSCALE_PISASR_CHECKPOINT"
        not in manifests["pisasr"].external_worker.environment_passthrough
    )
    assert manifests["mflux-seedvr2-3b"].external_worker is not None
    assert "RASTER_UPSCALE_MFLUX_MODEL_PATH" in (
        manifests["mflux-seedvr2-3b"].external_worker.environment_passthrough
    )
    assert manifests["realplksr-nomos-webphoto-4x"].checkpoint is not None
    assert (
        manifests["realplksr-nomos-webphoto-4x"].checkpoint.serialization
        == "safetensors"
    )
