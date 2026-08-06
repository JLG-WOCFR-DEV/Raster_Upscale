#!/usr/bin/env bash
# Expanded Mac SeedVR2 8-bit smoke: one case per content family + key technicals.
set -euo pipefail

PROJECT_ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
ENV_ROOT="${RASTER_UPSCALE_MFLUX_ENV:-$PROJECT_ROOT/.venvs/mflux-seedvr2}"
PYTHON="${RASTER_UPSCALE_MFLUX_PYTHON:-$ENV_ROOT/bin/python}"
CORPUS="$PROJECT_ROOT/corpus/smoke-v0.2/corpus.json"
OUTPUT="$PROJECT_ROOT/benchmarks/mflux-seedvr2-expanded-q8"
EVIDENCE="$PROJECT_ROOT/evidence/mflux-seedvr2-expanded-q8"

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

# Representative subset: first case of each family + technical sentinels that exercise geometry/alpha/seams.
CASES=(
  --case clean-photo-01
  --case phone-jpeg-01
  --case portrait-01
  --case text-ui-document-01
  --case illustration-01
  --case archive-grain-01
  --case oversharpened-01
  --case ai-cgi-01
  --case technical-seams
  --case technical-alpha
  --case technical-orientation
)

"$PYTHON" -m raster_upscale benchmark run \
  --corpus "$CORPUS" \
  --model mflux-seedvr2-3b \
  --device mlx \
  --dtype fp16 \
  --output-root "$OUTPUT" \
  "${CASES[@]}" \
  --param softness=0.0 \
  --param quantize_bits=8 \
  --param mlx_cache_limit_gb=0

SESSION="$(find "$OUTPUT" -mindepth 1 -maxdepth 1 -type d -exec test -f '{}/session.json' ';' -print | sort | tail -n 1)"
if [[ -z "$SESSION" ]]; then
  echo "No benchmark session was created under $OUTPUT" >&2
  exit 3
fi

"$PYTHON" -m raster_upscale bundle create \
  --session "$SESSION" \
  --output "$EVIDENCE/mflux-seedvr2-3b-expanded-q8.zip" \
  --overwrite

"$PYTHON" "$PROJECT_ROOT/scripts/mflux/record-provenance.py" \
  --output "$PROJECT_ROOT/evidence/mflux-seedvr2-smoke/provenance-seedvr2-assets.json" \
  --mflux-version 0.18.0 \
  || echo "provenance recording skipped (cache missing or incomplete)" >&2

printf '\nSession:  %s\nBundle:   %s\n' "$SESSION" "$EVIDENCE/mflux-seedvr2-3b-expanded-q8.zip"
