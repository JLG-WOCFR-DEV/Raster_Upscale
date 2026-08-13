#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
ENV_ROOT="${RASTER_UPSCALE_MFLUX_ENV:-$PROJECT_ROOT/.venvs/mflux-seedvr2}"
PYTHON="${RASTER_UPSCALE_MFLUX_PYTHON:-$ENV_ROOT/bin/python}"
CORPUS="$PROJECT_ROOT/corpus/smoke-v0.2/corpus.json"
OUTPUT="$PROJECT_ROOT/benchmarks/mflux-seedvr2-7b-q8"
EVIDENCE="$PROJECT_ROOT/evidence/mflux-seedvr2-7b-q8"

if [[ ! -x "$PYTHON" ]]; then
  echo "MFLUX Python was not found: $PYTHON" >&2
  echo "Run scripts/mflux/setup.sh first." >&2
  exit 2
fi
export RASTER_UPSCALE_MFLUX_PYTHON="$PYTHON"
mkdir -p "$EVIDENCE"

"$PYTHON" "$PROJECT_ROOT/scripts/mflux/probe.py"
if [[ ! -f "$CORPUS" ]]; then
  "$PYTHON" -m raster_upscale corpus generate-smoke --output "$(dirname "$CORPUS")"
fi

# Exploratory 7B q8 on a 24 GiB Mac: 16 GiB MLX cache, abort above 20 GiB peak.
"$PYTHON" -m raster_upscale benchmark run \
  --corpus "$CORPUS" \
  --model mflux-seedvr2-7b \
  --device mlx \
  --dtype fp16 \
  --output-root "$OUTPUT" \
  --case clean-photo-01 \
  --case technical-seams \
  --param softness=0.0 \
  --param quantize_bits=8 \
  --param mlx_cache_limit_gb=16

SESSION="$(find "$OUTPUT" -mindepth 1 -maxdepth 1 -type d -exec test -f '{}/session.json' ';' -print | sort | tail -n 1)"
if [[ -z "$SESSION" ]]; then
  echo "No benchmark session was created under $OUTPUT" >&2
  exit 3
fi

"$PYTHON" -m raster_upscale bundle create \
  --session "$SESSION" \
  --output "$EVIDENCE/mflux-seedvr2-7b-q8.zip" \
  --overwrite

HUB_ROOT="${HF_HUB_CACHE:-${HUGGINGFACE_HUB_CACHE:-$HOME/.cache/huggingface/hub}}"
"$PYTHON" "$PROJECT_ROOT/scripts/mflux/record-provenance.py" \
  --hub-root "$HUB_ROOT" \
  --output "$EVIDENCE/provenance-seedvr2-7b-assets.json" \
  --mflux-version 0.18.0 \
  || echo "provenance recording skipped (cache missing or incomplete)" >&2

printf '\nSession:  %s\nBundle:   %s\n' "$SESSION" "$EVIDENCE/mflux-seedvr2-7b-q8.zip"
