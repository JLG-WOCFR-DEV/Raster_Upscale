"""Smoke 8-bit and native16 deliveries of a packaged helper without using .venv at runtime.

The harness may import the workspace to write fixtures and reread outputs.
The helper process itself is launched with a cleaned PATH and a cwd outside the repo.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from raster_upscale.image.native import Native16Image
from raster_upscale.image.png16 import read_png16, write_png16
from raster_upscale.image.tiff16 import read_tiff16, write_tiff16


class _ArrayImage:
    def __init__(self, pixels: np.ndarray) -> None:
        self.pixels = pixels


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _helper_env() -> dict[str, str]:
    env = os.environ.copy()
    path_parts = [
        part
        for part in env.get("PATH", "").split(os.pathsep)
        if part and ".venv" not in Path(part).parts
    ]
    env["PATH"] = os.pathsep.join(path_parts)
    env.pop("VIRTUAL_ENV", None)
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    env["PYTHONNOUSERSITE"] = "1"
    return env


def _run_helper(
    helper: Path,
    cwd: Path,
    source: Path,
    destination: Path,
    *,
    output_format: str,
    bit_depth: int,
    timeout: int = 60,
) -> subprocess.CompletedProcess[str]:
    destination.mkdir(parents=True, exist_ok=True)
    return subprocess.run(
        [
            str(helper),
            "-m",
            "raster_upscale",
            "batch",
            "run",
            str(source),
            "--model",
            "lanczos",
            "--intent",
            "faithful",
            "--domain",
            "photo",
            "--output-root",
            str(destination / ".raster-upscale-evidence"),
            "--output-dir",
            str(destination),
            "--device",
            "cpu",
            "--dtype",
            "uint8",
            "--scale",
            "2",
            "--output-format",
            output_format,
            "--bit-depth",
            str(bit_depth),
            "--on-conflict",
            "rename",
            "--json",
            "--progress",
            "off",
        ],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
        env=_helper_env(),
    )


def _one_envelope(completed: subprocess.CompletedProcess[str]) -> dict:
    lines = [line for line in completed.stdout.splitlines() if line.strip()]
    if len(lines) != 1:
        raise SystemExit(
            f"helper must emit one JSON envelope, got {len(lines)}: {completed.stdout[:500]}"
        )
    return json.loads(lines[0])


def _require_success(
    envelope: dict,
    completed: subprocess.CompletedProcess[str],
    *,
    source: Path,
    before: str,
    expected_shape: tuple[int, int, int],
    expected_dtype: str,
    reader,
) -> dict[str, object]:
    if completed.returncode != 0 or envelope.get("status") != "succeeded":
        raise SystemExit(f"helper delivery failed: {envelope}")
    if _sha256(source) != before:
        raise SystemExit("helper mutated the source image")
    outputs = envelope["result"]["outputs"]
    if len(outputs) != 1:
        raise SystemExit(f"unexpected helper outputs: {outputs}")
    image = reader(Path(outputs[0]))
    if tuple(image.pixels.shape) != expected_shape or str(image.pixels.dtype) != expected_dtype:
        raise SystemExit(
            f"helper output {image.pixels.shape}/{image.pixels.dtype} != {expected_shape}/{expected_dtype}"
        )
    return {
        "status": envelope["status"],
        "output": outputs[0],
        "shape": list(image.pixels.shape),
        "dtype": str(image.pixels.dtype),
        "source_unchanged": True,
    }


def _require_refusal(
    envelope: dict,
    completed: subprocess.CompletedProcess[str],
    *,
    source: Path,
    before: str,
    needle: str,
) -> dict[str, object]:
    message = str((envelope.get("error") or {}).get("message") or "")
    if (
        completed.returncode == 0
        or envelope.get("status") == "succeeded"
        or needle not in message
    ):
        raise SystemExit(f"helper did not refuse as expected ({needle}): {envelope}")
    if _sha256(source) != before:
        raise SystemExit("refused helper run mutated the source image")
    return {
        "status": envelope["status"],
        "code": (envelope.get("error") or {}).get("code"),
        "message": message,
        "source_unchanged": True,
    }


def main() -> int:
    if len(sys.argv) != 3:
        raise SystemExit("usage: smoke-helper-delivery.py HELPER WORKDIR")
    helper = Path(sys.argv[1]).resolve()
    work = Path(sys.argv[2]).resolve()
    if not helper.is_file():
        raise SystemExit(f"helper missing: {helper}")
    work.mkdir(parents=True, exist_ok=True)
    cwd = work / "cwd"
    cwd.mkdir(exist_ok=True)

    pixels = np.zeros((6, 8, 3), dtype=np.uint16)
    pixels[...] = (257, 32768, 65534)
    source16 = work / "chart16.tif"
    write_tiff16(source16, Native16Image(pixels, None))
    source16_png = work / "chart16.png"
    write_png16(source16_png, pixels)
    source8 = work / "chart8.png"
    Image.fromarray((pixels // 257).astype(np.uint8)).save(source8)

    receipt: dict[str, object] = {"helper": str(helper), "cases": {}}

    before8 = _sha256(source8)
    png8 = _run_helper(helper, cwd, source8, work / "out-8-png", output_format="png", bit_depth=8)
    receipt["cases"]["lanczos_uint8_png"] = _require_success(
        _one_envelope(png8),
        png8,
        source=source8,
        before=before8,
        expected_shape=(12, 16, 3),
        expected_dtype="uint8",
        reader=lambda path: _ArrayImage(np.array(Image.open(path))),
    )

    before16 = _sha256(source16)
    tiff16 = _run_helper(
        helper, cwd, source16, work / "out-16-tiff", output_format="tiff", bit_depth=16
    )
    receipt["cases"]["lanczos_native16_tiff"] = _require_success(
        _one_envelope(tiff16),
        tiff16,
        source=source16,
        before=before16,
        expected_shape=(12, 16, 3),
        expected_dtype="uint16",
        reader=read_tiff16,
    )

    before_png16 = _sha256(source16_png)
    png16 = _run_helper(
        helper, cwd, source16_png, work / "out-16-png", output_format="png", bit_depth=16
    )
    receipt["cases"]["lanczos_native16_png"] = _require_success(
        _one_envelope(png16),
        png16,
        source=source16_png,
        before=before_png16,
        expected_shape=(12, 16, 3),
        expected_dtype="uint16",
        reader=read_png16,
    )

    jpeg16 = _run_helper(
        helper, cwd, source16, work / "out-16-jpeg", output_format="jpeg", bit_depth=16
    )
    receipt["cases"]["jpeg16_refused"] = _require_refusal(
        _one_envelope(jpeg16),
        jpeg16,
        source=source16,
        before=before16,
        needle="JPEG/WebP",
    )

    webp16 = _run_helper(
        helper, cwd, source16, work / "out-16-webp", output_format="webp", bit_depth=16
    )
    receipt["cases"]["webp16_refused"] = _require_refusal(
        _one_envelope(webp16),
        webp16,
        source=source16,
        before=before16,
        needle="JPEG/WebP",
    )

    (work / "delivery-smoke.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
