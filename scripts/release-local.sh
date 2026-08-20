#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ $# -lt 1 || $# -gt 2 ]]; then
  echo "usage: scripts/release-local.sh vX.Y.Z [output-directory]" >&2
  exit 2
fi

TAG="$1"
OUTPUT="${2:-$ROOT/dist/local-${TAG#v}}"
if [[ -n "${RASTER_UPSCALE_PYTHON:-}" ]]; then
  PYTHON="$RASTER_UPSCALE_PYTHON"
elif [[ -x "$ROOT/.venv/bin/python" ]]; then
  PYTHON="$ROOT/.venv/bin/python"
else
  PYTHON="python3"
fi

if [[ -n "$(git status --porcelain --untracked-files=all)" ]]; then
  echo "local release requires a clean Git worktree" >&2
  exit 1
fi
if [[ -e "$OUTPUT" ]] && [[ -n "$(find "$OUTPUT" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
  echo "release output already contains files: $OUTPUT" >&2
  exit 1
fi

"$ROOT/scripts/check-local.sh"
"$PYTHON" scripts/release/prepare.py --tag "$TAG"

mkdir -p "$OUTPUT"
"$PYTHON" -m build --outdir "$OUTPUT"

SMOKE_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/raster-upscale-release.XXXXXX")"
trap 'rm -rf "$SMOKE_ROOT"' EXIT
WHEEL="$(find "$OUTPUT" -maxdepth 1 -type f -name '*.whl' -print -quit)"
if [[ -z "$WHEEL" ]]; then
  echo "release build did not produce a wheel" >&2
  exit 1
fi
"$PYTHON" -m pip install --no-deps --target "$SMOKE_ROOT/site" "$WHEEL"
(
  cd "$SMOKE_ROOT"
  PYTHONPATH="$SMOKE_ROOT/site" "$PYTHON" -m raster_upscale version --json
  PYTHONPATH="$SMOKE_ROOT/site" "$PYTHON" -c \
    'from raster_upscale.manifests.repository import ManifestRepository; assert len(ManifestRepository().all()) == 12'
)

COMMIT="$(git rev-parse HEAD)"
"$PYTHON" scripts/release/prepare.py \
  --tag "$TAG" \
  --commit "$COMMIT" \
  --dist "$OUTPUT"
(
  cd "$OUTPUT"
  shasum -a 256 -c SHA256SUMS
)

echo "Local release artifacts: $OUTPUT"
