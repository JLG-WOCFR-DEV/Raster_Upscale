"""Bounded audit: compare the checked-out core with the existing macOS helper.

Run with .venv/bin/python docs/audits/2026-09-13/repro_bundle.py.
Writes synthetic fixtures/results only into a new temporary directory.
Does not rebuild the app, load model weights or change application settings.
"""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

from raster_upscale.image.native import Native16Image
from raster_upscale.image.tiff16 import read_tiff16, write_tiff16

repo = Path(__file__).resolve().parents[3]
helper = repo / "app/src-tauri/target/release/bundle/macos/Raster Upscale.app/Contents/Helpers/Raster Runtime.app/Contents/MacOS/raster-upscale-sidecar"
root = Path(tempfile.mkdtemp(prefix="raster-audit-20260913-"))
pixels = np.zeros((6, 8, 3), dtype=np.uint16)
pixels[...] = (257, 32768, 65534)
source16 = root / "chart16.tif"
write_tiff16(source16, Native16Image(pixels, None))
source8 = root / "chart8.png"
Image.fromarray((pixels // 257).astype(np.uint8)).save(source8)
receipt = {"temporary_root": str(root), "cases": []}
for runtime, program in [("workspace", Path(sys.executable)), ("bundle-G19", helper)]:
    for depth, source in [(8, source8), (16, source16)]:
        name = f"{runtime}-{depth}"
        destination = root / name
        destination.mkdir()
        before = hashlib.sha256(source.read_bytes()).hexdigest()
        args = [str(program), "-m", "raster_upscale", "batch", "run", str(source),
                "--model", "lanczos", "--intent", "faithful", "--domain", "photo",
                "--output-root", str(destination / ".evidence"), "--output-dir", str(destination),
                "--device", "cpu", "--dtype", "uint8", "--scale", "2",
                "--output-format", "tiff", "--bit-depth", str(depth),
                "--on-conflict", "rename", "--json", "--progress", "off"]
        try:
            completed = subprocess.run(args, cwd=root, capture_output=True, text=True, timeout=45)
            envelope = json.loads(completed.stdout)
            (root / f"{name}.json").write_text(json.dumps(envelope, indent=2))
            result = envelope.get("result") or {}
            error = envelope.get("error") or {}
            item = {"case": name, "exit": completed.returncode, "status": envelope.get("status"),
                    "result_keys": list(result), "error": error,
                    "source_unchanged": before == hashlib.sha256(source.read_bytes()).hexdigest()}
            if depth == 16 and result.get("outputs"):
                output = read_tiff16(Path(result["outputs"][0]))
                item["output_shape"] = list(output.pixels.shape)
                item["output_dtype"] = str(output.pixels.dtype)
            receipt["cases"].append(item)
        except (subprocess.TimeoutExpired, json.JSONDecodeError) as error:
            receipt["cases"].append({"case": name, "error": type(error).__name__})
print(json.dumps(receipt, indent=2))
