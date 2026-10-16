#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PYINSTALLER_VERSION="6.22.2"

if [[ -n "${RASTER_UPSCALE_PYTHON:-}" ]]; then
  PYTHON="$RASTER_UPSCALE_PYTHON"
elif [[ -x "$ROOT/.venv/bin/python" ]]; then
  PYTHON="$ROOT/.venv/bin/python"
else
  PYTHON="python3"
fi

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "The portable desktop sidecar must be built on macOS." >&2
  exit 2
fi

TARGET_TRIPLE="$(rustc --print host-tuple)"
case "$TARGET_TRIPLE" in
  aarch64-apple-darwin)
    TARGET_ARCH="arm64"
    ;;
  x86_64-apple-darwin)
    TARGET_ARCH="x86_64"
    ;;
  *)
    echo "Unsupported macOS target triple: $TARGET_TRIPLE" >&2
    exit 2
    ;;
esac

INSTALLED_VERSION="$($PYTHON -c 'import PyInstaller; print(PyInstaller.__version__)' 2>/dev/null || true)"
if [[ "$INSTALLED_VERSION" != "$PYINSTALLER_VERSION" ]]; then
  echo "PyInstaller $PYINSTALLER_VERSION is required in $PYTHON." >&2
  echo "Install the local release extra: $PYTHON -m pip install -e '$ROOT[release]'" >&2
  exit 2
fi
CORE_VERSION="$($PYTHON -c 'from raster_upscale import __version__; print(__version__)')"

BUILD_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/raster-upscale-sidecar.XXXXXX")"
cleanup() {
  rm -rf "$BUILD_ROOT"
}
trap cleanup EXIT

OUTPUT_DIRECTORY="$ROOT/app/src-tauri/binaries"
RUNTIME_DIRECTORY="$OUTPUT_DIRECTORY/Raster Runtime.app"
OUTPUT="$BUILD_ROOT/dist/Raster Runtime.app/Contents/MacOS/raster-upscale-sidecar"
mkdir -p "$OUTPUT_DIRECTORY"

"$PYTHON" "$ROOT/scripts/mflux/build-runtime-payload.py" --output "$BUILD_ROOT/runtime-payload"

RASTER_BUILD_TARGET_ARCH="$TARGET_ARCH" RASTER_BUILD_CORE_VERSION="$CORE_VERSION" \
RASTER_BUILD_RUNTIME_PAYLOAD="$BUILD_ROOT/runtime-payload" \
PYINSTALLER_CONFIG_DIR="$BUILD_ROOT/config" "$PYTHON" -m PyInstaller \
  --clean \
  --noconfirm \
  --distpath "$BUILD_ROOT/dist" \
  --workpath "$BUILD_ROOT/work" \
  "$ROOT/scripts/macos/runtime.spec"

SMOKE_ROOT="$BUILD_ROOT/smoke"
mkdir -p "$SMOKE_ROOT/output" "$SMOKE_ROOT/controller" "$SMOKE_ROOT/controller-output"
"$PYTHON" - "$SMOKE_ROOT/source.png" <<'PY'
from pathlib import Path
import sys

from PIL import Image
import numpy as np

from raster_upscale.color.chart import profile_bytes
from raster_upscale.image.native import Native16Image
from raster_upscale.image.tiff16 import write_tiff16

Image.new("RGB", (4, 3), (18, 36, 72)).save(Path(sys.argv[1]))
pixels = np.array([
    [[257, 258, 32769, 65535], [32770, 65534, 65535, 32769], [12345, 12346, 258, 1]],
    [[0, 0, 0, 0], [258, 32769, 65535, 65535], [65535, 257, 258, 32769]],
], dtype=np.uint16)
write_tiff16(Path(sys.argv[1]).with_name("source16.tif"), Native16Image(pixels, profile_bytes("display-p3")), bigtiff=True, byteorder=">")
PY

"$OUTPUT" -m raster_upscale version --json >"$SMOKE_ROOT/version.json"
"$PYTHON" - "$OUTPUT" "$SMOKE_ROOT" <<'PY'
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

helper, root = Path(sys.argv[1]), Path(sys.argv[2])
environment = dict(os.environ, SSL_CERT_FILE=str(root / "absent-certs.pem"), SSL_CERT_DIR=str(root / "absent-certificates"))
result = subprocess.run([str(helper), "-m", "raster_upscale", "runtime", "seedvr2", "plan", "--root", str(root / "empty-runtime"), "--json"], cwd=root, env=environment, capture_output=True, text=True, check=False)
payload = json.loads(result.stdout)
supported = platform.machine() == "arm64" and int(platform.mac_ver()[0].split(".")[0]) >= 14
if supported:
    assert result.returncode == 0, (payload, result.stderr)
    assert payload["status"] == "succeeded"
    assert payload["result"]["runtime_id"] == "seedvr2-mflux-0.18.0-py312-macos-arm64"
    assert payload["result"]["prepared"] is False
    assert payload["result"]["download_bytes"] == 289745060
else:
    assert result.returncode == 2 and payload["error"]["code"] == "runtime.seedvr2-unavailable"
(root / "seedvr2-plan-smoke.json").write_text(json.dumps(payload, indent=2))
print("Packaged SeedVR2 plan and bundled HTTPS certificates verified; no runtime installed.")
PY
"$OUTPUT" -m raster_upscale batch run \
  "$SMOKE_ROOT/source.png" \
  --model lanczos \
  --intent faithful \
  --domain photo \
  --output-root "$SMOKE_ROOT/output/.raster-upscale-evidence" \
  --output-dir "$SMOKE_ROOT/output" \
  --scale 2 \
  --device cpu \
  --dtype uint8 \
  --name-suffix=-upscaled-2x \
  --output-format png \
  --on-conflict rename \
  --json \
  --progress jsonl \
  >"$SMOKE_ROOT/result.json" \
  2>"$SMOKE_ROOT/progress.jsonl"

"$OUTPUT" -m raster_upscale export native16 \
  --input "$SMOKE_ROOT/source16.tif" \
  --output-dir "$SMOKE_ROOT/native16" \
  --width 6 --height 4 --working-space profile-linear-rgb --json \
  >"$SMOKE_ROOT/native16-result.json"

"$PYTHON" - "$OUTPUT" "$SMOKE_ROOT" "$CORE_VERSION" <<'PY'
import json
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
from threading import Thread
import time
import numpy as np

from raster_upscale.image.png16 import read_png16
from raster_upscale.image.tiff16 import read_tiff16

sidecar = Path(sys.argv[1])
root = Path(sys.argv[2])
expected_version = sys.argv[3]
version = json.loads((root / "version.json").read_text(encoding="utf-8"))
result = json.loads((root / "result.json").read_text(encoding="utf-8"))
if version.get("status") != "succeeded" or version.get("result", {}).get("version") != expected_version:
    raise SystemExit("sidecar version smoke failed")
if result.get("status") != "succeeded" or result.get("result", {}).get("succeeded") != 1:
    raise SystemExit("sidecar Lanczos smoke failed")
if not (root / "output/source-upscaled-2x.png").is_file():
    raise SystemExit("sidecar output smoke failed")
native16 = json.loads((root / "native16-result.json").read_text(encoding="utf-8"))
if native16.get("status") != "succeeded" or native16.get("result", {}).get("working_space") != "profile-linear-rgb":
    raise SystemExit("sidecar native16 TIFF conversion smoke failed")
native_png = read_png16(root / "native16/output.png")
native_tiff = read_tiff16(root / "native16/output.tif")
if native_png.pixels.shape != (4, 6, 4) or not np.array_equal(native_png.pixels, native_tiff.pixels):
    raise SystemExit("sidecar native16 outputs disagree")
if native_png.icc_profile != read_tiff16(root / "source16.tif").icc_profile or native_tiff.icc_profile != native_png.icc_profile:
    raise SystemExit("sidecar native16 ICC transport smoke failed")

request_id = "sidecar-execute-smoke"
operation_id = "sidecar-operation-smoke"
state_root = root / "controller"
controller_output = root / "controller-output"
request = {
    "schema_version": 1,
    "operation_id": operation_id,
    "command": "batch.run",
    "arguments": [
        "batch",
        "run",
        str(root / "source.png"),
        "--model",
        "lanczos",
        "--intent",
        "faithful",
        "--domain",
        "photo",
        "--output-root",
        str(controller_output / ".raster-upscale-evidence"),
        "--output-dir",
        str(controller_output),
        "--scale",
        "2",
        "--device",
        "cpu",
        "--dtype",
        "uint8",
        "--name-suffix=-controller-2x",
        "--output-format",
        "png",
        "--on-conflict",
        "rename",
        "--json",
        "--progress",
        "jsonl",
    ],
    "environment": {},
}
request_path = state_root / f"{request_id}.request.json"
request_path.write_text(json.dumps(request, separators=(",", ":")), encoding="utf-8")
process = subprocess.Popen(
    [
        str(sidecar),
        "-m",
        "raster_upscale.desktop.controller",
        "--state-root",
        str(state_root),
    ],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True,
    encoding="utf-8",
)
assert process.stdin is not None
assert process.stdout is not None

event_lines = Queue()


def collect_event_lines():
    try:
        for line in process.stdout:
            event_lines.put(line)
    finally:
        event_lines.put(None)


Thread(target=collect_event_lines, daemon=True).start()


def read_event(timeout: float) -> dict[str, object]:
    # TextIOWrapper can buffer several lines after the fd becomes unreadable.
    # Wait on complete lines, not on select(fd) followed by a buffered readline.
    try:
        line = event_lines.get(timeout=max(0.0, timeout))
    except Empty:
        raise SystemExit("sidecar controller response timed out") from None
    if not line:
        raise SystemExit(f"sidecar controller exited before replying: {process.poll()}")
    return json.loads(line)


try:
    events = [read_event(10)]
    process.stdin.write(
        json.dumps(
            {
                "schema_version": 1,
                "command": "execute",
                "request_id": request_id,
                "operation_id": operation_id,
            },
            separators=(",", ":"),
        )
        + "\n"
    )
    process.stdin.flush()
    deadline = time.monotonic() + 60
    while events[-1].get("event") not in {"completed", "error"}:
        events.append(read_event(max(0.0, deadline - time.monotonic())))
    if events[-1].get("event") != "completed":
        raise SystemExit(f"sidecar controller execution failed: {events[-1]}")
    response = json.loads(
        (state_root / f"{request_id}.response.json").read_text(encoding="utf-8")
    )
    machine_result = json.loads(response["stdout"])
    if response.get("exit_code") != 0 or machine_result.get("status") != "succeeded":
        raise SystemExit("sidecar controller response smoke failed")
    if not (controller_output / "source-controller-2x.png").is_file():
        raise SystemExit("sidecar controller output smoke failed")
    if request_path.exists():
        raise SystemExit("sidecar controller did not consume its private request")
    process.stdin.write(
        '{"schema_version":1,"command":"shutdown","request_id":"sidecar-smoke"}\n'
    )
    process.stdin.flush()
    stopped = read_event(10)
    if stopped.get("event") != "stopped" or process.wait(timeout=10) != 0:
        raise SystemExit("sidecar controller shutdown smoke failed")
finally:
    if process.poll() is None:
        process.kill()
        process.wait(timeout=5)
PY

"$PYTHON" "$ROOT/scripts/macos/smoke-helper-delivery.py" "$OUTPUT" "$SMOKE_ROOT/delivery"

codesign --verify --strict "$OUTPUT"
codesign --verify --deep --strict "$BUILD_ROOT/dist/Raster Runtime.app"
# Publish only the fully smoke-tested generated runtime. Preserve symlinks in
# Python.framework and do not merge stale modules from an earlier build.
if [[ -e "$RUNTIME_DIRECTORY" || -L "$RUNTIME_DIRECTORY" ]]; then
  if [[ ! -d "$RUNTIME_DIRECTORY" || -L "$RUNTIME_DIRECTORY" ]]; then
    echo "Refusing to replace a non-directory runtime: $RUNTIME_DIRECTORY" >&2
    exit 2
  fi
  mv "$RUNTIME_DIRECTORY" "$BUILD_ROOT/previous-runtime"
fi
HELPER_BIN="$BUILD_ROOT/dist/Raster Runtime.app/Contents/MacOS/raster-upscale-sidecar"
HELPER_SHA="$(shasum -a 256 "$HELPER_BIN" | awk '{print $1}')"
GIT_HEAD="$(git -C "$ROOT" rev-parse HEAD)"
if [[ -n "$(git -C "$ROOT" status --porcelain)" ]]; then
  GIT_DIRTY=true
else
  GIT_DIRTY=false
fi
"$PYTHON" - "$BUILD_ROOT/dist/Raster Runtime.app/Contents/Resources/raster-runtime-identity.json" \
  "$CORE_VERSION" "$GIT_HEAD" "$GIT_DIRTY" "$TARGET_ARCH" "$HELPER_SHA" \
  "$SMOKE_ROOT/delivery/delivery-smoke.json" <<'PY'
import json
import sys
from pathlib import Path

destination = Path(sys.argv[1])
smoke = json.loads(Path(sys.argv[7]).read_text(encoding="utf-8"))
capabilities = {name: True for name in smoke["cases"]}
payload = {
    "schema_version": 1,
    "kind": "raster-runtime-identity",
    "core_version": sys.argv[2],
    "git_head": sys.argv[3],
    "git_dirty": sys.argv[4] == "true",
    "target_arch": sys.argv[5],
    "helper_sha256_before_app_sign": sys.argv[6],
    "source_module": "src/raster_upscale",
    "capabilities": capabilities,
    "delivery_smoke": smoke["cases"],
}
destination.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
PY
ditto "$BUILD_ROOT/dist/Raster Runtime.app" "$RUNTIME_DIRECTORY"
echo "Portable macOS runtime built and verified ($TARGET_TRIPLE): $RUNTIME_DIRECTORY"
