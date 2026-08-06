#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
ENV_ROOT="${RASTER_UPSCALE_MFLUX_ENV:-$PROJECT_ROOT/.venvs/mflux-seedvr2}"
PYTHON="${RASTER_UPSCALE_MFLUX_PYTHON:-$ENV_ROOT/bin/python}"
CORPUS="$PROJECT_ROOT/corpus/smoke-v0.2/corpus.json"
OUTPUT="$PROJECT_ROOT/benchmarks/mflux-seedvr2-smoke"
EVIDENCE="$PROJECT_ROOT/evidence/mflux-seedvr2-smoke"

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

# Keep the first model load useful: two representative cases share one persistent session.
"$PYTHON" -m raster_upscale benchmark run \
  --corpus "$CORPUS" \
  --model mflux-seedvr2-3b \
  --device mlx \
  --dtype fp16 \
  --output-root "$OUTPUT" \
  --case clean-photo-01 \
  --case technical-seams \
  --param softness=0.0 \
  --param quantize_bits=0 \
  --param mlx_cache_limit_gb=0

SESSION="$(find "$OUTPUT" -mindepth 1 -maxdepth 1 -type d -exec test -f '{}/session.json' ';' -print | sort | tail -n 1)"
if [[ -z "$SESSION" ]]; then
  echo "No benchmark session was created under $OUTPUT" >&2
  exit 3
fi

"$PYTHON" -m raster_upscale bundle create \
  --session "$SESSION" \
  --output "$EVIDENCE/mflux-seedvr2-3b.zip" \
  --overwrite

# Capture HF cache hashes when assets are present (no-op failure should not hide a good run).
if [[ -x "$PYTHON" ]]; then
  "$PYTHON" "$PROJECT_ROOT/scripts/mflux/record-provenance.py" \
    --output "$EVIDENCE/../mflux-seedvr2-smoke/provenance-seedvr2-assets.json" \
    --mflux-version 0.18.0 \
    || echo "provenance recording skipped (cache missing or incomplete)" >&2
fi

printf '\nSession:  %s\nBundle:   %s\n' "$SESSION" "$EVIDENCE/mflux-seedvr2-3b.zip"
