# G25 — Installation, désinstallation et signature (préparation)

Préparation seulement. **Aucune publication, aucun achat, aucune notarisation.**
Le 11 septembre 2026, `security find-identity -v -p codesigning` sur l’hôte de
développement a renvoyé **0 identité valide**. La procédure Developer ID / notary
reste rédigée pour quand une identité **déjà présente** dans le trousseau sera
choisie par le propriétaire. Ce n’est pas un feu vert de distribution.

Dépendances : G18 (matrice) et G19 (paquet ad hoc). G20 (geste natif
dépôt→livrer) reste **ouvert** et n’est pas remplacé par ce dossier.

## Ce qui est installé

Le livrable local est le paquet G19, gitignoré :

```text
app/src-tauri/target/release/bundle/macos/Raster Upscale.app
```

| Champ | Valeur |
| --- | --- |
| Identifiant | `dev.wocfr.raster-upscale-evidence` |
| Signature actuelle | ad hoc (`Signature=adhoc`, `TeamIdentifier` unset) |
| SHA-256 binaire app | `553ddb2a9fcc0d025d9020e78d43062e21ef19993cd3ddee7ca4f04801afb262` |
| CDHash app | `37e506efec9e3a2dc1d8ad8da12d3939d576b4cc` |
| Architectures qualifiées ici | arm64 (hôte M4) |
| Intel / compte neuf / autre Mac | non testés |

Copier le `.app` vers `/Applications` est une décision du propriétaire. Ce n’est
pas requis pour développer. Ne pas lancer `scripts/release-local.sh` pour «
installer » l’app : c’est une roue Python.

Vérifier le paquet sans le modifier :

```bash
scripts/macos/inspect-local-bundle.sh
```

## Carte des données

Quatre objets restent distincts ([guide](GUIDE_UTILISATEUR.md)).

| Objet | Emplacement | Désinstallation de l’app |
| --- | --- | --- |
| **Résultat** | Dossier de destination **choisi** (Bureau, Images, etc.) | **Préservé** |
| **Preuve** | `.raster-upscale-evidence` **à côté** de cette destination | **Préservé** |
| **Aperçu écran** | `~/Library/Caches/dev.wocfr.raster-upscale-evidence/comparison-previews-v1` | Peut être vidé (cache) |
| **Poids** | `~/Library/Caches/Raster_Upscale/models` (surcharge `RASTER_UPSCALE_MODEL_DIR`) | Optionnel ; jamais dans un livrable |

Chrome d’app (raccourcis, pas des photos) :

| Chemin | Rôle |
| --- | --- |
| `~/Library/Application Support/dev.wocfr.raster-upscale-evidence/` | État local Tauri : `desktop-controller-v1`, `latest-upscale-run-v1.json`, `commercial-challenge-imports-v1` |
| `~/Library/Caches/dev.wocfr.raster-upscale-evidence/` | Aperçus `comparison-previews-v1`, auditions `roi-auditions-v1` |
| `localStorage` WebView | Guide first-run, mode Simple/Lab, dernière file, dernière comparaison, presets de livraison |

Oublier un raccourci dans l’UI n’efface que ces pointeurs. Ce n’est pas une
désinstallation.

## Désinstallation qui préserve les livrables

Ordre sûr, **sans** `sudo`, **sans** vider le dossier de destination :

1. Quitter Raster Upscale (menu **Raster Upscale → Quitter**). Vérifier qu’aucun
   processus `raster-upscale-evidence-app` / `raster-upscale-sidecar` ne reste.
2. Retirer le `.app` (in-tree **ou** `/Applications/Raster Upscale.app` s’il a
   été copié). Ne pas toucher aux PNG/TIFF déjà écrits.
3. Optionnel — chrome seulement :
   - `~/Library/Application Support/dev.wocfr.raster-upscale-evidence`
   - `~/Library/Caches/dev.wocfr.raster-upscale-evidence`
4. Optionnel — **poids** seulement, si tu veux libérer le cache modèles :
   `~/Library/Caches/Raster_Upscale/models`
5. **Ne pas** supprimer `.raster-upscale-evidence` à côté des photos.
6. **Ne pas** conseiller `rm -rf` sur `~/Pictures`, le Bureau, ou un dossier
   nommé « output » sans lecture du contenu.

Une mise à jour locale = reconstruire avec `scripts/macos/build-app.sh` (ou
remplacer le `.app`). Les livrables et preuves déjà écrits restent. Les
raccourcis `localStorage` peuvent survivre si le WebView conserve le même
identifiant.

## Signature : ad hoc maintenant, Developer ID plus tard

Aujourd’hui le build signe ainsi (G19) :

```bash
codesign --force --deep --sign - "$BUNDLE"
codesign --verify --deep --strict "$BUNDLE"
```

C’est **exactement** une signature ad hoc. Gatekeeper peut exiger un clic droit
→ Ouvrir sur un compte qui n’a jamais vu ce binaire. Ce n’est pas une
notarisation.

Quand une identité **déjà installée** apparaîtra (`security find-identity -v -p
codesigning` doit lister un `Developer ID Application: …`) :

1. Le propriétaire confirme l’identité (Team ID) **sans** en acheter une pendant
   ce lot.
2. Remplacer `-` par l’identité, conserver `--deep` et `--force` uniquement si
   le reçu le justifie, puis `codesign --verify --deep --strict`.
3. Notarisation (`notarytool`, staple) : **hors de ce lot** tant qu’aucun compte
   Apple payant n’est autorisé. Pas d’Action GitHub, pas d’upload.

`scripts/macos/inspect-local-bundle.sh` refuse `--notarize`, `--staple`,
`--publish` et `notarytool`.

## Dossier de validation (compte neuf / autre Mac)

À remplir **sur la machine cible**, pas à inventer depuis le Mac de
développement :

- [ ] Copie du `.app` (USB, `ditto`, pas une Release GitHub).
- [ ] SHA-256 du binaire `Contents/MacOS/raster-upscale-evidence-app` identique
      au [reçu G19](G19_BUILD_RECEIPT_2026-09-09.md).
- [ ] `codesign --verify --deep --strict` vert.
- [ ] Premier lancement **offline** (Wi‑Fi off) : Lanczos, pas de réparation
      runtime, pas de `.venv`.
- [ ] Un PNG 160×120 → livrable 320×240 + `.raster-upscale-evidence` à côté.
- [ ] Retrait du `.app` : le livrable et la preuve restent.
- [ ] Intel / compte neuf : case **non cochée** jusqu’à ce que ce Mac existe.

G20 (même hôte, mode Simple, souris, fenêtre au premier plan) reste la preuve
manquante du geste dépôt→fichier sur **ce** paquet.

## Hors périmètre

Publication, GitHub Releases, GitHub Actions, achat de certificats, notarisation,
Linux, Intel, VoiceOver sur le paquet, claim Topaz, incrément `0.5.0` / `0.1.0`.
