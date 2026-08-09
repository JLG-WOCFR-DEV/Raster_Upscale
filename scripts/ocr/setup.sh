#!/usr/bin/env bash
# Isolated PaddleOCR environment for Upscale Lab text metrics.
set -euo pipefail

PROJECT_ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
ENV_ROOT="${RASTER_UPSCALE_OCR_ENV:-$PROJECT_ROOT/.venvs/paddle-ocr}"

if [[ -z "${PYTHON_BIN:-}" ]]; then
  if command -v python3.12 >/dev/null 2>&1; then
    PYTHON_BIN="python3.12"
  elif command -v python3.11 >/dev/null 2>&1; then
    PYTHON_BIN="python3.11"
  else
    PYTHON_BIN="python3"
  fi
fi

"$PYTHON_BIN" -m venv "$ENV_ROOT"
PYTHON="$ENV_ROOT/bin/python"
"$PYTHON" -m pip install --upgrade pip setuptools wheel

# CPU wheels first (macOS arm64 / Linux). GPU users can reinstall paddlepaddle-gpu separately.
if [[ "$(uname -s)" == "Darwin" ]]; then
  "$PYTHON" -m pip install "paddlepaddle>=3.3.1,<3.4"
else
  "$PYTHON" -m pip install "paddlepaddle>=3.3.1,<3.4"
fi
"$PYTHON" -m pip install "paddleocr>=3.7,<3.8" "numpy>=2.0.1,<3" "Pillow>=12.1.1,<13"
"$PYTHON" -m pip install -e "$PROJECT_ROOT"

cat <<EOF
PaddleOCR environment created.

Export:

  export RASTER_UPSCALE_OCR_PYTHON="$PYTHON"
  export RASTER_UPSCALE_ENABLE_OCR=1

Probe:

  "\$RASTER_UPSCALE_OCR_PYTHON" "$PROJECT_ROOT/scripts/ocr/probe.py"

Recompute on a session (text families):

  "\$RASTER_UPSCALE_OCR_PYTHON" scripts/metrics/recompute_session_metrics.py --ocr \\
      benchmarks/.../SESSION_ID
EOF
