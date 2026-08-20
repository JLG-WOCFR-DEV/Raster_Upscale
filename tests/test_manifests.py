import pytest
from pydantic import ValidationError

from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.manifests.schema import (
    AdapterKind,
    ModelManifest,
    ModelStatus,
    RuntimeContractStatus,
)


def test_all_builtin_manifests_validate() -> None:
    manifests = ManifestRepository().all(refresh=True)
    assert {
        "lanczos",
        "realplksr-spandrel",
        "osediff",
        "vosr",
        "aurasr-v2",
        "pisasr",
        "mflux-seedvr2-3b",
        "mflux-seedvr2-7b",
        "worker-reference",
        "realesrgan-x4plus-control",
    } <= set(manifests)
    assert manifests["lanczos"].status is ModelStatus.READY
    assert manifests["vosr"].status is ModelStatus.PLANNED
    assert manifests["aurasr-v2"].status is ModelStatus.PLANNED
    assert manifests["lanczos"].adapter is AdapterKind.LANCZOS
    assert all(manifest.schema_version == 2 for manifest in manifests.values())
    assert all(
        manifest.runtime.contract_status is RuntimeContractStatus.DECLARED
        for manifest in manifests.values()
    )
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
    assert manifests["mflux-seedvr2-7b"].status is ModelStatus.EXPERIMENTAL
    assert manifests["mflux-seedvr2-7b"].external_worker is not None
    assert manifests["mflux-seedvr2-7b"].parameters["quantize_bits"].default == 8
    assert "RASTER_UPSCALE_MFLUX_MODEL_PATH" in (
        manifests["mflux-seedvr2-3b"].external_worker.environment_passthrough
    )
    assert manifests["realplksr-nomos-webphoto-4x"].checkpoint is not None
    assert (
        manifests["realplksr-nomos-webphoto-4x"].checkpoint.serialization
        == "safetensors"
    )
    managed_realplksr = manifests["realplksr-nomos-webphoto-4x"]
    cuda_provider = next(
        provider for provider in managed_realplksr.runtime.providers if provider.device == "cuda"
    )
    assert "bf16" in cuda_provider.dtypes
    assert "fp16" not in cuda_provider.dtypes
    realesrgan = manifests["realesrgan-x4plus-control"]
    assert realesrgan.checkpoint is not None
    assert realesrgan.checkpoint.serialization == "safetensors"
    assert realesrgan.checkpoint.revision == "d1679e8f2d87472deb367f6f2914afe114a4ccb2"
    assert (
        realesrgan.checkpoint.sha256
        == "37f9a931c215f040aa6d50f711f2cb115f713c46df1d0d6469a8bd7bfe9a60bb"
    )
    assert realesrgan.checkpoint.commercial_use is None
    realesrgan_cuda = next(
        provider for provider in realesrgan.runtime.providers if provider.device == "cuda"
    )
    assert realesrgan_cuda.dtypes == ["fp16", "fp32"]


def test_legacy_manifest_migrates_without_claiming_verified_runtime() -> None:
    manifest = ModelManifest.model_validate(
        {
            "schema_version": 1,
            "id": "legacy-fixture",
            "display_name": "Legacy fixture",
            "family": "fixture",
            "status": "experimental",
            "adapter": "lanczos",
            "implementation": {"code_license": "MIT"},
            "capabilities": {"devices": ["cpu"], "dtypes": ["uint8"]},
        }
    )

    assert manifest.schema_version == 2
    assert manifest.runtime.contract_status is RuntimeContractStatus.LEGACY_UNVERIFIED
    assert manifest.runtime.providers[0].device == "cpu"


def test_future_and_invalid_manifest_versions_fail_closed() -> None:
    for version in (True, "2", 3):
        with pytest.raises(ValidationError, match="schema_version"):
            ModelManifest.model_validate({"schema_version": version})
