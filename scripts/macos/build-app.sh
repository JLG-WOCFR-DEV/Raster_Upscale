#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BUNDLE="$ROOT/app/src-tauri/target/release/bundle/macos/Raster Upscale.app"
G19_KEEP="$ROOT/app/src-tauri/target/release/bundle/macos/Raster Upscale-G19.app"
G19_APP_SHA="553ddb2a9fcc0d025d9020e78d43062e21ef19993cd3ddee7ca4f04801afb262"

if [[ -d "$BUNDLE" && ! -d "$G19_KEEP" ]]; then
  CURRENT_SHA="$(shasum -a 256 "$BUNDLE/Contents/MacOS/raster-upscale-evidence-app" | awk '{print $1}')"
  if [[ "$CURRENT_SHA" == "$G19_APP_SHA" ]]; then
    ditto "$BUNDLE" "$G19_KEEP"
    echo "Preserved historical G19 bundle at: $G19_KEEP"
  fi
fi

# R16-09a : identité mesurée une fois, injectée dans l'app par build.rs et
# recopiée telle quelle dans les reçus.
GIT_HEAD="$(git -C "$ROOT" rev-parse HEAD)"
if [[ -n "$(git -C "$ROOT" status --porcelain)" ]]; then
  GIT_DIRTY=true
  BUILD_TREE_STATE=dirty
else
  GIT_DIRTY=false
  BUILD_TREE_STATE=clean
fi
export RASTER_UPSCALE_BUILD_REVISION="$GIT_HEAD"
export RASTER_UPSCALE_BUILD_TREE_STATE="$BUILD_TREE_STATE"
RASTER_UPSCALE_BUILD_DATE_UTC="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
export RASTER_UPSCALE_BUILD_DATE_UTC

# R17-01 : contournement Rust appliqué selon la version réelle de rustc, consigné
# dans le reçu final.
# shellcheck source=rust-toolchain-workarounds.sh
source "$ROOT/scripts/macos/rust-toolchain-workarounds.sh"
raster_apply_rust_workarounds "$ROOT/app/src-tauri"
if [[ -n "$RASTER_UPSCALE_RUST_WORKAROUND_FLAGS" ]]; then
  echo "Rust workaround for $RASTER_UPSCALE_RUSTC_VERSION: $RASTER_UPSCALE_RUST_WORKAROUND_FLAGS"
fi

"$ROOT/scripts/macos/build-sidecar.sh"
cd "$ROOT/app"
"$ROOT/app/node_modules/.bin/tauri" build --config src-tauri/tauri.sidecar.conf.json

codesign --force --deep --sign - "$BUNDLE"
codesign --verify --deep --strict "$BUNDLE"

APP_BIN="$BUNDLE/Contents/MacOS/raster-upscale-evidence-app"
HELPER_BIN="$BUNDLE/Contents/Helpers/Raster Runtime.app/Contents/MacOS/raster-upscale-sidecar"
APP_SHA="$(shasum -a 256 "$APP_BIN" | awk '{print $1}')"
HELPER_SHA="$(shasum -a 256 "$HELPER_BIN" | awk '{print $1}')"
RUNTIME_IDENTITY="$BUNDLE/Contents/Helpers/Raster Runtime.app/Contents/Resources/raster-runtime-identity.json"
if [[ ! -f "$RUNTIME_IDENTITY" ]]; then
  echo "sidecar identity missing from the bundled runtime" >&2
  exit 2
fi

if [[ -n "${RASTER_UPSCALE_PYTHON:-}" ]]; then
  PYTHON="$RASTER_UPSCALE_PYTHON"
elif [[ -x "$ROOT/.venv/bin/python" ]]; then
  PYTHON="$ROOT/.venv/bin/python"
else
  PYTHON="python3"
fi

RELOCATED="$(mktemp -d "${TMPDIR:-/tmp}/raster-upscale-helper-smoke.XXXXXX")"
ditto "$BUNDLE/Contents/Helpers/Raster Runtime.app" "$RELOCATED/Raster Runtime.app"
"$PYTHON" "$ROOT/scripts/macos/smoke-helper-delivery.py" \
  "$RELOCATED/Raster Runtime.app/Contents/MacOS/raster-upscale-sidecar" \
  "$RELOCATED/work"
rm -rf "$RELOCATED"

if [[ "$(git -C "$ROOT" rev-parse HEAD)" != "$GIT_HEAD" ]] \
  || { [[ -n "$(git -C "$ROOT" status --porcelain)" ]] && [[ "$GIT_DIRTY" == false ]]; }; then
  echo "source tree changed during the build; the injected identity is no longer exact" >&2
  exit 2
fi
for value in "$RASTER_UPSCALE_BUILD_REVISION" "$RASTER_UPSCALE_BUILD_DATE_UTC"; do
  if ! grep -aqF "$value" "$APP_BIN"; then
    echo "app binary does not embed the injected build identity: $value" >&2
    exit 2
  fi
done
APP_VERSION="$("$PYTHON" -c 'import json, sys; print(json.load(open(sys.argv[1]))["version"])' \
  "$ROOT/app/src-tauri/tauri.conf.json")"
"$PYTHON" - "$BUNDLE/Contents/Resources/raster-bundle-identity.json" \
  "$RUNTIME_IDENTITY" "$APP_SHA" "$HELPER_SHA" "$GIT_HEAD" "$GIT_DIRTY" \
  "$APP_VERSION" "$BUILD_TREE_STATE" "$RASTER_UPSCALE_BUILD_DATE_UTC" <<'PY'
import json
import sys
from pathlib import Path

runtime = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
payload = {
    "schema_version": 2,
    "kind": "raster-bundle-identity",
    "git_head": sys.argv[5],
    "git_dirty": sys.argv[6] == "true",
    "build_identity": {
        "version": sys.argv[7],
        "revision": sys.argv[5],
        "tree_state": sys.argv[8],
        "build_date_utc": sys.argv[9],
    },
    "signature": "adhoc",
    "frontend": {
        "path": "Contents/MacOS/raster-upscale-evidence-app",
        "sha256": sys.argv[3],
    },
    "helper": {
        "path": "Contents/Helpers/Raster Runtime.app/Contents/MacOS/raster-upscale-sidecar",
        "sha256": sys.argv[4],
        "core_version": runtime.get("core_version"),
        "git_head": runtime.get("git_head"),
        "capabilities": runtime.get("capabilities"),
    },
}
Path(sys.argv[1]).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
PY
codesign --force --sign - "$BUNDLE"
codesign --verify --deep --strict "$BUNDLE"

# Hashes inside the bundle were measured before this last sign. Recalculate
# after verification and write an external receipt; do not mutate the .app.
FINAL_APP_SHA="$(shasum -a 256 "$APP_BIN" | awk '{print $1}')"
FINAL_HELPER_SHA="$(shasum -a 256 "$HELPER_BIN" | awk '{print $1}')"
RECEIPT="$(dirname "$BUNDLE")/Raster Upscale.final-receipt.json"
"$PYTHON" - "$RECEIPT" "$BUNDLE" "$RUNTIME_IDENTITY" \
  "$APP_SHA" "$HELPER_SHA" "$FINAL_APP_SHA" "$FINAL_HELPER_SHA" \
  "$GIT_HEAD" "$GIT_DIRTY" <<'PY'
import json
import os
import sys
from pathlib import Path

receipt_path = Path(sys.argv[1])
bundle = Path(sys.argv[2])
runtime = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
identity_path = bundle / "Contents" / "Resources" / "raster-bundle-identity.json"
bundle_identity = json.loads(identity_path.read_text(encoding="utf-8")) if identity_path.is_file() else None
payload = {
    "schema_version": 2,
    "kind": "raster-final-receipt",
    "bundle_path": str(bundle),
    "git_head": sys.argv[8],
    "git_dirty": sys.argv[9] == "true",
    "build_identity": bundle_identity["build_identity"] if bundle_identity else None,
    "signature": "adhoc",
    "notarization": False,
    "toolchain": {
        "rustc": os.environ["RASTER_UPSCALE_RUSTC_VERSION"],
        "rust_workaround_flags": os.environ["RASTER_UPSCALE_RUST_WORKAROUND_FLAGS"] or None,
        "rustflags": os.environ.get("RUSTFLAGS") or None,
    },
    "frontend": {
        "path": "Contents/MacOS/raster-upscale-evidence-app",
        "sha256_before_last_app_sign": sys.argv[4],
        "sha256": sys.argv[6],
    },
    "helper": {
        "path": "Contents/Helpers/Raster Runtime.app/Contents/MacOS/raster-upscale-sidecar",
        "sha256_before_last_app_sign": sys.argv[5],
        "sha256": sys.argv[7],
        "core_version": runtime.get("core_version"),
        "git_head": runtime.get("git_head"),
        "capabilities": runtime.get("capabilities"),
        "helper_sha256_before_app_sign": runtime.get("helper_sha256_before_app_sign"),
    },
    "internal_identities": {
        "raster-bundle-identity": bundle_identity,
        "raster-runtime-identity": runtime,
    },
    "codesign_verify_deep_strict": True,
}
receipt_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
PY

# Exercise the exact Rust owner against the final relocated and signed runtime,
# not just the source Python or the pre-bundle executable warmed by build smoke.
RASTER_TEST_SIDECAR="$HELPER_BIN" \
  cargo test --locked --manifest-path "$ROOT/app/src-tauri/Cargo.toml" \
  --lib runtime_controller_starts_without_repair -- --nocapture
echo "Portable macOS app built and verified: $BUNDLE"
echo "frontend-sha256-before-last-app-sign=$APP_SHA"
echo "helper-sha256-before-last-app-sign=$HELPER_SHA"
echo "frontend-sha256=$FINAL_APP_SHA"
echo "helper-sha256=$FINAL_HELPER_SHA"
echo "final-receipt=$RECEIPT"
