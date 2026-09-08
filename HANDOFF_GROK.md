# Reprise Cursor / Grok 4.6 — Raster Upscale

Passage de relais préparé le **6 septembre 2026**. Ce document guide la reprise, sans prétendre
configurer le modèle de Cursor. Le propriétaire choisit Grok 4.6 dans son environnement.
L'ancien handoff est [archivé](docs/archive/HANDOFF_GROK_2026-08-15.md) : ses instructions
« CLI uniquement », « ne pas commencer Tauri » et « CUDA avant Mac » ne sont plus actives.

## 1. Mission et ordre de lecture

Continuer une application **déjà utilisable sur macOS**, entièrement locale : dépôt d'image,
réglages, traitement, comparaison et livraisons vérifiables. Ne pas reconstruire l'interface,
le contrôleur ou le laboratoire. Le premier run Lanczos native16 (R2) est `c60fb22`. R3 est commité (`c18c01c`,
E2E `7c2b105`, pont TIFF16 `9213335`) et poussé sur
`codex/macos-local-workflow`. Le gate local, un E2E d’annonce 8 bits
(source 16 bits simulée) et un rebuild `.app` ad hoc (sidecar sans
réparation) sont verts. React Doctor reste 76/100. Le pont Tauri exécute un
TIFF16 Lanczos vérifié (`run_upscale_blocking`) ; un clic dans l’`.app`
empaquetée n’est pas encore une preuve UI. R4 est mesuré :
[docs/r4-bakeoff-results.md](docs/r4-bakeoff-results.md). **Non retenu**
pour un slot conservateur en plus de Lanczos ; **preuves insuffisantes**
pour un ranking perçu. Pas de p95 ni de Topaz. Le p50 warm SeedVR2 n’a
pas été obtenu. R5 est cartographié
([docs/r5-per-image-contract.md](docs/r5-per-image-contract.md)) et le
schéma batch v7 est en place (héritage vs override hashé). L’UI Lanczos
d’override `sharpening` par image est branchée sur `--item-param`. CLI
`--item-geometry` pose un facteur 2×/4× hors `plan_hash`. La file macOS
expose une case d’échelle par image (l’autre facteur 2×/4×) pour tous
les moteurs. `--item-format` et `--item-model` posent un overlay de
livraison ou de moteur hors `plan_hash` : le format distinct s’exécute ;
un moteur distinct est enregistré mais **pas exécuté** (l’item échoue
explicitement). Les 200 inférences ne font pas partie de cette tranche.
L’ordonnancement 200 items légers (skip + Lanczos, hors SeedVR2) est en
place. La reprise d’un overlay format ou géométrie ne mute pas le
`plan_hash` d’enveloppe. Ne pas enchaîner R6–R7 comme déjà joués.

Lire dans cet ordre :

1. ce document, puis l'état Git réel, avant toute modification ;
2. [roadmap active, §7](docs/ROADMAP_AI_EFFORT_MACOS_LINUX.md#7-reprise-active--cursor--grok-46)
   pour les lots R0–R7, leurs dépendances et leurs critères de sortie ;
3. [STATUS.md](STATUS.md), notamment les entrées AE9.3 et AE9.4 en fin de document ;
4. [contrat de précision](docs/precision-contract.md), [contrat native16](docs/native16-conversion.md),
   [couleur](docs/color-pipeline.md), [livraisons multiples](docs/multiple-deliveries.md) ;
5. [application macOS](app/README.md) et [runtime embarqué](docs/macos-runtime-startup.md).

Hiérarchie : code/tests et preuves datées pour les faits ; roadmap active pour les priorités ;
roadmap Terra/Luna et documents d'août pour les contraintes scientifiques et l'histoire.
Les préfixes AE restent stables. R0–R7 découpent la reprise, pas une seconde roadmap produit.
Le bloc généré de STATUS vient de `docs/roadmap-state.yaml` : ne pas l'éditer à la main.
R0, R1, R2 et R3 (câblage + gate + pont TIFF16) sont faits. La suite E2E
historique est verte. Un clic TIFF16 dans l’`.app` empaquetée n’est pas
prouvé. R4 qualité n=1 et timings Lanczos/RealPLKSR sont documentés ;
le p50 SeedVR2 warm n’est pas publié (scratch worker hors `run_directory`,
corrigé ensuite). R5 : contrat par image avant UI
([docs/r5-per-image-contract.md](docs/r5-per-image-contract.md)) ; schéma
`user-batch` v7 (héritage vs override). CLI `--item-param` et case
Lanczos par image dans la file macOS. L’ordonnancement 200 items légers
(Lanczos, collisions en skip, un override isolé) est couvert. CLI
`--item-geometry item-000001:scale=4` (hors `plan_hash`) est en place.
La file macOS expose une case d’échelle par image branchée sur ce flag.
CLI `--item-format` / `--item-model` et l’UI correspondante sont en
place ; un moteur d’item distinct reste enregistré, pas exécuté.
La reprise d’une file avec overlay format ou géométrie garde le
`plan_hash` d’enveloppe : l’identité source est revérifiée ; les
destinations overlay restent dans `batch.json`, pas dans l’empreinte.

## 2. État exact à la remise

| Élément | Fait vérifié, pas promesse |
| --- | --- |
| Dossier local | `/Volumes/Dev/Code/ChatGPT-Upscale_Lab` |
| Branche | `codex/macos-local-workflow` |
| Dernier commit local | `git log -1` |
| Travail non committé | `git status --short` |
| Publication | branche `codex/macos-local-workflow` |
| Versions | cœur `0.5.0`, app/Tauri `0.1.0` ; divergence connue, pas à masquer |
| Plateforme qualifiée ici | Mac arm64 de développement ; signature ad hoc, pas notarisation |

**Cursor sur ce même dossier verra les changements non committés. Un clone GitHub ne les
contiendra pas.** Ne pas recommencer AE9.4.3 ou R1 à partir de `c4f3a92` sans récupérer le
travail local. Ne pas faire de reset, clean, stash global, checkout destructif ou pull aveugle.
Un éventuel push nécessite de résoudre l'autorisation et la confiance du dépôt ; ne pas
contourner le refus par une autre URL, un ZIP, un outil ou un autre agent.

Inventorier notamment les nouveaux fichiers avant un commit :

- `src/raster_upscale/image/{native,tiff16,conversion16}.py` ;
- `src/raster_upscale/contracts/precision.py` ;
- `tests/test_tiff16.py`, `tests/test_native16_conversion.py`, `tests/test_precision_contract.py` ;
- `docs/native16-conversion.md`, `docs/precision-contract.md`, ce handoff et son archive.

Les autres changements attendus touchent `png16.py`, `precision.py`, `cli_commands/exports.py`,
`pyproject.toml`, `uv.lock`, les deux scripts de validation/build, l'aide CLI et les docs.
`git status --short` reste l'inventaire autoritatif : préserver toute modification supplémentaire.

## 3. Acquis et limites à ne pas confondre

- UI macOS : dépôt, dimensions, presets, comparaison 1:1, `Espace + glisser`, audition ROI,
  file reprenable, Bibliothèque et livraisons multiples existent. Les réglages par image
  et la qualification complète de la release ne sont pas terminés.
- Lanczos est déterministe. SeedVR2 MLX/Metal est une voie créative expérimentale ; les
  smokes historiques ne prouvent pas une supériorité universelle sur Topaz.
- AE9.4.0–.2 : protections contre la perte silencieuse 16→8 bits, PNG natif uint16,
  filtrage planaire float32, TRC ICC float64 et alpha prémultiplié.
- AE9.4.3 local : conversion PNG/TIFF native16 vérifiée, ICC conservé, orientations et
  alpha associé normalisés, publication exclusive avec reçu distinct. Pas de run IA,
  d'indexation Bibliothèque, de reprise après crash ni de réglage GUI pour cette commande.
- AE9.4.4 / R1 : contrat et matrice de précision, tests négatifs, identité d'exécution
  distincte du dtype neuronal.
- AE9.4.5 / R2 : Lanczos native16 est **exécutable**. Master PNG/TIFF uint16 relu
  nativement. Livraisons lossless v2. Workers, JPEG/WebP et files multi restent 8 bits.
- AE9.4.6 / R3 : le formulaire Upscale existant admet une source 16 bits Lanczos PNG/TIFF,
  avec préflight profondeur/ICC et un aperçu écran annoncé comme 8 bits. Les reçus
  `native16-conversion` ne sont pas des runs de Bibliothèque. Gate local Portly
  `tmp_16900255` : **983 pytest** / 2 skips, couverture **83,63 %**, **55 Rust**,
  Vitest+build frontend verts. E2E Playwright existant : **16 passed** (Portly
  `tmp_8a3742d7`, navigateurs déjà présents dans `~/Library/Caches/ms-playwright`).
  Cette suite ne joue pas le dépôt TIFF16 natif. React Doctor 76/100
  (`tmp_ee68554b`). `.app` ad hoc reconstruite (`tmp_0eaea873`). Pont
  TIFF16 `9213335` : `run_upscale_blocking` sur un TIFF16 synthétique,
  pas un clic bundle.
- R4 / AE6 : fetch RealPLKSR Nomos CC-BY-4.0, trois cas n=1, timings
  Lanczos/RealPLKSR. Décision **non retenu** pour un slot conservateur ;
  **preuves insuffisantes** pour un ranking perçu. Détail :
  [docs/r4-bakeoff-results.md](docs/r4-bakeoff-results.md).
- Les chemins habituels batch/benchmark/campagne restent limités à 8 bits.
  **Ne jamais supprimer leur garde globalement pour rendre un test vert.**
- Préserver les octets ICC n'est ni convertir vers un profil cible, ni gérer tous les profils,
  ni garantir l'affichage wide gamut. Une TRC inversée n'est pas une reconstruction de lumière
  de scène. Un TIFF de sortie 16 bits ne prouve pas une inférence neuronale 16 bits.
- TIFF natif : 16,78 MP maximum, 256 MiB/fichier, codecs et profils bornés ; RAW/DNG/HEIC,
  piles et CMYK hors contrat. `tifffile==2026.3.3` conserve Python 3.11 ; ses avertissements
  avec NumPy 2.5 restent visibles. Ne pas mettre les dépendances à jour sans requalification.

## 4. Preuves disponibles au départ

- Gate complet AE9.4.3 : **957 Python**, 2 skips autorisés, couverture **83,56 %**, 152
  avertissements ; **53 Rust**, **121 Vitest**, Ruff/mypy et vérifications des générés verts.
- Les 152 avertissements sont 148 dépréciations tifffile/NumPy et quatre avertissements
  Pillow BigTIFF existants. Les deux skips concernent la normalisation Unicode du volume
  et l'absence de Python 3.10 pour un worker optionnel ; aucun skip arbitraire à ajouter.
- Bundle final : signatures strictes vérifiées, trois démarrages par le vrai contrôleur Rust
  en 1,12 / 0,38 / 0,40 seconde sans réparation. Huit conversions native16 et quatre refus
  des chemins habituels testés contre son helper signé.
- Les 16 E2E navigateur et la revue UI datent d'AE9.3.2 ; **pas de nouvelle preuve visuelle
  pour AE9.4.3**. Dernier React Doctor documenté : 76/100, 35 avertissements.
- Ces tests de conversion embarquée portent sur de petites images synthétiques. Aucune
  qualification grandes images, Linux/Intel, compte Mac neuf ou qualité IA ajoutée ici.

Bundle local, régénérable et non versionné :
`app/src-tauri/target/release/bundle/macos/Raster Upscale.app`.
Les logs Portly peuvent expirer ; le successeur doit conserver ses propres sorties et
identifier le commit ou le diff exact testé, sans présenter ces nombres comme un nouveau run.

## 5. Runbook local pour Cursor

Avant de travailler, lire les instructions applicables de l'environnement. Sur ce Mac,
**Portly supervise serveurs persistants, builds, tests et génération**. Ne pas remplacer les
serveurs d'autres projets ni installer une nouvelle infrastructure distante.

```bash
git status --short
git branch --show-current
git log -5 --oneline
git diff --stat
git diff --check
portly status
```

Depuis la racine, un job temporaire renvoie un identifiant immédiatement :

```bash
portly temp 'scripts/check-local.sh' --path "$PWD" --name 'Raster source gate' --timeout 20m
# Remplacer JOB_ID par l'identifiant réellement renvoyé :
portly logs JOB_ID --tail 30
portly wait JOB_ID
```

Ne pas relancer un job encore actif parce qu'un appel d'observation a expiré. Ne pas éditer
un script ou les sources pendant leur validation ; un ancien gate a dû être rejoué à cause
d'un script shell modifié en cours d'exécution. Avec un agent interactif, préférer une lecture
des logs à une attente bloquante longue.

Commandes supplémentaires, à lancer chacune dans un job temporaire Portly :

| Portée modifiée | Commande / preuve |
| --- | --- |
| Documents de reprise | `.venv/bin/python scripts/generate_roadmap_state.py --check` et `git diff --check` |
| CLI ou schémas | générateurs existants de l'aide, des snapshots et JSON schemas ; vérifier le diff, ne pas écrire les générés à la main |
| Interface | `npm --prefix app run test:e2e`, React Doctor selon les instructions disponibles et inspection native clair/sombre/clavier |
| Runtime / dépendances | `scripts/macos/build-app.sh`, puis qualification contre le helper final signé |
| Artefact de release Python | `scripts/release-local.sh` selon son contrat, pas de version/tag inventé |

`scripts/check-local.sh` inclut le gate frontend, Rust et Python, mais **pas** les E2E,
React Doctor ou la validation visuelle native. Un test navigateur ne remplace pas les dialogues,
permissions, relance et imports réels de l'application empaquetée.

La variable `RASTER_TEST_SIDECAR` permet de rejouer les tests CLI contre le helper final :

```bash
portly temp 'RASTER_TEST_SIDECAR="app/src-tauri/target/release/bundle/macos/Raster Upscale.app/Contents/Helpers/Raster Runtime.app/Contents/MacOS/raster-upscale-sidecar" .venv/bin/python -m pytest tests/test_native16_conversion.py -k real_cli_converts' --path "$PWD" --name 'Raster bundled native16' --timeout 5m
```

Ne pas installer la `.app` à la place d'une version utilisée sans vérifier la cible. L'automatisation
native a connu des attentes anormalement longues : borner l'essai et garder une validation
manuelle manquante explicite au lieu de fabriquer une capture ou une preuve de clic.

## 6. Limites d'autonomie

Travail local et tests bornés autorisés par la mission de reprise ; un lot à la fois.
Pas de GitHub Actions, GPU distant, achat, upload d'images, poids distribués ou téléchargement
de modèle implicite. Les environnements cœur, MLX/MFLUX et PiSA restent isolés. Sur macOS,
pas de RTX 4080/CUDA ; temps et mémoire restent séparés des résultats Windows/Linux.

Demander une décision pour : licence/acquisition de poids, images privées ou corpus externe,
vrais exports Topaz et évaluateurs, Developer ID/notarisation, machine Linux ou permission
GitHub manquante. L'absence de Topaz ne bloque pas les corrections locales indépendantes.
Ne jamais remplacer un refus de permission par une autre voie de publication.

## 7. Prompt à coller dans Cursor

```text
Tu reprends Raster Upscale avec Grok 4.6. Lis HANDOFF_GROK.md, la section 7 de
docs/ROADMAP_AI_EFFORT_MACOS_LINUX.md, docs/precision-contract.md et STATUS.md.
Vérifie l'état Git avant tout changement. Le dernier commit connu avant R3
était `c60fb22` (R2). Préserve le travail local et tout autre diff ; ne fais
ni pull aveugle, reset, ni contournement du refus de push.
R3 (formulaire native16) est commité (`c18c01c`, E2E `7c2b105`, pont TIFF16
`9213335`) et poussé. Un clic TIFF16 dans l’`.app` n’est pas une preuve UI.
R4 est mesuré (`docs/r4-bakeoff-results.md`) : **non retenu** pour un
slot conservateur. Le p50 SeedVR2 n’est pas publié. R5 commence par
`docs/r5-per-image-contract.md` : schéma par image avant l’UI, v6 figé.
Ne pas relancer 7B, PiSA, Real-ESRGAN ni 200 inférences neurales. Ne pas
enchaîner R6–R7.
Réutilise Native16Image / resize_native16 / codecs PNG-TIFF ; inclus
precision_identity_sha256 dans les clés de cache. L'interface Tauri existe déjà :
ne la reconstruis pas. Utilise Portly pour les tests/builds sur ce Mac. Aucun job
GitHub, téléchargement de modèle, GPU distant ou upload implicite. macOS n'a pas
de RTX 4080. Pas d'allégation Topaz sans preuves communes. Après le lot, donne le
diff, les commandes et résultats effectivement obtenus, les limites et la prochaine
action ; mets à jour les docs. Ne déclare pas toute la roadmap terminée.
```
