from __future__ import annotations

import hashlib
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.manifests.schema import ModelAssetSpec
from raster_upscale.workers.protocol import WorkerGeometry, WorkerRequest
from raster_upscale.workers.sd_latent_x2_persistent import (
    LatentX2Engine,
    pad_for_unet,
    resolve_device,
    validate_geometry,
    verify_assets,
)

ROOT = Path(__file__).resolve().parents[1]


def test_worker_interpreter_preserves_virtual_environment_symlink(tmp_path) -> None:
    from scripts.latent_x2.run import worker_interpreter
    system = tmp_path / "system-python"
    system.write_text("fixture")
    venv = tmp_path / "venv-python"
    venv.symlink_to(system)
    assert worker_interpreter(venv) == str(venv)


def request(tmp_path: Path, **updates: object) -> WorkerRequest:
    return WorkerRequest(
        protocol_version=2, request_id="latent-test", model_id="sd-latent-x2",
        input_path=str(tmp_path / "input.png"), output_path=str(tmp_path / "output.png"),
        run_directory=str(tmp_path), device="mps", dtype="fp32", seed=23,
        parameters={"steps": 20},
        geometry=WorkerGeometry(**{
            "source_width": 64, "source_height": 64, "target_width": 128,
            "target_height": 128, "effective_scale_x": 2, "effective_scale_y": 2,
            **updates,
        }),
    )


def test_latent_manifest_is_external_and_completely_pinned() -> None:
    assert "sd-latent-x2" not in ManifestRepository().all()
    manifest = ManifestRepository([ROOT / "scripts/latent_x2"]).get("sd-latent-x2")
    assert manifest.capabilities.scales == [2]
    assert len(manifest.assets) == 13
    assert all(a.filename and a.sha256 and a.size_bytes and len(a.revision) == 40
               for a in manifest.assets)
    assert all(a.serialization in {"safetensors", "other"} for a in manifest.assets)
    assert {p.device for p in manifest.runtime.providers} == {"mps", "cuda"}


@pytest.mark.parametrize("updates", [
    {"target_width": 256}, {"source_width": 65, "target_width": 130},
    {"source_height": 32, "target_height": 64},
])
def test_incompatible_geometry_is_rejected_instead_of_resized(tmp_path, updates) -> None:
    with pytest.raises(ValueError):
        validate_geometry(request(tmp_path, **updates))


def test_unet_padding_preserves_original_pixels_and_replicates_edges() -> None:
    source = Image.new("RGB", (320, 240), "red")
    source.putpixel((319, 239), (0, 0, 255))
    padded, amounts = pad_for_unet(source)
    assert amounts == (0, 16) and padded.size == (320, 256)
    assert padded.crop((0, 0, 320, 240)).tobytes() == source.tobytes()
    assert padded.getpixel((319, 255)) == (0, 0, 255)


def test_non_square_inference_removes_only_temporary_border(tmp_path) -> None:
    Image.new("RGB", (320, 240), "red").save(tmp_path / "input.png")
    engine = fake_engine(lambda **kw: SimpleNamespace(images=[kw["image"].resize((640, 512))]))
    output, metrics, _ = engine.infer(request(tmp_path, source_width=320, source_height=240,
                                             target_width=640, target_height=480))
    assert Image.open(output).size == (640, 480)
    assert metrics["input_edge_padding_right_bottom"] == [0, 16]
    assert metrics["output_padding_crop_right_bottom"] == [0, 32]


def test_device_has_no_silent_fallback_or_mps_half_precision() -> None:
    torch = SimpleNamespace(backends=SimpleNamespace(mps=SimpleNamespace(is_available=lambda: True)),
                            cuda=SimpleNamespace(is_available=lambda: False))
    assert resolve_device(torch, "mps", "auto") == ("mps", "fp32")
    for device, dtype in [("cuda", "fp32"), ("cpu", "fp32"), ("auto", "auto"), ("mps", "fp16")]:
        with pytest.raises(ValueError):
            resolve_device(torch, device, dtype)
    torch.cuda.is_available = lambda: True
    assert resolve_device(torch, "cuda", "auto") == ("cuda", "fp32")
    assert resolve_device(torch, "cuda", "fp16") == ("cuda", "fp16")
    with pytest.raises(ValueError, match="fp32 or fp16"):
        resolve_device(torch, "cuda", "bf16")


def test_asset_verification_covers_configs_and_detects_tampering(tmp_path) -> None:
    manifest = ManifestRepository([ROOT / "scripts/latent_x2"]).get("sd-latent-x2")
    data = b'{"fixture":1}'
    path = tmp_path / "config.json"
    path.write_bytes(data)
    asset = ModelAssetSpec(id="config", role="other", source="fixture", revision="a" * 40,
                          filename="config.json", sha256=hashlib.sha256(data).hexdigest(),
                          size_bytes=len(data), license="fixture", serialization="other")
    manifest.model.assets = [asset]
    assert verify_assets(tmp_path, manifest)[0]["sha256"] == asset.sha256
    path.write_bytes(b'{"fixture":2}')
    with pytest.raises(ValueError, match="integrity mismatch"):
        verify_assets(tmp_path, manifest)
    asset.filename = "../outside.json"
    (tmp_path.parent / "outside.json").write_bytes(data)
    with pytest.raises(ValueError, match="escapes"):
        verify_assets(tmp_path, manifest)


def fake_engine(pipe) -> LatentX2Engine:
    engine = LatentX2Engine.__new__(LatentX2Engine)
    engine.device, engine.dtype, engine.seed = "mps", "fp32", 10
    engine.steps, engine.request_count, engine.parameters = 20, 0, {"steps": 20}
    engine.pipe = pipe
    engine.torch = SimpleNamespace(
        Generator=lambda device: SimpleNamespace(manual_seed=lambda seed: (device, seed)),
        inference_mode=nullcontext,
        mps=SimpleNamespace(synchronize=lambda: None,
                            current_allocated_memory=lambda: 100,
                            driver_allocated_memory=lambda: 200),
    )
    return engine


def test_inference_uses_exact_image_conditioning_and_cpu_seed(tmp_path) -> None:
    Image.new("RGB", (64, 64), "red").save(tmp_path / "input.png")
    calls = []

    def pipe(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(images=[Image.new("RGB", (128, 128), "blue")])

    output, metrics, warnings = fake_engine(pipe).infer(request(tmp_path))
    assert Image.open(output).size == (128, 128)
    assert calls[0]["image"].size == (64, 64)
    assert calls[0]["generator"] == ("cpu", 23)
    assert calls[0]["guidance_scale"] == 0 and calls[0]["prompt"] == ""
    assert calls[0]["num_inference_steps"] == 20
    assert metrics["input_resized"] is False and metrics["output_resized"] is False
    assert "gpu_peak_memory_bytes" not in metrics
    assert warnings


def test_wrong_output_geometry_is_not_silently_repaired(tmp_path) -> None:
    Image.new("RGB", (64, 64)).save(tmp_path / "input.png")
    engine = fake_engine(lambda **_: SimpleNamespace(images=[Image.new("RGB", (120, 128))]))
    with pytest.raises(ValueError, match="unexpected dimensions"):
        engine.infer(request(tmp_path))
    assert not (tmp_path / "output.png").exists()


def test_load_requires_assets_before_importing_diffusers(tmp_path) -> None:
    from raster_upscale.workers.protocol import PersistentCommand
    command = PersistentCommand(event="load", model_id="sd-latent-x2",
                                session_directory=str(tmp_path))
    with pytest.raises(ValueError, match="pinned model directory"):
        LatentX2Engine(command)
