# Contournements connus de la chaîne Rust, partagés par build-app.sh et build-candidate.sh.
# Fichier à sourcer, pas à exécuter.
#
# rustc 1.97.1 / LLVM 22.1.6 sur macOS : le strip des macros échoue avec Mach-O
# « mis-aligned LINKEDIT string pool » (rust-lang/rust#157750, llvm/llvm-project#203678).
# On garde les symboles (`-C strip=none`) ; observé le 17 et le 28 octobre 2026.
RASTER_RUST_STRIP_AFFECTED_VERSIONS=("1.97.1")
RASTER_RUST_STRIP_FLAGS="-C strip=none"

# Affiche les drapeaux à ajouter pour une sortie de `rustc --version`, ou rien.
raster_rust_workaround_flags() {
  local version affected
  version="$(awk '{print $2}' <<<"$1")"
  for affected in "${RASTER_RUST_STRIP_AFFECTED_VERSIONS[@]}"; do
    if [[ "$version" == "$affected" ]]; then
      echo "$RASTER_RUST_STRIP_FLAGS"
      return 0
    fi
  done
}

# Lit le rustc que cargo utilisera dans le dossier donné (overrides rustup compris),
# complète RUSTFLAGS sans doublon et exporte ce qui est appliqué, pour les reçus.
raster_apply_rust_workarounds() {
  local crate_dir="$1" flags
  RASTER_UPSCALE_RUSTC_VERSION="$(cd "$crate_dir" && rustc --version)"
  flags="$(raster_rust_workaround_flags "$RASTER_UPSCALE_RUSTC_VERSION")"
  if [[ -n "$flags" && " ${RUSTFLAGS:-} " != *" $flags "* ]]; then
    RUSTFLAGS="${RUSTFLAGS:+$RUSTFLAGS }$flags"
    export RUSTFLAGS
  fi
  RASTER_UPSCALE_RUST_WORKAROUND_FLAGS="$flags"
  export RASTER_UPSCALE_RUSTC_VERSION RASTER_UPSCALE_RUST_WORKAROUND_FLAGS
}
