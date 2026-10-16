from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.workers.protocol import WorkerGeometry, WorkerRequest
from raster_upscale.workers.sdxl_sesqui_persistent import (
    SCALE,
    CreativeDetailEngine,
    enlarge_latent,
    resolve_device,
    validate_parameters,
    validate_request,
    validate_vae,
)

ROOT = Path(__file__).resolve().parents[1]


def request(tmp_path, **updates):
    Image.new("RGB", (256, 256), "red").save(tmp_path / "source.png")
    data = dict(
        protocol_version=2,
        request_id="cd-test",
        model_id="sdxl-sesqui-x2",
        input_path=str(tmp_path / "source.png"),
        output_path=str(tmp_path / "result.png"),
        run_directory=str(tmp_path),
        device="mps",
        dtype="fp32",
        seed=42,
        parameters={"arm": "sesqui", "strength": 0.2, "steps": 30},
        geometry=WorkerGeometry(
            source_width=256,
            source_height=256,
            target_width=512,
            target_height=512,
            effective_scale_x=2,
            effective_scale_y=2,
        ),
    )
    return WorkerRequest(**(data | updates))


def test_manifest_stays_external_and_locked():
    assert "sdxl-sesqui-x2" not in ManifestRepository().all()
    m = ManifestRepository([ROOT / "scripts/creative_detail"]).get("sdxl-sesqui-x2")
    assert len(m.assets) == 26
    assert sum(a.size_bytes for a in m.assets) == 13891219197
    assert all(a.sha256 and len(a.sha256) == 64 for a in m.assets)


@pytest.mark.parametrize(
    "change",
    [
        {"strength": float("nan")},
        {"strength": 0.5},
        {"strength": True},
        {"steps": 31},
        {"arm": "unknown"},
        {"prompt": "skin"},
    ],
)
def test_unregistered_controls_refused(change):
    with pytest.raises(ValueError):
        validate_parameters({"arm": "sesqui", "strength": 0.2, "steps": 30} | change)


def test_no_refine_resolves_inactive_strength_and_never_invokes_pipe():
    assert validate_parameters({"arm": "sesqui_no_refine", "strength": 0.2, "steps": 30}) == (
        "sesqui_no_refine",
        None,
    )
    engine = object.__new__(CreativeDetailEngine)
    engine.strength = None
    engine.pipe = object()  # Any access to a pipeline method would fail.
    marker, metrics = object(), {}
    assert engine.refine(marker, 42, (512, 512), metrics) is marker
    assert metrics == {
        "noise_sha256": None,
        "noise_additions": 0,
        "timesteps": [],
        "effective_steps": 0,
    }


@pytest.mark.parametrize(
    "change",
    [
        {"scaling_factor": 0.18215},
        {"latent_channels": 16},
        {"latents_mean": [0, 0, 0, 0]},
        {"latents_std": [1, 1, 1, 1]},
        {"block_out_channels": [128, 256, 512]},
        {"force_upcast": False},
    ],
)
def test_incompatible_vae_refused(change):
    with pytest.raises(ValueError):
        validate_vae(
            {
                "scaling_factor": SCALE,
                "latent_channels": 4,
                "block_out_channels": [128, 256, 512, 512],
                "force_upcast": True,
            }
            | change
        )


def test_latent_normalization_once_and_bicubic_replaces_only_resizer():
    raw = np.ones((1, 4, 32, 32), dtype=np.float32) * 3
    seen = []

    def sesqui(latent, target):
        seen.append((latent.copy(), target))
        return "sesqui"

    def bicubic(latent, *, size, mode, align_corners):
        assert mode == "bicubic" and align_corners is False
        seen.append((latent.copy(), size))
        return "bicubic"

    torch = SimpleNamespace(nn=SimpleNamespace(functional=SimpleNamespace(interpolate=bicubic)))
    assert enlarge_latent(torch, raw, sesqui, "sesqui") == "sesqui"
    assert enlarge_latent(torch, raw, sesqui, "bicubic") == "bicubic"
    assert len(seen) == 2
    for scaled, target in seen:
        np.testing.assert_array_equal(scaled, raw * SCALE)
        assert target == (64, 64)


@pytest.mark.parametrize("device,dtype", [("cpu", "fp32"), ("mps", "fp16"), ("cuda", "fp32")])
def test_device_requires_available_explicit_fp32(device, dtype):
    torch = SimpleNamespace(
        backends=SimpleNamespace(mps=SimpleNamespace(is_available=lambda: True)),
        cuda=SimpleNamespace(is_available=lambda: False),
    )
    with pytest.raises(ValueError):
        resolve_device(torch, device, dtype)
    assert resolve_device(torch, "mps", "fp32") == "mps"


def test_geometry_and_format_fail_before_heavy_loading(tmp_path):
    engine = object.__new__(CreativeDetailEngine)
    engine.parameters = {"arm": "sesqui", "strength": 0.2, "steps": 30}
    engine.device = "mps"

    def unexpected_load():
        pytest.fail("heavy weights must not load for invalid source")

    engine.load_weights = unexpected_load
    r = request(tmp_path)
    r.geometry.target_width = 513
    with pytest.raises(ValueError, match="exact 2x"):
        engine.infer(r)
    r.geometry.target_width = 512
    Image.new("RGBA", (256, 256)).save(r.input_path)
    with pytest.raises(ValueError, match="RGB8"):
        engine.infer(r)
    Image.fromarray(np.ones((256, 256), dtype=np.uint16)).save(r.input_path)
    with pytest.raises(ValueError, match="RGB8"):
        engine.infer(r)


def test_output_confined_and_cannot_overwrite_source(tmp_path):
    r = request(tmp_path)
    r.output_path = r.input_path
    with pytest.raises(ValueError, match="inside"):
        validate_request(r)
    r.output_path = str(tmp_path.parent / "escape.png")
    with pytest.raises(ValueError, match="inside"):
        validate_request(r)
    r.output_path = str(tmp_path / "existing.png")
    Path(r.output_path).write_bytes(b"preserve")
    with pytest.raises(ValueError, match="exists"):
        validate_request(r)
    assert Path(r.output_path).read_bytes() == b"preserve"


def test_output_symlink_escape_rejected(tmp_path):
    r = request(tmp_path)
    outside = tmp_path.parent / "outside"
    outside.mkdir(exist_ok=True)
    (tmp_path / "linked").symlink_to(outside, target_is_directory=True)
    r.output_path = str(tmp_path / "linked/result.png")
    with pytest.raises(ValueError, match="inside"):
        validate_request(r)
