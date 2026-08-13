#!/usr/bin/env bash
# Isolated docTR environment — second OCR engine for S8 (not the default).
set -euo pipefail

PROJECT_ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
ENV_ROOT="${RASTER_UPSCALE_OCR2_ENV:-$PROJECT_ROOT/.venvs/doctr-ocr}"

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
"$PYTHON" -m pip install \
  "python-doctr==1.0.1" \
  "torch>=2.13,<3" \
  "torchvision>=0.28,<0.29" \
  "numpy>=2.0.1,<3" \
  "Pillow>=12.1.1,<13"
"$PYTHON" -m pip install -e "$PROJECT_ROOT"

cat <<EOF
docTR environment created.

Export:

  export RASTER_UPSCALE_OCR2_PYTHON="$PYTHON"
  export RASTER_UPSCALE_OCR_ENGINE=doctr

Probe:

  "\$RASTER_UPSCALE_OCR2_PYTHON" "$PROJECT_ROOT/scripts/ocr/probe-doctr.py"

Rank a pair of sessions (writes a separate directory from Paddle):

  "\$RASTER_UPSCALE_OCR2_PYTHON" scripts/metrics/ocr_rank_sessions.py \\
      --engine doctr --output evaluations/ocr-doctr-rank-... \\
      --session path/to/session-a --session path/to/session-b
EOF
