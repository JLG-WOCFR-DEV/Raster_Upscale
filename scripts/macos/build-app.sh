#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

"$ROOT/scripts/macos/build-sidecar.sh"
cd "$ROOT/app"
"$ROOT/app/node_modules/.bin/tauri" build --config src-tauri/tauri.sidecar.conf.json

BUNDLE="$ROOT/app/src-tauri/target/release/bundle/macos/Raster Upscale.app"
codesign --force --deep --sign - "$BUNDLE"
codesign --verify --deep --strict "$BUNDLE"
echo "Portable macOS app built and verified: $BUNDLE"
