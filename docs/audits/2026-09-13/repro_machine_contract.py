"""Regression probe for a rejected preflight; expected to fail on audited HEAD.

Run with .venv/bin/python docs/audits/2026-09-13/repro_machine_contract.py.
No CUDA inference: Lanczos declares CPU only, so preflight must reject CUDA.
"""

import json
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image

with tempfile.TemporaryDirectory(prefix="raster-contract-audit-") as temporary:
    root = Path(temporary)
    source = root / "input.png"
    Image.new("RGB", (8, 6), (25, 75, 125)).save(source)
    result = subprocess.run(
        [sys.executable, "-m", "raster_upscale", "batch", "run", str(source),
         "--model", "lanczos", "--device", "cuda", "--dtype", "uint8",
         "--scale", "2", "--output-root", str(root / "proofs"),
         "--output-dir", str(root / "outputs"), "--json", "--progress", "off"],
        cwd=root, capture_output=True, text=True, timeout=30,
    )
    lines = result.stdout.strip().splitlines()
    print(f"exit={result.returncode}; stdout_envelopes={len(lines)}")
    for line in lines:
        envelope = json.loads(line)
        print(json.dumps({"status": envelope.get("status"),
                          "error": envelope.get("error", {}).get("code")}))
    assert len(lines) == 1, "A rejected preflight must emit exactly one JSON envelope"
    envelope = json.loads(result.stdout)
    assert result.returncode == 2, "Configuration failure must preserve exit code 2"
    assert envelope["error"]["code"] == "preflight.failed"
