#!/usr/bin/env bash
# Inspect the local G19-style .app. Never sign, notarize, staple, publish, or delete user files.
set -euo pipefail

for argument in "$@"; do
  case "$argument" in
    --notarize|--staple|--publish|--notarytool|--altool)
      echo "refused: $argument is out of G25 (no notarization, no publication)" >&2
      exit 2
      ;;
  esac
done

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BUNDLE="${BUNDLE:-$ROOT/app/src-tauri/target/release/bundle/macos/Raster Upscale.app}"
APP_BIN="$BUNDLE/Contents/MacOS/raster-upscale-evidence-app"
IDENTIFIER="dev.wocfr.raster-upscale-evidence"

echo "root=$ROOT"
echo "bundle=$BUNDLE"
echo "identifier=$IDENTIFIER"
echo "preserve=.raster-upscale-evidence next to chosen destinations"
echo "preserve=user deliverables (PNG/JPEG/WebP/TIFF)"
echo "chrome=$HOME/Library/Application Support/$IDENTIFIER"
echo "cache=$HOME/Library/Caches/$IDENTIFIER"
echo "models=$HOME/Library/Caches/Raster_Upscale/models"

echo "--- codesign identities (read-only) ---"
security find-identity -v -p codesigning || true

if [[ ! -d "$BUNDLE" ]]; then
  echo "bundle missing: inspect skipped (rebuild with scripts/macos/build-app.sh)" >&2
  exit 0
fi

codesign --verify --deep --strict "$BUNDLE"
codesign --display --verbose=2 "$BUNDLE" 2>&1 | grep -E 'Signature=|Identifier=|TeamIdentifier=|CDHash=' || true
if [[ -f "$APP_BIN" ]]; then
  echo "app-binary-sha256=$(shasum -a 256 "$APP_BIN" | awk '{print $1}')"
fi
echo "inspect complete (ad hoc local bundle; not a notarization)"
