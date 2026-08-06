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
  "$PYTHON" -m pip install "paddlepaddle>=3.0.0,<3.3"
else
  "$PYTHON" -m pip install "paddlepaddle>=3.0.0,<3.3"
fi
"$PYTHON" -m pip install "paddleocr>=2.7,<3.8" "numpy>=1.26,<3" "Pillow>=11,<13"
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
