#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

"$ROOT/scripts/macos/build-sidecar.sh"
cd "$ROOT/app"
"$ROOT/app/node_modules/.bin/tauri" build --config src-tauri/tauri.sidecar.conf.json

BUNDLE="$ROOT/app/src-tauri/target/release/bundle/macos/Raster Upscale.app"
codesign --force --deep --sign - "$BUNDLE"
codesign --verify --deep --strict "$BUNDLE"
# Exercise the exact Rust owner against the final relocated and signed runtime,
# not just the source Python or the pre-bundle executable warmed by build smoke.
RASTER_TEST_SIDECAR="$BUNDLE/Contents/Helpers/Raster Runtime.app/Contents/MacOS/raster-upscale-sidecar" \
  cargo test --locked --manifest-path "$ROOT/app/src-tauri/Cargo.toml" \
  --lib runtime_controller_starts_without_repair -- --nocapture
echo "Portable macOS app built and verified: $BUNDLE"
