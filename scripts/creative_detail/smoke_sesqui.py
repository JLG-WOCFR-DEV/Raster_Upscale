"""Check pinned Sesqui operators on MPS against CPU; no image-quality claim."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import sys
import time
from datetime import UTC, datetime
from pathlib import Path


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output must be new; preserve earlier attempts")
    if os.environ.get("PYTORCH_ENABLE_MPS_FALLBACK", "0") != "0":
        parser.error("MPS CPU fallback must be disabled")
    os.environ["PYTORCH_ENABLE_MPS_FALLBACK"] = "0"
    lock_path = Path(__file__).with_name("sesqui-smoke-lock.json")
    lock = json.loads(lock_path.read_text())
    root = args.repository.resolve(strict=True)
    for asset in lock["assets"]:
        path = (root / asset["path"]).resolve(strict=True)
        if not path.is_relative_to(root):
            raise ValueError("asset escapes repository")
        if path.stat().st_size != asset["size_bytes"] or sha256(path) != asset["sha256"]:
            raise ValueError(f"asset integrity mismatch: {asset['path']}")
    receipt: dict = {
        "study": "CD-03-sesqui-operators-v1",
        "created_at": datetime.now(UTC).isoformat(),
        "scope": "random latent operator smoke, not VAE/diffusion or portrait quality",
        "revision": lock["revision"],
        "lock_sha256": sha256(lock_path),
        "script_sha256": sha256(Path(__file__)),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "packages": {
            name: importlib.metadata.version(name)
            for name in ("torch", "safetensors", "diffusers", "transformers")
        },
        "fallback_enabled": False,
        "tolerance": {"atol": 0.001, "rtol": 0.001},
        "cases": [],
        "status": "running",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    try:
        import torch
        from safetensors.torch import load_file

        if not torch.backends.mps.is_available():
            raise RuntimeError("MPS unavailable; refusing CPU fallback")
        sys.path.insert(0, str(root))
        from sesqui_lsr import LatentUpscaler, make_sdxl

        model = LatentUpscaler(in_channels=4).eval().requires_grad_(False)
        model.load_state_dict(load_file(str(root / "models/upscaler_SDXL.safetensors")))
        receipt["parameters"] = sum(p.numel() for p in model.parameters())
        generator = torch.Generator(device="cpu").manual_seed(2026092503)
        adaptor = make_sdxl()
        for height, width in ((32, 32), (48, 64)):
            raw = torch.randn((1, 4, height, width), generator=generator)
            scaled = raw * 0.13025
            torch.testing.assert_close(adaptor.to_vae_latent(raw), scaled, atol=0, rtol=0)
            torch.testing.assert_close(adaptor.from_vae_latent(scaled), raw)
            target = (height * 2, width * 2)
            with torch.inference_mode():
                model.to("cpu")
                expected = model(scaled, target)
                model.to("mps")
                source = scaled.to("mps")
                torch.mps.synchronize()
                started = time.perf_counter()
                actual = model(source, target)
                torch.mps.synchronize()
                elapsed = time.perf_counter() - started
                host = actual.cpu()
                row = {
                    "input_shape": list(scaled.shape),
                    "output_shape": list(host.shape),
                    "device": str(actual.device),
                    "dtype": str(actual.dtype),
                    "finite": bool(torch.isfinite(host).all()),
                    "max_abs_cpu_difference": float((host - expected).abs().max()),
                    "rmse_cpu_difference": float((host - expected).square().mean().sqrt()),
                    "elapsed_seconds_single_run": elapsed,
                    "mps_current_allocated_bytes": torch.mps.current_allocated_memory(),
                    "mps_driver_allocated_bytes": torch.mps.driver_allocated_memory(),
                }
                receipt["cases"].append(row)
                if tuple(actual.shape) != (1, 4, *target) or not row["finite"]:
                    raise ValueError("invalid shape or non-finite output")
                if actual.device.type != "mps":
                    raise ValueError("unexpected execution device")
                torch.testing.assert_close(host, expected, atol=0.001, rtol=0.001)
        receipt["status"] = "passed"
    except Exception as exc:
        receipt["status"] = "failed"
        receipt["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        with args.output.open("x") as stream:
            json.dump(receipt, stream, indent=2)
            stream.write("\n")
    print(json.dumps({"status": receipt["status"], "receipt": str(args.output)}))
    return 0 if receipt["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
