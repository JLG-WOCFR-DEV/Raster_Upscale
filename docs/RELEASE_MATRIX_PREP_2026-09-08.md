# Préparation G18 — matrice de release (8 septembre 2026)

Préparation seulement. **Aucune version n’est figée, aucun artefact n’est publié.**
H0 (stabilisation B01–B08) reste un préalable pour figer un numéro de candidate Mac.

## Versions actuellement déclarées

| Composant | Fichier | Version lue |
| --- | --- | --- |
| Cœur Python / CLI | `pyproject.toml` | `0.5.0` |
| App npm | `app/package.json` | `0.1.0` |
| Pont Rust / Tauri | `app/src-tauri/Cargo.toml` | `0.1.0` |
| Bundle Tauri | `app/src-tauri/tauri.conf.json` | `0.1.0` |

`raster-upscale version` et le diagnostic runtime exposent le cœur 0.5.0. L’app 0.1.0
n’est pas une preuve de compatibilité avec tous les runtimes (PyInstaller sidecar, `.venv`
de développement, worker MLX externe).

## Politique proposée (à valider avant G19)

1. **Cœur** : SemVer du paquet `raster-upscale`. Changement de schéma de preuve ou de CLI
   machine → mineur au minimum ; rupture de lecture des anciennes preuves → majeur.
2. **App** : version produit distincte jusqu’à H2. Une candidate Mac cite **les deux**
   numéros plus le hash Git et l’architecture.
3. **Sidecar** : même build que l’app ; jamais le `.venv` de développement.
4. **Worker neural** : composant optionnel, versionné par manifeste d’actifs + hash, pas
   par le numéro d’app.
5. Une signature ad hoc n’est pas une notarisation. Une matrice n’est pas un benchmark.

Les numéros lus ci-dessus sont vérifiés par `tests/test_desktop_versions.py` : le trio
npm/Cargo/Tauri doit rester identique, distinct du cœur jusqu’à un gel de candidate.

Mesure G22 (Vite production, 8 septembre 2026) : chunk initial **478,0 kB** (gzip 140 kB)
après extraction paresseuse de la Bibliothèque, contre **588,5 kB** (gzip 176 kB) après File
d’attente/Modèles et **698,9 kB** (gzip 206 kB) avant tout chargement paresseux. Le seuil
Vite 500 kB n’a pas été relevé ; l’avertissement de chunk initial disparaît. Les parcours E2E
sont découpés par surface (`upscale`, `queue`, `library`, `models`, `navigation`) avec le
même helper de guide et les mêmes fixtures, sans copie des jeux de données.

## Matrice à remplir au gel (non remplie ici)

| Chemin | arm64 Mac | Intel Mac | Notes |
| --- | --- | --- | --- |
| Lanczos 8 bits mono-image | à qualifier G20 | non mesuré | Parcours déterministe |
| File Lanczos 8 bits | partiel (overlays) | non mesuré | H1 avant candidate |
| Lanczos native16 mono-image | construit ; QA native ouverte | non mesuré | A00/G20 |
| File native16 | non qualifié | — | A04 |
| SeedVR2 MLX | expérimental | — | Worker externe |
| Linux | — | — | A08/G28 |

## Notes de version attendues (quand H0 sera clos)

Centrer sur comportements et limites : overlays par image, formats, reprise, ce qui n’est
pas exécuté (moteur par item, 200 overlays, native16 batch). Pas de slogan commercial.

## Hors périmètre de cette préparation

Publication, GitHub Releases, notarisation, achat de certificats, GitHub Actions.
G19 exécute un build depuis un état propre **après** décision de version.
