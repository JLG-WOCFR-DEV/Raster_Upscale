#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
ENV_ROOT="${RASTER_UPSCALE_MFLUX_ENV:-$PROJECT_ROOT/.venvs/mflux-seedvr2}"
# Prefer 3.11 when present; 3.12 is acceptable when mflux==0.18.0 supports it.
if [[ -z "${PYTHON_BIN:-}" ]]; then
  if command -v python3.11 >/dev/null 2>&1; then
    PYTHON_BIN="python3.11"
  elif command -v python3.12 >/dev/null 2>&1; then
    PYTHON_BIN="python3.12"
  else
    PYTHON_BIN="python3"
  fi
fi
MFLUX_VERSION="0.18.0"

if [[ "$(uname -s)" != "Darwin" || "$(uname -m)" != "arm64" ]]; then
  echo "This setup target is Apple Silicon macOS; detected $(uname -s) $(uname -m)." >&2
  exit 2
fi

"$PYTHON_BIN" -m venv "$ENV_ROOT"
PYTHON="$ENV_ROOT/bin/python"
"$PYTHON" -m pip install --upgrade pip setuptools wheel
"$PYTHON" -m pip install "mflux==$MFLUX_VERSION"
"$PYTHON" -m pip install -e "$PROJECT_ROOT"

cat <<EOF
MFLUX SeedVR2 environment created.

Export this variable in every shell that launches the benchmark:

export RASTER_UPSCALE_MFLUX_PYTHON="$PYTHON"

Probe without loading model weights:

"$PYTHON" "$PROJECT_ROOT/scripts/mflux/probe.py"

The first inference may download SeedVR2 assets through MFLUX/Hugging Face.
Their cache and licensing provenance are external to Upscale Lab and must be retained.
EOF
