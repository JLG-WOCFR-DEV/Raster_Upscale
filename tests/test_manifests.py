from upscale_lab.manifests.repository import ManifestRepository
from upscale_lab.manifests.schema import AdapterKind, ModelStatus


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
