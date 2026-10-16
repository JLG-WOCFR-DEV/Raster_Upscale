"""Run extra 8-bit format cases against a relocated packaged helper.

The harness may use the workspace Python to write fixtures and reread pixels.
The helper is launched by absolute path with a cleaned environment.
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
from PIL.ExifTags import Base as ExifBase

from raster_upscale.image.png16 import read_png16


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def helper_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PATH"] = "/usr/bin:/bin:/usr/sbin:/sbin"
    for key in ("VIRTUAL_ENV", "PYTHONHOME", "PYTHONPATH"):
        env.pop(key, None)
    env["PYTHONNOUSERSITE"] = "1"
    return env


def run_helper(
    helper: Path,
    cwd: Path,
    source: Path,
    destination: Path,
    *,
    output_format: str,
    bit_depth: int,
    on_conflict: str = "rename",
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
            on_conflict,
            "--json",
            "--progress",
            "off",
        ],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        env=helper_env(),
    )


def envelope(completed: subprocess.CompletedProcess[str]) -> dict:
    lines = [line for line in completed.stdout.splitlines() if line.strip()]
    if len(lines) != 1:
        raise SystemExit(f"expected one JSON envelope, got {completed.stdout[:500]!r}")
    return json.loads(lines[0])


def main() -> int:
    if len(sys.argv) != 3:
        raise SystemExit("usage: run_helper_format_matrix.py HELPER WORKDIR")
    helper = Path(sys.argv[1]).resolve()
    work = Path(sys.argv[2]).resolve()
    work.mkdir(parents=True, exist_ok=True)
    cwd = work / "cwd"
    cwd.mkdir(exist_ok=True)
    fixtures = work / "fixtures"
    fixtures.mkdir(exist_ok=True)

    rgb = Image.new("RGB", (160, 120), (18, 36, 72))
    rgb.putpixel((0, 0), (255, 0, 0))

    alpha = Image.new("RGBA", (160, 120), (18, 36, 72, 128))
    alpha.putpixel((0, 0), (255, 0, 0, 255))
    alpha_path = fixtures / "alpha-160x120.png"
    alpha.save(alpha_path)

    jpeg = rgb.copy()
    jpeg_path = fixtures / "exif-160x120.jpg"
    exif = Image.Exif()
    exif[ExifBase.Make] = "UpscaleLab"
    exif[ExifBase.Model] = "M18-08"
    jpeg.save(jpeg_path, quality=90, exif=exif.tobytes())

    webp_path = fixtures / "plain-160x120.webp"
    rgb.save(webp_path, quality=90)

    unicode_path = fixtures / "café-160x120.png"
    rgb.save(unicode_path)

    receipt: dict[str, object] = {"helper": str(helper), "cases": {}}

    def record_success(name: str, source: Path, dest: Path, fmt: str) -> None:
        before = sha256(source)
        completed = run_helper(helper, cwd, source, dest, output_format=fmt, bit_depth=8)
        payload = envelope(completed)
        if completed.returncode != 0 or payload.get("status") != "succeeded":
            raise SystemExit(f"{name} failed: {payload}")
        if sha256(source) != before:
            raise SystemExit(f"{name} mutated the source")
        outputs = payload["result"]["outputs"]
        image = Image.open(outputs[0])
        arr = np.array(image)
        receipt["cases"][name] = {
            "status": payload["status"],
            "output": outputs[0],
            "shape": list(arr.shape),
            "mode": image.mode,
            "source_unchanged": True,
            "output_sha256": sha256(Path(outputs[0])),
        }

    record_success("png_alpha", alpha_path, work / "out-alpha", "png")
    record_success("jpeg_exif", jpeg_path, work / "out-jpeg", "jpeg")
    record_success("webp_8bit", webp_path, work / "out-webp", "webp")
    record_success("unicode_cafe", unicode_path, work / "out-unicode", "png")

    collision_dest = work / "out-collision"
    unicode_before = sha256(unicode_path)
    first = run_helper(helper, cwd, unicode_path, collision_dest, output_format="png", bit_depth=8)
    second = run_helper(helper, cwd, unicode_path, collision_dest, output_format="png", bit_depth=8)
    first_env = envelope(first)
    second_env = envelope(second)
    first_out = Path(first_env["result"]["outputs"][0])
    second_out = Path(second_env["result"]["outputs"][0])
    receipt["cases"]["collision_rename"] = {
        "status": second_env["status"],
        "first": str(first_out),
        "second": str(second_out),
        "distinct": first_out != second_out,
        "source_unchanged": sha256(unicode_path) == unicode_before,
    }
    if first_out == second_out:
        raise SystemExit(f"collision did not rename: {first_out}")

    tiff16 = Path.home() / "Desktop/m18-02-qa/m18-16bit-160x120.tif"
    if tiff16.is_file():
        before = sha256(tiff16)
        completed = run_helper(
            helper, cwd, tiff16, work / "out-16-png", output_format="png", bit_depth=16
        )
        payload = envelope(completed)
        if payload.get("status") != "succeeded":
            raise SystemExit(f"tiff16-png failed: {payload}")
        out = Path(payload["result"]["outputs"][0])
        image = read_png16(out)
        receipt["cases"]["tiff16_to_png16"] = {
            "status": payload["status"],
            "output": str(out),
            "shape": list(image.pixels.shape),
            "dtype": str(image.pixels.dtype),
            "source_unchanged": sha256(tiff16) == before,
            "output_sha256": sha256(out),
        }

    (work / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
