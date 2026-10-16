from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.workers.protocol import WorkerGeometry, WorkerRequest
from raster_upscale.workers.sdxl_finish_persistent import (
    SameSizeFinishEngine,
    validate_parameters,
    validate_request,
)

ROOT = Path(__file__).resolve().parents[1]


def request(tmp_path, size=1024):
    source = tmp_path / "input.png"
    Image.new("RGB", (size, size)).save(source)
    return WorkerRequest(
        protocol_version=2,
        request_id="finish-test",
        model_id="sdxl-finish-x1",
        input_path=str(source),
        output_path=str(tmp_path / "out.png"),
        run_directory=str(tmp_path),
        device="mps",
        dtype="fp32",
        seed=42,
        parameters={"arm": "refine", "strength": 0.1, "steps": 30},
        geometry=WorkerGeometry(
            source_width=size,
            source_height=size,
            target_width=size,
            target_height=size,
            effective_scale_x=1,
            effective_scale_y=1,
        ),
    )


def test_external_manifest_has_only_pinned_sdxl_assets():
    assert "sdxl-finish-x1" not in ManifestRepository().all()
    manifest = ManifestRepository([ROOT / "scripts/creative_detail/seedvr2_finish"]).get(
        "sdxl-finish-x1"
    )
    assert manifest.assets and all(a.sha256 for a in manifest.assets)
    assert not any(a.id.startswith("sesqui-") for a in manifest.assets)


@pytest.mark.parametrize(
    "change",
    [
        {"strength": 0.2},
        {"strength": True},
        {"strength": float("nan")},
        {"steps": 3},
        {"arm": "sesqui"},
        {"prompt": "skin"},
    ],
)
def test_no_unregistered_controls(change):
    with pytest.raises(ValueError):
        validate_parameters({"arm": "refine", "strength": 0.1, "steps": 30} | change)


@pytest.mark.parametrize("size", [256, 896, 1024])
def test_same_size_allowed_without_resize(tmp_path, size):
    image, _ = validate_request(request(tmp_path, size))
    assert image.size == (size, size)


def test_upscale_alpha_and_overwrite_refused_before_load(tmp_path):
    engine = object.__new__(SameSizeFinishEngine)
    r = request(tmp_path)
    engine.parameters, engine.device = r.parameters, "mps"
    engine.load_weights = lambda: pytest.fail("bad input loaded weights")
    r.geometry.target_width *= 2
    with pytest.raises(ValueError, match="exact 1x"):
        engine.infer(r)
    r.geometry.target_width //= 2
    Image.new("RGBA", (1024, 1024)).save(r.input_path)
    with pytest.raises(ValueError, match="RGB8"):
        engine.infer(r)
    Image.new("RGB", (1024, 1024)).save(r.input_path)
    r.output_path = r.input_path
    with pytest.raises(ValueError, match="inside"):
        engine.infer(r)


def test_roundtrip_does_not_touch_denoiser():
    engine = object.__new__(SameSizeFinishEngine)
    engine.strength = None
    engine.pipe = object()
    latent, metrics = object(), {}
    assert engine.refine(latent, 42, (1024, 1024), metrics) is latent
    assert metrics["effective_steps"] == metrics["noise_additions"] == 0


def test_fixed_three_step_diffusion_boundary(monkeypatch):
    engine = object.__new__(SameSizeFinishEngine)
    engine.strength, engine.device = 0.1, "mps"
    released = []
    engine.release = released.append
    engine.embeddings = [SimpleNamespace(to=lambda device: object()) for _ in range(2)]
    engine.torch = SimpleNamespace(
        Generator=lambda device: SimpleNamespace(manual_seed=lambda seed: (device, seed))
    )
    monkeypatch.setattr(
        "raster_upscale.workers.sdxl_finish_persistent.tensor_hash", lambda t: "noise"
    )

    def original_noise(original, noise, timesteps):
        return original

    class Pipeline:
        scheduler = SimpleNamespace(add_noise=original_noise)
        unet = SimpleNamespace(to=lambda device: None)

        def __call__(self, **kw):
            assert kw["strength"] == 0.1 and kw["num_inference_steps"] == 30
            assert kw["image"] == "scaled-latent" and kw["generator"] == ("cpu", 42)
            assert kw["original_size"] == kw["target_size"] == (1024, 1024)
            assert kw["guidance_scale"] == 1 and kw["output_type"] == "latent"
            self.scheduler.add_noise(kw["image"], object(), object())
            for i in range(3):
                kw["callback_on_step_end"](self, i, i, {})
            return SimpleNamespace(images="refined")

    engine.pipe = Pipeline()
    metrics = {}
    assert engine.refine("scaled-latent", 42, (1024, 1024), metrics) == "refined"
    assert metrics["effective_steps"] == 3 and metrics["noise_additions"] == 1
    assert released == [engine.pipe.unet]
    assert engine.pipe.scheduler.add_noise is original_noise
