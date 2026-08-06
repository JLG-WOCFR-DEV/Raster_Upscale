#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
ENV_ROOT="${RASTER_UPSCALE_PISASR_ENV:-$PROJECT_ROOT/.venvs/pisasr}"
REPO_ROOT="${RASTER_UPSCALE_PISASR_REPO:-$PROJECT_ROOT/.external/PiSA-SR}"
REVISION="9c76e12e261d1980148738a0cff41e5e27d18c9f"
TORCH_INDEX_URL="${RASTER_UPSCALE_TORCH_INDEX_URL:-https://download.pytorch.org/whl/cu118}"

python3.10 -m venv "$ENV_ROOT"
PYTHON="$ENV_ROOT/bin/python"
"$PYTHON" -m pip install --upgrade pip setuptools wheel

mkdir -p "$(dirname "$REPO_ROOT")"
if [[ ! -d "$REPO_ROOT/.git" ]]; then
  git clone https://github.com/csslc/PiSA-SR.git "$REPO_ROOT"
fi
git -C "$REPO_ROOT" fetch --all --tags
git -C "$REPO_ROOT" checkout --detach "$REVISION"

"$PYTHON" -m pip install \
  'torch==2.0.1' \
  'torchvision==0.15.2' \
  --index-url "$TORCH_INDEX_URL"
"$PYTHON" -m pip install -r "$REPO_ROOT/requirements.txt"
"$PYTHON" -m pip install 'pydantic>=2.10,<3'
"$PYTHON" -m pip install --no-deps --ignore-requires-python -e "$PROJECT_ROOT"

cat <<EOF
Environment created.
Export these variables in the shell used for benchmarks:

export RASTER_UPSCALE_PISASR_PYTHON="$PYTHON"
export RASTER_UPSCALE_PISASR_REPO="$REPO_ROOT"
export RASTER_UPSCALE_PISASR_SD21="/path/to/stable-diffusion-2-1-base"
export RASTER_UPSCALE_PISASR_CHECKPOINT="/path/to/pisa_sr.pkl"
EOF
