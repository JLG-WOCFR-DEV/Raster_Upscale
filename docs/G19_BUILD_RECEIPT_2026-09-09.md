# Reçu G19 — build Mac local du 9 septembre 2026

Paquet **local**, identifié, non publié. Signature **ad hoc** uniquement
(`codesign --sign -`). Ce n’est ni une notarisation, ni une Developer ID,
ni une candidate gelée : les numéros restent cœur `0.5.0` et app `0.1.0`.

## Source et commande

| Champ | Valeur |
| --- | --- |
| Branche | `codex/macos-local-workflow` |
| HEAD | `c7457f77ea38b85162ecd2ebf42e084cdaec97cf` |
| Worktree au build | propre (`git status --short` vide) |
| Commande | `scripts/macos/build-app.sh` depuis `/Volumes/Dev/Code/ChatGPT-Upscale_Lab` |
| Durée | 859435 ms (~14 min 19 s), exit 0 |
| PyInstaller (build seulement) | 6.22.2 dans `.venv` |
| Cœur / helper Info.plist | `0.5.0` |
| App / `CFBundleShortVersionString` | `0.1.0` |
| Architecture | `aarch64-apple-darwin` · Mach-O thin **arm64** |
| Hôte | macOS 26.6.2 (25G83), Darwin arm64, Apple M4 |
| Python du helper | 3.12.13 embarqué (pas `.venv`) |

Le `.venv` sert **uniquement** à PyInstaller. Le paquet final n’en dépend pas
(preuve : helper extrait hors du dépôt, `PATH` sans `.venv`, exécutable hors
`.venv`, `source_mode=installed-package`).

Ne pas lancer `scripts/release-local.sh` pour ce lot : c’est une roue Python,
et il refuse un worktree sale. Aucune GitHub Action.

## Paquet

Chemin (artefact gitignoré, non committé) :

`app/src-tauri/target/release/bundle/macos/Raster Upscale.app`

| Élément | Valeur |
| --- | --- |
| Taille du `.app` | 79 Mo |
| Helper `Raster Runtime.app` | 63 Mo |
| Identifiant app | `dev.wocfr.raster-upscale-evidence` |
| Identifiant helper | `dev.wocfr.raster-upscale-runtime` |
| Layout helper | `Contents/MacOS` + `Frameworks` + `Resources` (pas d’extraction one-file) |
| Ressources cœur | `Resources/raster_upscale/` (manifests, métriques, reporting) |

### Hashes SHA-256

| Objet | SHA-256 |
| --- | --- |
| Binaire app `Contents/MacOS/raster-upscale-evidence-app` | `553ddb2a9fcc0d025d9020e78d43062e21ef19993cd3ddee7ca4f04801afb262` |
| Helper signé `…/raster-upscale-sidecar` | `deab0e1f9cd421c9afa9efd49b428022887184fa68408c25997b61b59c19f6a5` |
| Digest de l’arbre (427 fichiers, `find` + `shasum -a 256` trié, puis hash de cette liste) | `22ae7eb56ef9325bfe25b4019a997c2a50402fa7c168cc88b6195f528c6d270b` |

Le Mach-O du helper dans `app/src-tauri/binaries/` **diffère** après
`codesign --force --deep --sign -` du paquet : c’est attendu. Citer le helper
**embarqué et signé**.

### Signature (exactement)

```text
codesign --force --deep --sign - "$BUNDLE"
codesign --verify --deep --strict "$BUNDLE"
```

| | App | Helper |
| --- | --- | --- |
| `Signature` | `adhoc` | `adhoc` |
| `flags` | `0x2(adhoc)` | `0x2(adhoc)` |
| `TeamIdentifier` | not set | not set |
| `CDHash` | `37e506efec9e3a2dc1d8ad8da12d3939d576b4cc` | `99dad50d17c995a80b8724ce366338c5d5615d6b` |
| `CandidateCDHashFull` | `37e506efec9e3a2dc1d8ad8da12d3939d576b4ccd146ffe2cec6c506a943a865` | `99dad50d17c995a80b8724ce366338c5d5615d6be4b08b64a7bf78d5755893dc` |

`codesign --verify --deep --strict` vert sur le paquet in-tree et après
`ditto` vers `/tmp`.

## Tests exigés par G19

### Trois démarrages indépendants, aucune réparation

Filtre Rust contre le helper **déjà relocalisé et signé** :

```bash
RASTER_TEST_SIDECAR="$BUNDLE/Contents/Helpers/Raster Runtime.app/Contents/MacOS/raster-upscale-sidecar" \
  cargo test --locked --manifest-path app/src-tauri/Cargo.toml \
  --lib runtime_controller_starts_without_repair -- --nocapture
```

| Tentative | Durée | Probe |
| --- | --- | --- |
| 1 | 1,170 s | `available`, `protocol_version=1`, `core_version=0.5.0`, `generation=1`, `restart_count=0`, `recovered=false` |
| 2 | 498 ms | idem |
| 3 | 721 ms | idem |

Budget local < 5 s. `test result: ok. 1 passed`. Arrêt typé du contrôleur à
chaque tentative (`shutdown_for_test` + `kill_process_group` si besoin).

### Premier Lanczos + fichier relu

Helper **extrait** hors du dépôt (`ditto` vers `/tmp/g19-verify.*/extracted/`),
environnement `env -i` (`PATH=/usr/bin:/bin:/usr/sbin:/sbin`, `HOME` dédié).

Source 4×3 RGB `(18, 36, 72)` → PNG 8×6. Lot
`20260909t181337z_batch_72c7d3a2`, `status=succeeded`, `succeeded=1`.

| Fichier | SHA-256 |
| --- | --- |
| Source | `2807779645373a499883ce6ba0924f7dc0cc73b0eca1baa17b120f5d3ebe990d` |
| `source-upscaled-2x.png` relu (8×6, RGB) | `d4a7c5d9c89628604e6da3c71b7caa32d39f59426723fb631bd69aa017547720` |

Le smoke du sidecar **avant** assemblage Tauri (Lanczos, native16 TIFF,
contrôleur JSONL, arrêt) est aussi vert dans `build-sidecar.sh`. Les fichiers
temporaires de ce smoke sont détruits ; la preuve ci-dessus est celle du
paquet final.

### Inventaire modèles sans PyTorch embarqué

`raster-upscale models list --json` via le helper extrait :

| id | ready / runtime |
| --- | --- |
| `lanczos` | ready, Pillow, `runtime_available=true` |
| `realesrgan-x4plus-control`, `realplksr-*` | `PyTorch is not installed` |
| SeedVR2 / PiSA-SR | worker externe non configuré |
| AuraSR / OSEDiff / VOSR | worker non configuré |

Aucun fichier `*torch*` / `*pytorch*` dans le helper. `doctor` : `torch=null`,
`cuda_available=false`, `mps_available=false`, `mlx_available=false`.

Métadonnées `spandrel-0.4.2.dist-info` encore présentes (copie d’empreinte de
dépendance, pas le module). `doctor` affiche `spandrel=0.4.2` via
`importlib.metadata` ; ce n’est pas une inférence Spandrel/PyTorch.

### Diagnostic

`doctor --json` sur le helper extrait :

- `executable` = sidecar dans le `.app` extrait (pas `.venv`)
- `source_mode=installed-package` (plus de checkout Git une fois hors du dépôt)
- cache modèles sous le `HOME` isolé, vide

Le même binaire **laissé dans** `target/release/bundle/` voit encore le Git du
worktree (`source_mode=git-checkout`, révision `c7457f7`). C’est l’emplacement
de build, pas une fuite vers `.venv`.

### Arrêt du groupe worker

Les trois probes Rust ferment le contrôleur. Après le Lanczos extrait :
`pgrep raster-upscale-sidecar` → aucun processus.

### Runtime intégré incomplet

`cargo test --lib upscale::tests::resolves_the_ready_to_run_macos_runtime` :
un Helper présent mais sans binaire → erreur « incomplet », pas de Python de
développement ; Helper absent → « absent ».

## Chunk Vite (remesure, pas G22)

Build Tauri de ce lot : `index-rCeJ_KWN.js` **480,90 kB** (gzip 141,84 kB).
Le seuil 500 kB n’a pas été relevé.

## Hors périmètre

- Publication, GitHub Releases, notarisation, Actions
- Intel Mac, compte neuf, archive de sources hors ce worktree
- QA native par clics : [runbook G20](G20_NATIVE_QA_RUNBOOK_2026-09-09.md)
- SeedVR2 / poids
