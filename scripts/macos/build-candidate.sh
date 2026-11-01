#!/usr/bin/env bash
# Construit une candidate locale depuis une révision Git, dans un worktree détaché dédié
# (R17-01). Le dépôt principal n'est pas modifié ; seuls `node_modules` et le corpus de
# démo, ignorés par Git, sont recopiés depuis lui après vérification.
#
# Usage : scripts/macos/build-candidate.sh <révision> [<dossier de travail>]
#   dossier par défaut : output/candidates/<révision courte>-<horodatage UTC>
# Sortie : <dossier>/candidate-ready/Raster Upscale.app, final-receipt.json,
#          build-state.json et build.log. Le worktree reste dans <dossier>/checkout ;
#          le retirer ensuite avec `git worktree remove <dossier>/checkout`.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PYTHON="${RASTER_UPSCALE_PYTHON:-$REPO/.venv/bin/python}"

refuse() {
  echo "build-candidate: $*" >&2
  exit 2
}

[[ $# -ge 1 && $# -le 2 ]] || refuse "usage : build-candidate.sh <révision> [<dossier de travail>]"
COMMIT="$(git -C "$REPO" rev-parse --verify --quiet "$1^{commit}")" \
  || refuse "révision inconnue : $1"
SHORT="${COMMIT:0:7}"
WORK="${2:-$REPO/output/candidates/$SHORT-$(date -u +%Y%m%dT%H%M%SZ)}"
# Absolu : le build s'exécute depuis le worktree, où un chemin relatif ne vaut plus.
[[ "$WORK" == /* ]] || WORK="$PWD/$WORK"
[[ ! -e "$WORK" ]] || refuse "le dossier de travail existe déjà : $WORK"
[[ -x "$PYTHON" ]] || refuse "Python introuvable : $PYTHON"

# `node_modules` et le .venv viennent du dépôt principal : ils ne valent pour la
# révision que si ses lockfiles sont identiques à ceux du dépôt principal.
for lockfile in app/package-lock.json uv.lock; do
  [[ -f "$REPO/$lockfile" ]] || refuse "$lockfile absent du dépôt principal"
  if ! git -C "$REPO" show "$COMMIT:$lockfile" 2>/dev/null | cmp -s - "$REPO/$lockfile"; then
    refuse "$lockfile de $SHORT diffère du dépôt principal ; dépendances non reproductibles"
  fi
done
[[ -d "$REPO/app/node_modules" ]] || refuse "app/node_modules absent ; lancer npm ci dans app/"
[[ -d "$REPO/corpus/smoke-v0.2" ]] || refuse "corpus/smoke-v0.2 absent du dépôt principal"

corpus_manifest() {
  (cd "$1" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256) \
    | shasum -a 256 | awk '{print $1}'
}
repo_status() {
  git -C "$REPO" status --porcelain | shasum -a 256 | awk '{print $1}'
}

CHECKOUT="$WORK/checkout"
READY="$WORK/candidate-ready"
mkdir -p "$WORK"
STARTED="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
REPO_STATUS_BEFORE="$(repo_status)"
git -C "$REPO" worktree add --detach "$CHECKOUT" "$COMMIT"
# Copie, pas lien : `node_modules/` n'ignore que les dossiers, un lien rendrait l'arbre modifié.
ditto "$REPO/app/node_modules" "$CHECKOUT/app/node_modules"
mkdir -p "$CHECKOUT/corpus"
ditto "$REPO/corpus/smoke-v0.2" "$CHECKOUT/corpus/smoke-v0.2"
DEMO_ORIGINAL="$(corpus_manifest "$REPO/corpus/smoke-v0.2")"
[[ "$(corpus_manifest "$CHECKOUT/corpus/smoke-v0.2")" == "$DEMO_ORIGINAL" ]] \
  || refuse "la copie du corpus de démo diffère de l'original"
[[ -z "$(git -C "$CHECKOUT" status --porcelain)" ]] \
  || refuse "le worktree n'est pas propre avant le build"

# La révision construite peut précéder R17-01 : le contournement est appliqué ici,
# et build-app.sh ne le duplique pas s'il le connaît déjà.
# shellcheck source=rust-toolchain-workarounds.sh
source "$REPO/scripts/macos/rust-toolchain-workarounds.sh"
raster_apply_rust_workarounds "$CHECKOUT/app/src-tauri"

BUILD_START="$(date +%s)"
set +e
(
  cd "$CHECKOUT"
  RASTER_UPSCALE_PYTHON="$PYTHON" PYTHONPATH="$CHECKOUT/src" bash scripts/macos/build-app.sh
) 2>&1 | tee "$WORK/build.log"
BUILD_EXIT="${PIPESTATUS[0]}"
set -e
BUILD_SECONDS="$(($(date +%s) - BUILD_START))"
[[ "$BUILD_EXIT" == 0 ]] || { echo "build-app.sh a échoué ($BUILD_EXIT)" >&2; exit "$BUILD_EXIT"; }

BUNDLE_DIR="$CHECKOUT/app/src-tauri/target/release/bundle/macos"
mkdir -p "$READY"
ditto "$BUNDLE_DIR/Raster Upscale.app" "$READY/Raster Upscale.app"
cp "$BUNDLE_DIR/Raster Upscale.final-receipt.json" "$READY/final-receipt.json"
codesign --verify --deep --strict "$READY/Raster Upscale.app"

"$PYTHON" - "$WORK/build-state.json" "$READY" "$COMMIT" "$STARTED" "$BUILD_SECONDS" \
  "$DEMO_ORIGINAL" "$(corpus_manifest "$CHECKOUT/corpus/smoke-v0.2")" \
  "$(corpus_manifest "$READY/Raster Upscale.app/Contents/Resources/corpus/smoke-v0.2")" \
  "$(git -C "$CHECKOUT" status --porcelain | wc -l | tr -d ' ')" \
  "$REPO_STATUS_BEFORE" "$(repo_status)" <<'PY'
import hashlib
import json
import os
import sys
from pathlib import Path

state, ready, commit, started, seconds = sys.argv[1:6]
demo_original, demo_copy_after, demo_bundled, checkout_dirty = sys.argv[6:10]
repo_before, repo_after = sys.argv[10:12]
app = Path(ready) / "Raster Upscale.app"
receipt = json.loads((Path(ready) / "final-receipt.json").read_text(encoding="utf-8"))
identity = json.loads((app / "Contents/Resources/raster-bundle-identity.json").read_text(encoding="utf-8"))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


app_sha = sha(app / "Contents/MacOS/raster-upscale-evidence-app")
helper_sha = sha(app / "Contents/Helpers/Raster Runtime.app/Contents/MacOS/raster-upscale-sidecar")
payload = {
    "status": "built",
    "driver": "scripts/macos/build-candidate.sh",
    "source_commit": commit,
    "started_at_utc": started,
    "build_seconds": int(seconds),
    "toolchain": {
        "rustc": os.environ["RASTER_UPSCALE_RUSTC_VERSION"],
        "rust_workaround_flags": os.environ["RASTER_UPSCALE_RUST_WORKAROUND_FLAGS"] or None,
        "rustflags": os.environ.get("RUSTFLAGS") or None,
    },
    "lockfiles_match_main_repository": ["app/package-lock.json", "uv.lock"],
    "demo_corpus_manifest_sha256": demo_original,
    "demo_copy_unchanged_after_build": demo_copy_after == demo_original,
    "bundled_demo_matches_original_bytes": demo_bundled == demo_original,
    "checkout_still_clean": checkout_dirty == "0",
    "main_repository_status_unchanged": repo_before == repo_after,
    "candidate_app_sha256": app_sha,
    "candidate_helper_sha256": helper_sha,
    "copy_hashes_match_final_receipt": (
        app_sha == receipt["frontend"]["sha256"] and helper_sha == receipt["helper"]["sha256"]
    ),
    "copy_codesign_verified": True,
    "build_identity": receipt.get("build_identity"),
    "bundle_identity_matches_receipt": identity.get("build_identity") == receipt.get("build_identity"),
    "receipt_git_head": receipt["git_head"],
    "receipt_git_dirty": receipt["git_dirty"],
}
Path(state).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(json.dumps(payload, indent=2, ensure_ascii=False))
failed = [
    key
    for key in (
        "demo_copy_unchanged_after_build",
        "bundled_demo_matches_original_bytes",
        "checkout_still_clean",
        "main_repository_status_unchanged",
        "copy_hashes_match_final_receipt",
        "bundle_identity_matches_receipt",
    )
    if not payload[key]
] + (["receipt_git_head"] if payload["receipt_git_head"] != commit else []) + (
    ["receipt_git_dirty"] if payload["receipt_git_dirty"] else []
)
if failed:
    sys.exit("build-candidate: contrôles après build en échec : " + ", ".join(failed))
PY
echo "candidate prête : $READY"
