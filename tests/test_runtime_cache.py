from __future__ import annotations

from pathlib import Path

from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.models.provenance import (
    AssetProvenanceRecord,
    EnvironmentProvenanceRecord,
    ReproducibilityRecord,
)
from raster_upscale.runs.runtime import resolve_result_runtime
from raster_upscale.runs.runtime_cache import (
    RuntimeCacheStatus,
    create_session_cache_directory,
    remove_session_cache_directory,
    resolve_runtime_cache_identity,
)


def _runtime_payload(manifest, *, provider: str, device: str, dtype: str) -> dict:
    return {
        "runtime_id": manifest.runtime.id,
        "framework": manifest.runtime.framework,
        "execution": manifest.runtime.execution.value,
        "provider": provider,
        "device": device,
        "dtype": dtype,
        "conversion": manifest.runtime.conversion.model_dump(mode="json"),
        "cache": manifest.runtime.cache.model_dump(mode="json"),
    }


def _provenance(*, external: bool = False, cuda: bool = False) -> ReproducibilityRecord:
    details = {
        "os": "Darwin" if not cuda else "Linux",
        "os_release": "26.0" if not cuda else "6.8",
        "machine": "arm64" if not cuda else "x86_64",
        "packages": {"torch": "2.9.0", "spandrel": "0.4.1"},
    }
    if cuda:
        details["runtime"] = {
            "cuda": "13.0",
            "driver": "590.1",
            "device": "Fixture RTX",
        }
    environment = EnvironmentProvenanceRecord(sha256="e" * 64, details=details)
    return ReproducibilityRecord(
        assets=[
            AssetProvenanceRecord(
                id="checkpoint",
                role="checkpoint",
                source="fixture",
                revision="v1",
                sha256="a" * 64,
                immutable=True,
                verified=True,
            )
        ],
        environment=None if external else environment,
        worker_environment=environment if external else None,
    )


def test_memory_cache_key_is_stable_and_parameter_sensitive() -> None:
    manifest = ManifestRepository().get("realplksr-spandrel")
    runtime = resolve_result_runtime(
        manifest,
        {
            "runtime_resolution": _runtime_payload(
                manifest,
                provider="torch-cpu",
                device="cpu",
                dtype="fp32",
            )
        },
        requested_device="cpu",
        requested_dtype="fp32",
    )
    first = resolve_runtime_cache_identity(
        manifest=manifest,
        runtime=runtime,
        provenance=_provenance(),
        parameters={"tile_size": 256, "tile_overlap": 16},
        model_path_sha256="a" * 64,
    )
    same = resolve_runtime_cache_identity(
        manifest=manifest,
        runtime=runtime,
        provenance=_provenance(),
        parameters={"tile_overlap": 16, "tile_size": 256},
        model_path_sha256="a" * 64,
    )
    changed = resolve_runtime_cache_identity(
        manifest=manifest,
        runtime=runtime,
        provenance=_provenance(),
        parameters={"tile_size": 128, "tile_overlap": 16},
        model_path_sha256="a" * 64,
    )

    assert first.status is RuntimeCacheStatus.VERIFIED
    assert first.isolation == "loaded-session-instance"
    assert first.key_sha256 == same.key_sha256
    assert first.key_sha256 != changed.key_sha256


def test_global_filesystem_cache_is_never_assumed_compatible() -> None:
    manifest = ManifestRepository().get("osediff")
    runtime = resolve_result_runtime(
        manifest,
        {
            "runtime_resolution": _runtime_payload(
                manifest,
                provider="torch-cuda",
                device="cuda",
                dtype="fp16",
            )
        },
        requested_device="cuda",
        requested_dtype="fp16",
    )
    identity = resolve_runtime_cache_identity(
        manifest=manifest,
        runtime=runtime,
        provenance=_provenance(external=True, cuda=True),
        parameters={},
        model_path_sha256="a" * 64,
    )

    assert identity.status is RuntimeCacheStatus.UNVERIFIED
    assert identity.isolation == "global-reuse-refused"
    assert "not managed" in identity.reasons[0]


def test_hybrid_session_cache_directory_is_scoped_and_removed() -> None:
    manifest = ManifestRepository().get("mflux-seedvr2-3b")
    directory = create_session_cache_directory(manifest)

    assert directory is not None
    assert directory.is_dir()
    assert directory.name.startswith("raster-upscale-mflux-seedvr2-3b-runtime-")
    marker = directory / "marker"
    marker.write_text("fixture", encoding="utf-8")

    remove_session_cache_directory(directory)
    assert not directory.exists()

    runtime = resolve_result_runtime(
        manifest,
        {
            "runtime_resolution": _runtime_payload(
                manifest,
                provider="mlx-metal",
                device="mlx",
                dtype="fp16",
            )
        },
        requested_device="mlx",
        requested_dtype="fp16",
    )
    identity = resolve_runtime_cache_identity(
        manifest=manifest,
        runtime=runtime,
        provenance=_provenance(external=True),
        parameters={"quantize_bits": 8},
        model_path_sha256="a" * 64,
    )
    assert identity.status is RuntimeCacheStatus.UNVERIFIED
    assert identity.isolation == "isolated-session-directory-partial"
    assert "system managed" in identity.reasons[-1]


def test_session_cache_removal_rejects_unexpected_path(tmp_path: Path) -> None:
    path = tmp_path / "not-a-runtime-cache"
    path.mkdir()

    try:
        remove_session_cache_directory(path)
    except ValueError as exc:
        assert "refusing" in str(exc)
    else:  # pragma: no cover - safety assertion
        raise AssertionError("unexpected cache directory should be rejected")
    assert path.is_dir()
