# Préparation G18 — matrice de release (9 septembre 2026)

Préparation seulement. **Aucune version n’est figée, aucun artefact n’est publié.**
H0 (stabilisation des P0 d’intégration) reste un préalable pour figer un numéro de
candidate Mac. Ce fichier actualise l’état connu après A01–A03 et G05–G14 / G17 / G23.
G19 a été exécuté le 9 septembre 2026 depuis `c7457f7` **sans geler** ces
numéros (reçu [G19_BUILD_RECEIPT_2026-09-09.md](G19_BUILD_RECEIPT_2026-09-09.md)).
Il ne remplace pas G20 (QA native du paquet).

## Versions actuellement déclarées

| Composant | Fichier | Version lue |
| --- | --- | --- |
| Cœur Python / CLI | `pyproject.toml` | `0.5.0` |
| App npm | `app/package.json` | `0.1.0` |
| Pont Rust / Tauri | `app/src-tauri/Cargo.toml` | `0.1.0` |
| Bundle Tauri | `app/src-tauri/tauri.conf.json` | `0.1.0` |

`raster-upscale version` et le diagnostic runtime exposent le cœur 0.5.0. L’app 0.1.0
n’est pas une preuve de compatibilité avec tous les runtimes (sidecar PyInstaller, `.venv`
de développement, worker MLX externe).

## Politique proposée (à valider avant une candidate)

1. **Cœur** : SemVer du paquet `raster-upscale`. Changement de schéma de preuve ou de CLI
   machine → mineur au minimum ; rupture de lecture des anciennes preuves → majeur.
2. **App** : version produit distincte jusqu’à H2. Une candidate Mac cite **les deux**
   numéros plus le hash Git et l’architecture (`arm64` ou `x86_64`).
3. **Sidecar** : même build que l’app ; jamais le `.venv` de développement.
4. **Worker neural** : composant optionnel, versionné par manifeste d’actifs + hash, pas
   par le numéro d’app.
5. Une signature ad hoc n’est pas une notarisation. Une matrice n’est pas un benchmark.
6. Une seule version logicielle n’est pas une preuve que Lanczos, native16 et SeedVR2
   partagent le même runtime.

Les numéros lus ci-dessus sont vérifiés par `tests/test_desktop_versions.py` : le trio
npm/Cargo/Tauri doit rester identique, distinct du cœur jusqu’à un gel de candidate.

Mesure G22 (Vite production, 8 septembre 2026) : chunk initial **478,0 kB** (gzip 140 kB)
après extraction paresseuse de la Bibliothèque. Rejeu G19 (9 septembre) :
`index-rCeJ_KWN.js` **480,90 kB** (gzip 141,84 kB). Le seuil Vite 500 kB n’a pas
été relevé.

## Matrice (état connu, pas un gel)

| Chemin | arm64 Mac | Intel Mac | Notes |
| --- | --- | --- | --- |
| Lanczos 8 bits mono-image | construit ; QA native G20 ouverte | non mesuré | Parcours déterministe Simple |
| File Lanczos 8 bits | tests locaux 200 + overlays / formats mixtes ; QA native G20 ouverte | non mesuré | Capacité 200 ; moteur unique par lot |
| Lanczos native16 mono-image | construit ; QA native ouverte | non mesuré | Aperçu écran 8 bits |
| File native16 | non qualifié | — | A04 |
| SeedVR2 MLX | expérimental, worker externe | — | Pas dans le sidecar Lanczos |
| Linux | — | — | A08/G28 |

Guide utilisateur : [GUIDE_UTILISATEUR.md](GUIDE_UTILISATEUR.md).
Préparation install/désinstall (G25) :
[G25_INSTALL_UNINSTALL_2026-09-11.md](G25_INSTALL_UNINSTALL_2026-09-11.md).

## Notes de version attendues (quand une candidate sera gelée)

Centrer sur comportements et limites, sans slogan commercial :

- overlays facteur / format / accentuation par image ; **pas** de moteur par item ;
- formats mixtes relus (G05) ; JPEG + alpha bloqué avant lancement ;
- ordre d’exécution = Monter/Descendre ; identité ≠ ordre ;
- reprise : Relocaliser / Réessayer / Oublier le raccourci seulement ;
- 200 images Lanczos **exécutées** dans les tests locaux, pas une qualification grande image ;
- file native16 et workers uint16 non qualifiés ;
- SeedVR2 expérimental, peut inventer ;
- pas de claim « meilleur que Topaz ».

## Hors périmètre de cette préparation

Publication, GitHub Releases, notarisation, achat de certificats, GitHub Actions.
Ne pas incrémenter `0.5.0` / `0.1.0` ici. G19 a construit depuis cet état identifié
sans décision de candidate ; figer un numéro reste un acte séparé.
