from __future__ import annotations

import io
import sys
import types
from pathlib import Path

import pytest
from PIL import Image, ImageCms

from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.workers import mflux_seedvr2_persistent as mflux
from raster_upscale.workers.mflux_seedvr2_persistent import (
    EXPECTED_MFLUX_VERSION,
    MFluxConfigurationError,
    MFluxSeedVR2Engine,
    _resolve_precision,
)
from raster_upscale.workers.protocol import (
    PersistentCommand,
    WorkerGeometry,
    WorkerRequest,
    encode_persistent_message,
)


class _FakeSeedVR2:
    constructor_calls: list[dict[str, object]] = []
    generation_calls: list[dict[str, object]] = []

    def __init__(self, **kwargs: object) -> None:
        self.constructor_calls.append(kwargs)

    def generate_image(self, **kwargs: object) -> Image.Image:
        self.generation_calls.append(kwargs)
        return Image.new("RGB", (61, 45), (92, 110, 137))


def _install_fake_mflux(monkeypatch: pytest.MonkeyPatch) -> types.ModuleType:
    mx = types.ModuleType("mlx.core")
    mx.float16 = "mlx.float16"
    mx.float32 = "mlx.float32"
    mx.bfloat16 = "mlx.bfloat16"
    mx.cache_limit = None
    mx.reset_count = 0
    mx.clear_count = 0

    def set_cache_limit(value: int) -> None:
        mx.cache_limit = value

    def reset_peak_memory() -> None:
        mx.reset_count += 1

    def clear_cache() -> None:
        mx.clear_count += 1

    mx.set_cache_limit = set_cache_limit
    mx.reset_peak_memory = reset_peak_memory
    mx.clear_cache = clear_cache
    mx.get_active_memory = lambda: 64 * 1024**2
    mx.get_peak_memory = lambda: 128 * 1024**2
    mx.get_cache_memory = lambda: 32 * 1024**2

    mlx = types.ModuleType("mlx")
    mlx.__path__ = []
    mlx.core = mx

    mflux = types.ModuleType("mflux")
    mflux.__path__ = []
    models = types.ModuleType("mflux.models")
    models.__path__ = []
    common = types.ModuleType("mflux.models.common")
    common.__path__ = []
    config = types.ModuleType("mflux.models.common.config")
    seedvr2 = types.ModuleType("mflux.models.seedvr2")

    class FakeModelConfig:
        @staticmethod
        def seedvr2_3b() -> str:
            return "seedvr2-3b-config"

        @staticmethod
        def seedvr2_7b() -> str:
            return "seedvr2-7b-config"

    config.ModelConfig = FakeModelConfig
    mx.model_config_class = FakeModelConfig
    seedvr2.SeedVR2 = _FakeSeedVR2

    modules = {
        "mlx": mlx,
        "mlx.core": mx,
        "mflux": mflux,
        "mflux.models": models,
        "mflux.models.common": common,
        "mflux.models.common.config": config,
        "mflux.models.seedvr2": seedvr2,
    }
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    return mx


def _load_command(
    parameters: dict[str, object] | None = None,
    *,
    dtype: str = "fp16",
) -> PersistentCommand:
    return PersistentCommand(
        event="load",
        model_id="mflux-seedvr2-3b",
        session_directory="/tmp/mflux-test-session",
        device="mlx",
        dtype=dtype,
        seed=17,
        parameters=parameters or {},
        manifest=ManifestRepository()
        .get("mflux-seedvr2-3b")
        .model_dump(mode="json"),
    )


def test_mflux_engine_persists_model_and_normalises_exact_geometry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RASTER_UPSCALE_ALLOW_NON_APPLE_MFLUX", "1")
    monkeypatch.setattr(
        "raster_upscale.workers.mflux_seedvr2_persistent.package_metadata.version",
        lambda name: EXPECTED_MFLUX_VERSION,
    )
    mx = _install_fake_mflux(monkeypatch)
    _FakeSeedVR2.constructor_calls.clear()
    _FakeSeedVR2.generation_calls.clear()

    engine = MFluxSeedVR2Engine(
        _load_command({"softness": 0.25, "quantize_bits": 8, "mlx_cache_limit_gb": 2})
    )
    source_path = tmp_path / "input.png"
    source = Image.new("RGBA", (16, 12), (20, 30, 40, 0))
    alpha = Image.new("L", source.size)
    for y in range(alpha.height):
        for x in range(alpha.width):
            alpha.putpixel((x, y), min(255, x * 12 + y * 4))
    source.putalpha(alpha)
    source.save(source_path)

    output_path = tmp_path / "run" / "artifacts" / "output.png"
    request = WorkerRequest(
        protocol_version=2,
        request_id="request-1",
        model_id="mflux-seedvr2-3b",
        input_path=str(source_path),
        output_path=str(output_path),
        run_directory=str(tmp_path / "run"),
        device="mlx",
        dtype="fp16",
        seed=23,
        geometry=WorkerGeometry(
            source_width=16,
            source_height=12,
            target_width=64,
            target_height=48,
            effective_scale_x=4.0,
            effective_scale_y=4.0,
        ),
        parameters={"softness": 0.25, "quantize_bits": 8, "mlx_cache_limit_gb": 2},
    )

    result_path, metrics, warnings = engine.infer(request)

    assert result_path == output_path
    with Image.open(result_path) as result:
        assert result.size == (64, 48)
        assert result.mode == "RGBA"
        assert result.getchannel("A").getextrema()[0] < result.getchannel("A").getextrema()[1]
    assert metrics["persistent_request_index"] == 1
    assert metrics["requested_dtype"] == "fp16"
    assert metrics["actual_dtype"] == "fp16"
    assert metrics["requested_shortest_side"] == 48
    assert metrics["raw_output_width"] == 61
    assert metrics["raw_output_height"] == 45
    assert metrics["exact_target_resize_applied"] is True
    assert metrics["alpha_passthrough"] is True
    assert metrics["mlx_peak_memory_mb"] == 128.0
    assert _FakeSeedVR2.constructor_calls == [
        {
            "model_config": "seedvr2-3b-config",
            "quantize": 8,
        }
    ]
    assert _FakeSeedVR2.generation_calls[0]["seed"] == 23
    assert _FakeSeedVR2.generation_calls[0]["resolution"] == 48
    assert _FakeSeedVR2.generation_calls[0]["softness"] == 0.25
    assert mx.cache_limit == 2 * 1024**3
    assert warnings

    engine.close()
    assert mx.clear_count == 1


def test_mflux_engine_selects_7b_config_from_model_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RASTER_UPSCALE_ALLOW_NON_APPLE_MFLUX", "1")
    monkeypatch.setattr(
        "raster_upscale.workers.mflux_seedvr2_persistent.package_metadata.version",
        lambda name: EXPECTED_MFLUX_VERSION,
    )
    _install_fake_mflux(monkeypatch)
    _FakeSeedVR2.constructor_calls.clear()
    command = PersistentCommand(
        event="load",
        model_id="mflux-seedvr2-7b",
        session_directory="/tmp/mflux-test-session-7b",
        device="mlx",
        dtype="fp16",
        seed=17,
        parameters={"quantize_bits": 8, "mlx_cache_limit_gb": 16},
        manifest=ManifestRepository().get("mflux-seedvr2-7b").model_dump(mode="json"),
    )

    engine = MFluxSeedVR2Engine(command)

    assert engine.metrics()["engine"] == "mflux-seedvr2-7b"
    assert _FakeSeedVR2.constructor_calls == [
        {"model_config": "seedvr2-7b-config", "quantize": 8}
    ]
    engine.close()


def test_mflux_7b_aborts_when_peak_memory_exceeds_threshold(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RASTER_UPSCALE_ALLOW_NON_APPLE_MFLUX", "1")
    monkeypatch.setattr(
        "raster_upscale.workers.mflux_seedvr2_persistent.package_metadata.version",
        lambda name: EXPECTED_MFLUX_VERSION,
    )
    mx = _install_fake_mflux(monkeypatch)
    mx.get_peak_memory = lambda: 22 * 1024**3
    command = PersistentCommand(
        event="load",
        model_id="mflux-seedvr2-7b",
        session_directory="/tmp/mflux-test-session-7b-oom",
        device="mlx",
        dtype="fp16",
        seed=17,
        parameters={"quantize_bits": 8},
        manifest=ManifestRepository().get("mflux-seedvr2-7b").model_dump(mode="json"),
    )

    with pytest.raises(MFluxConfigurationError, match="abort threshold"):
        MFluxSeedVR2Engine(command)


def test_mflux_engine_preserves_source_icc_profile(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RASTER_UPSCALE_ALLOW_NON_APPLE_MFLUX", "1")
    monkeypatch.setattr(
        "raster_upscale.workers.mflux_seedvr2_persistent.package_metadata.version",
        lambda name: EXPECTED_MFLUX_VERSION,
    )
    _install_fake_mflux(monkeypatch)
    engine = MFluxSeedVR2Engine(_load_command())
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    source_path = tmp_path / "profiled.png"
    Image.new("RGB", (16, 12), (20, 30, 40)).save(source_path, icc_profile=profile)
    output_path = tmp_path / "run" / "artifacts" / "output.png"
    request = WorkerRequest(
        protocol_version=2,
        request_id="request-icc",
        model_id="mflux-seedvr2-3b",
        input_path=str(source_path),
        output_path=str(output_path),
        run_directory=str(tmp_path / "run"),
        device="mlx",
        dtype="fp16",
        seed=7,
        geometry=WorkerGeometry(
            source_width=16,
            source_height=12,
            target_width=32,
            target_height=24,
            effective_scale_x=2.0,
            effective_scale_y=2.0,
        ),
        parameters={},
    )

    engine.infer(request)

    with Image.open(output_path) as result:
        assert result.info.get("icc_profile") == profile
    engine.close()


def test_mflux_engine_rejects_unpinned_runtime(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RASTER_UPSCALE_ALLOW_NON_APPLE_MFLUX", "1")
    monkeypatch.delenv("RASTER_UPSCALE_ALLOW_UNPINNED_MFLUX", raising=False)
    monkeypatch.setattr(
        "raster_upscale.workers.mflux_seedvr2_persistent.package_metadata.version",
        lambda name: "99.0.0",
    )

    with pytest.raises(MFluxConfigurationError, match="version mismatch"):
        MFluxSeedVR2Engine(_load_command())


def test_mflux_engine_applies_requested_precision(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RASTER_UPSCALE_ALLOW_NON_APPLE_MFLUX", "1")
    monkeypatch.setattr(
        "raster_upscale.workers.mflux_seedvr2_persistent.package_metadata.version",
        lambda name: EXPECTED_MFLUX_VERSION,
    )
    mx = _install_fake_mflux(monkeypatch)

    engine = MFluxSeedVR2Engine(_load_command(dtype="fp32"))

    assert mx.model_config_class.precision == mx.float32
    assert engine.metrics()["dtype"] == "fp32"


def test_mflux_auto_preserves_upstream_bfloat16_default() -> None:
    assert _resolve_precision("auto") == "bf16"


def test_mflux_engine_requires_apple_silicon_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("RASTER_UPSCALE_ALLOW_NON_APPLE_MFLUX", raising=False)
    monkeypatch.setattr(
        "raster_upscale.workers.mflux_seedvr2_persistent.platform.system", lambda: "Linux"
    )
    monkeypatch.setattr(
        "raster_upscale.workers.mflux_seedvr2_persistent.platform.machine", lambda: "x86_64"
    )

    with pytest.raises(MFluxConfigurationError, match="Apple Silicon"):
        MFluxSeedVR2Engine(_load_command())


def test_mflux_main_uses_shared_worker_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    events = []
    created = []

    class FixtureEngine:
        request_count = 0
        closed = False

        def __init__(self, command: PersistentCommand) -> None:
            created.append(command)

        def metrics(self) -> dict[str, object]:
            return {"engine": "mflux-fixture"}

        def close(self) -> None:
            self.closed = True

    commands = [_load_command(), PersistentCommand(event="shutdown")]
    monkeypatch.setattr(mflux, "MFluxSeedVR2Engine", FixtureEngine)
    monkeypatch.setattr(mflux, "_emit", events.append)
    monkeypatch.setattr(
        mflux.sys,
        "stdin",
        io.StringIO("\n".join(encode_persistent_message(command) for command in commands)),
    )

    mflux.main()

    assert len(created) == 1
    assert [event.event for event in events] == ["ready", "stopped"]
    assert events[0].metrics == {"engine": "mflux-fixture"}
