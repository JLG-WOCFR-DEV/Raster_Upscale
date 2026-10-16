# Handoff Grok — Raster Upscale

> **Depuis le 16 octobre 2026, l'ordre des travaux est fixé uniquement par
> [ROADMAP.md](ROADMAP.md).** Ce handoff conserve mandat, contraintes et remises
> historiques ; ses sections « reprise » ne désignent plus le prochain lot.

**Reprise au 26 septembre :** lire d’abord la [livraison Mac actuelle](docs/releases/2026-09-26/RELEASE.md),
ses preuves natives et sa validation. Le paquet est reconstruit avec les sources
actuelles. Ne pas redémarrer les anciens lots M18 déjà traités ni demander de
nouveaux votes sur la finition SDXL arrêtée. Grok 4.7 `low` a préparé la notice
de cette livraison ; la tâche principale a effectué la qualification et la relecture.

## Tranche détails créatifs — 25 septembre 2026

**Avancement :** [worker MPS et lecteur livrés ; 28 sorties pilotes réussies](docs/cd/EXECUTION.md).
Grok 4.7 est disponible via le CLI ; l’autorisation explicite sur les
extraits nécessaires a été reçue, sans images ni secrets. Lire cet
état avant d'exécuter les affectations ci-dessous.

Pour la demande cils/peau et agrandissement latent, lire la
[roadmap CD](docs/ROADMAP_CREATIVE_DETAIL_2026-09-25.md). Elle complète M18.
Grok prend les 8 lots bornés CD-02/04/06/07/09/12/13/14 sur leurs contrats et
dépendances ; prochain défaut `grok-4.7 --reasoning-effort low` via l’accès existant ;
`medium` pour CD-06/12. Consigner modèle/effort acceptés. **Corpus, poids vérifiés,
worker, plan et lecteur sont livrés.** CD-06 a utilisé `grok-4.7-build`, effort demandé
`medium`, puis contrôles parent. CD-05 est produit par la tâche principale ; ne pas
créditer Sol d'une exécution non attestée.
Le propriétaire a arrêté la première lecture à dix fiches pour charge excessive.
[Bilan provisoire](docs/cd/CD-08-partial-pilot.md) : SeedVR2 préféré dans les cinq
comparaisons directes observées. Il a accepté le nouvel essai SeedVR2 puis finition
SDXL 0,10 à taille constante. Huit runs réussis et [quatre paires seulement](docs/cd/CD-08-finish-results.md)
prêtes à lire ; aucun vote pour cette recette, aucune admission. Grok a rédigé
la fiche préalable, modèle `grok-4.7-build`, effort demandé `low`.
**Actualisation du 26 septembre :** les quatre votes du nouvel essai sont
verrouillés et importés. SeedVR2 seul gagne 4/4 sur ensemble, cils et peau.
[Décision](docs/cd/CD-08-finish-decision.md) : arrêter la finition SDXL 0,10,
ne pas lancer les réservés ni intégrer cette recette. Le propriétaire demande
de finir l'app : priorité au paquet Mac actuel et à sa qualification native,
avec Lanczos et SeedVR2 existants. Aucun questionnaire supplémentaire requis.
CD-01/03/08/10 restent à Astra (`high`, sauf CD-03 `xhigh`) ; CD-05/11 à Sol `high`.
Une attente de contrat ne justifie pas d'en improviser un.

Le premier essai latent synthétique ne conclut pas sur les vrais cils ou la peau.
L'objectif créatif autorise des détails plausibles absents de la source ; sa qualité
se juge aussi par préférence humaine, naturel et cohérence du visage. Ne pas
rejeter cette piste sur le seul PSNR/SSIM, ni déclarer un moteur admis sans CD-10.
Ce handoff prépare les reprises ; aucun agent externe n'est lancé automatiquement.

## Reprise produit M18

**Point d'entrée exécutable : [handoff guidé M18 du 18 septembre](docs/HANDOFF_GROK_M18_2026-09-18.md).**
Il contient l'ordre strict, les procédures détaillées pour les crops asynchrones,
le build/signature/helper, l'audition, les tests et le prompt à transmettre.
Commencer par ce document. Les anciens prompts et files G00/G01/R13 ci-dessous
sont conservés comme historique et ne doivent pas être rejoués par défaut.

## Reprise actualisée — 18 septembre 2026

Lire d'abord le [bilan actuel](docs/BILAN_APP_2026-09-18.md) et la
[roadmap produit M18](docs/ROADMAP_APP_2026-09-18.md). Revue de HEAD `574b2a0`
avec travaux locaux HY-14/HY-25 préexistants à préserver. Les 229 tests frontend,
97 tests Rust et 96 tests Python ciblés passent ; le gate complet reste bloqué
par Ruff B905, et le contrôle frontend par le lint du hook de crop, avec deux
fichiers à formater. Les anciens défauts JSON/admission 16 bits sont corrigés
dans le code testé. Le paquet observé reste G19 et refuse encore la livraison 16 bits.

Commencer par M18-01 et la reproduction M18-03, puis construire/qualifier M18-02.
Les améliorations Simple et crop déjà codées ne sont pas à recréer. Les sections
suivantes conservent les remises historiques ; la table M18 détermine les travaux restants.
Aucun correctif applicatif ni nouveau build natif n'a été réalisé pendant ce bilan.

## Reprise actualisée — 13 septembre 2026

Lire d’abord le [plan R13 prêt à transmettre](docs/audits/2026-09-13/PLAN_GROK.md)
et le [nouvel état de l’art / audit](docs/audits/2026-09-13/AUDIT.md).
Ils examinent HEAD `862e143`, distinguent le code actuel du paquet G19 et apportent
des reproductions indépendantes des erreurs JSON Python/Rust, du décalage native16
du helper et du gate frontend. Les captures sont issues de cette nouvelle revue.

Le plan R13 actualise l’ordre de travail et le statut des défauts. La suite de ce
document conserve le mandat, les contrats et les remises historiques du 8 septembre ;
ses listes de bugs initiaux ne doivent pas être reprises comme encore toutes ouvertes.
Aucun correctif applicatif n’a été fait pendant la revue du 13 septembre.

## Handoff historique — 8 septembre 2026

## Mission et mandat

Le propriétaire demande de répartir la suite : **Astra garde les travaux difficiles ; Grok réalise les lots bornés pour utiliser son forfait disponible.** Tu reprends une alpha Mac Tauri/React/Python existante. Ne reconstruis pas l'app et ne traite pas U1–U6/R0–R3 comme absents.

La [roadmap Astra/Grok](docs/ROADMAP_ASTRA_GROK_2026-09-08.md) fixe les priorités. Le [bilan](docs/BILAN_APP_2026-09-08.md) décrit les défauts et les limites ; le [relevé de validation](docs/VALIDATION_BILAN_2026-09-08.md) donne les tests actuels. L'ancien handoff est [archivé](docs/archive/HANDOFF_GROK_2026-09-08_AVANT_BILAN.md).

Ce document prépare le relais ; il ne configure pas Cursor, ne lance pas Grok et ne transfère aucun crédit entre fournisseurs.

## État exact au départ du bilan

| Élément | Situation |
| --- | --- |
| Dossier | `/Volumes/Dev/Code/ChatGPT-Upscale_Lab` |
| Branche | `codex/macos-local-workflow` |
| HEAD audité | `16aec84aaa85034942ed1fb9c11acc124ccaa457` |
| Git initial | Propre ; deux commits d'avance sur la référence `origin` locale |
| Commits d'avance | `303c093` et `16aec84` ; aucun fetch pendant le bilan |
| Diff remis | Documentation du bilan, roadmap, validation, pointeurs et handoff ; aucun correctif applicatif |
| Versions | Python 0.5.0 ; npm/Cargo/Tauri 0.1.0 |
| Hôte | macOS 26.6.2 arm64 ; Python 3.12.13 |
| Moteurs exposés | Lanczos ; SeedVR2 MLX optionnel et expérimental |
| Contrats | batch v7 ; run v7 ; livraisons v2 et versions historiques selon migrations existantes |

À ta reprise, `git status --short` et `git log -1` sont autoritatifs. Les documents restent locaux tant qu'ils ne sont pas committés/transférés : un clone distant ne les reçoit pas automatiquement. Préserver tout changement supplémentaire du propriétaire. Aucun reset, clean, stash global ou pull aveugle.

## Points à connaître avant de coder

1. **B01 : mauvaise identité Unicode.** `toLowerCase()` JavaScript n'est pas `casefold()` Python. Avec `ß.png`/`t.png`, les identifiants s'inversent et un réglage peut viser l'autre source. **A01 Astra.**
2. **B02 : format mixte refusé à la relecture Rust.** Python livre réellement un JPEG dans un lot PNG ; Rust le compare encore au format global. **A02 pour le contrat, puis G05.** Ne pas supprimer la vérification.
3. **B03 : dry-run incomplet.** Un overlay ×4 annonce encore les dimensions ×2, un JPEG garde un nom PNG, `sharpening=999` passe le dry-run. Conserver l'empreinte d'enveloppe était intentionnel ; l'absence de plan effectif est le défaut. **A02.**
4. **B04 : moteur alternatif non exécuté.** La case est active, mais le choix est enregistré puis l'item échoue. **G01 neutralise le contrôle ; A03 fournira ensuite la vraie exécution.**
5. **B05 : ordre visuel seulement.** Rust transmet la liste, Python la retrie. **A01/G08.**
6. **B06/B08 : informations globales périmées.** Projection mémoire et certains libellés ignorent les facteurs par image. **G03/G04 prêts ; G06 après A02 pour le nommage.**
7. **B07/B09 : capacité 200 non prouvée de bout en bout.** 200 items avec trois overlays produisent 1 426 arguments pour un plafond de 1 024. Le test actuel traite deux images et en ignore 198. **A02/G07/G12.**
8. **Précision :** Lanczos native16 mono-image est construit ; QA par clic dans le bundle ouverte. Batch multi native16 et workers neuronaux uint16 restent non qualifiés.
9. **Science :** R4 n'a admis aucun moteur conservateur supplémentaire. Le scratch warm est corrigé, mais le warm p50 SeedVR2 reste non mesuré. Aucun Topaz authentique ou vote indépendant n'a été créé pendant le bilan.

**Ne reprends pas le « gate vert » du 6 septembre comme état actuel.** Le premier gate du bilan passe les 138 tests TS et le build, puis termine avec 58 tests Rust réussis et deux échecs. Le démarrage passe en relance ciblée ; cela ne rend pas le gate complet vert. Lire le relevé pour Python et le TIFF16.

## Ordre de lecture et conflits documentaires

1. Ce handoff, état Git, relevé de validation.
2. Bilan B01–B11, puis uniquement les lots utiles de la nouvelle roadmap.
3. `PRODUCT.md`, `app/README.md` et les contrats du lot choisi.
4. R5 : `docs/r5-per-image-contract.md`, code/tests actuels. Il décrit une tranche partielle, pas la cible multi-moteur.
5. Précision : `docs/precision-contract.md`, `docs/native16-conversion.md`, `docs/color-pipeline.md`, `docs/multiple-deliveries.md`.

Code/tests et preuves datées déterminent les faits ; nouvelle roadmap détermine les priorités ; anciens documents conservent l'histoire et les contraintes scientifiques. Le bloc généré de STATUS appartient à `docs/roadmap-state.yaml` : ne pas le modifier à la main.

`.grok/skills/upscale-lab-protocol/SKILL.md` autorise le desktop existant. Les anciennes
consignes « pas de Tauri » / « CUDA avant Mac » sont historiques. Conserver les exigences
de provenance, licences séparées, isolation et preuves. L’index est [docs/INDEX.md](docs/INDEX.md).

## File immédiatement exécutable

| Ordre | Lot | Résultat attendu |
| --- | --- | --- |
| 1 | G00 | Réutiliser la baseline ; isoler les échecs pertinents ; préparer A00 si cause profonde |
| 2 | G01 | Moteur par image indisponible dans le parcours normal ; aucun flag correspondant émis |
| 3 | G03 | Total/pic géométrique exact pour facteurs par image, cas mixtes et inconnus |
| 4 | G04 | Comparateur d'un item ×4 annoncé correctement dans un lot ×2 |
| 5 | G02 | Consignes actives cohérentes, anciennes séquences explicitement historiques |
| 6 | G14 | Reprise en erreur visible, relocalisation/retry/oubli sans effacer les preuves |
| 7 | G17/G23 | Accessibilité des surfaces accessibles et documentation du parcours réel |
| 8 | G18 préparation | Politique de versions et matrice de release, sans publication prématurée |

Un lot cohérent à la fois. Ces travaux ne nécessitent ni nouveau modèle ni changement des hashes. Les fichiers, tests et critères complets sont dans la roadmap.

Après remise des contrats **A01/A02** : `G05 → G06 → G07 → G08 → G10 → G12 → G13`, puis G09 et qualification Mac. **G11 après A03 seulement.** Attendre A04 pour étendre la précision, A06 pour l'Advisor, A08 pour l'architecture Linux.

## Réservé à Astra

| Lot | Frontière à ne pas reprendre par défaut |
| --- | --- |
| A00 | Causes profondes runtime/gate et ordre d'admission précision |
| A01 | Identité canonique, Unicode, ordre, compatibilité de reprise |
| A02 | Plans effectifs, empreintes, migrations, transport et validation des preuves |
| A03 | Sessions multi-moteur, mémoire, runtime/dtype, reprise |
| A04 | Pipeline numérique native16, alpha/couleur, capacités nouvelles |
| A05 | Protocole de performance et admission d'un moteur conservateur |
| A06 | Calibration des garde-fous et recommandations |
| A07 | Comparaison commerciale et protocole statistique |
| A08 | Architecture de plateforme/Linux |
| A09 | Frontières d'extraction du pont Rust |

Tu peux préparer une reproduction ou un inventaire utile à Astra. N'implémente pas un contrat concurrent. Si un lot Grok touche finalement ces frontières, décris le déclencheur et passe à un autre lot prêt. Ne remplis pas le forfait avec une refonte ou de nouvelles fonctionnalités hors plan.

## Vérifications et outils

Depuis la racine :

```bash
git status --short
git log -3 --oneline
git diff --stat
```

Frontend :

```bash
npm --prefix app run check
```

Régressions R5, selon fichiers touchés :

```bash
.venv/bin/python -m pytest tests/test_batch_item_execution.py tests/test_batch_scheduling.py tests/test_batch_geometry.py tests/test_desktop_controller.py
cargo test --locked --manifest-path app/src-tauri/Cargo.toml
```

Relances exactes des deux échecs observés :

```bash
cargo test --locked --manifest-path app/src-tauri/Cargo.toml controller::tests::runtime_controller_starts_without_repair -- --exact --nocapture
cargo test --locked --manifest-path app/src-tauri/Cargo.toml upscale::tests::executes_the_real_lanczos_native16_lane_from_a_tiff16_source -- --exact --nocapture
```

Gate final d'un ensemble cohérent :

```bash
bash scripts/check-local.sh
git diff --check
```

Après contrat changé par Astra, utiliser les générateurs existants de schémas, référence/aides CLI, types TS et statut, puis leurs modes `--check`. Aucun schéma historique figé édité à la main. Ne pas relancer tout le gate à chaque changement de texte et ne pas augmenter les skips pour le verdir.

Portly doit gérer les serveurs persistants selon le workflow local. Pendant le bilan il ne démarrait pas (`kLSNoExecutableErr`) ; Computer Use était aussi indisponible. Aucun serveur caché n'a été lancé en remplacement ; les tests bornés ont été exécutés directement. Gérer les E2E avec les outils autorisés de l'environnement. Leur Tauri simulé ne prouve pas un clic dans le paquet natif.

Pas de `npm update`, nouvelle dépendance, installation de poids ou benchmark GPU opportuniste. Préserver Base UI/StyleX, le design existant, le pan direct et Espace+glisser. Les tests de comportement doivent dépasser la simple construction d'un flag.

## Format de remise

```text
Lot : Gxx — titre
Source : branche + commit ; état du diff avant/après
Résultat : déclencheur avant → comportement après
Fichiers : liste courte
Vérification : commandes exécutées + résultat exact
Non vérifié : parcours/hôte/donnée absent et raison
Contrats : inchangés, ou référence de la remise Astra utilisée
Risques ouverts : uniquement constatés
Prochain lot prêt : Gyy
```

Préserver originaux, livraisons et preuves. Oublier un raccourci ne supprime pas les résultats. Pas de GitHub Actions, cloud, upload, publication ni message externe implicite. Une signature ad hoc n'est pas une notarisation ; un test de schéma n'est pas un benchmark ; les durées Mac/RTX restent séparées.

## Prompt à coller dans l'environnement Grok

```text
Travaille dans /Volumes/Dev/Code/ChatGPT-Upscale_Lab.
Lis HANDOFF_GROK.md, docs/VALIDATION_BILAN_2026-09-08.md et les lots utiles de
docs/ROADMAP_ASTRA_GROK_2026-09-08.md. Vérifie d'abord l'état Git réel.

L'app Tauri/React/Python existe déjà. Astra garde A00–A09 : contrats,
identité/reprise, runtime, précision, science et plateforme. Tu exécutes
les lots Grok prêts, séquentiellement, avec tests et preuves.
Ne reconstruis pas l'app et n'applique pas les anciennes interdictions Tauri.

Commence par G00 en réutilisant le bilan, puis G01, G03, G04 et G02.
Continue G14/G17/G23 et la préparation de G18 si les contrats Astra ne sont
pas encore livrés. Ne prends pas A01/A02/A03 à ta charge par défaut.

Un lot = un résultat observable, une modification cohérente et des tests
pertinents. Préserve le travail local, les anciens schémas et les preuves.
Aucune installation de poids, inférence neurale massive, publication ou
refonte. Termine les lots disponibles sans demander confirmation à chaque
étape ; signale les dépendances réelles et remets un bilan exact par lot.
```

## Remises de cette session (8 septembre 2026)

Lot : G12 — capacité 200
Source : `codex/macos-local-workflow` ; working tree local, non committé
Résultat : le test 198 skips + 2 rendus reste sous son nom exact ; 200 PNG 8×6 Lanczos sont rendus et vérifiés ; trois familles d’overlays (67/67/66) ; collision + échec isolé (196/1/3)
Fichiers : `tests/test_batch_scheduling.py`, `tests/test_batch_item_contract.py`
Vérification : `.venv/bin/python -m pytest tests/test_batch_scheduling.py tests/test_batch_fault_matrix.py tests/test_batch_item_contract.py::test_cli_item_contract_dry_run_transports_three_overlay_families tests/test_batch_item_contract.py::test_cli_item_contract_applies_two_hundred_overlays_on_dry_run -q` → 16 passed (~170 s)
Non vérifié : file Tauri native 200 images ; timings/SLA volontairement absents
Contrats : `plan_hash` d’enveloppe inchangé ; une lane ; overlays hors empreinte
Risques ouverts : aucun constaté sur ce lot
Prochain lot prêt : G13 (fait dans la même session)

Lot : G13 — matrice de panne simulée
Source : même branche ; working tree local
Résultat : dix fenêtres (avant inférence, après master, pendant dérivé, avant reçu, après publication, source mutée, destination occupée, ENOSPC, pause vs cancel) avec hashes et compteurs ; ce n’est pas une qualification grande image
Fichiers : `tests/test_batch_fault_matrix.py`
Vérification : inclus dans les 16 pytest ci-dessus
Non vérifié : worker empoisonné, reprise runtime différent, annulation entre sessions (A03)
Contrats : succès non visés non recalculés ; retry ciblé ; pause `control=pause` distincte de l’interrupt
Risques ouverts : cancel pendant l’inférence Lanczos peut arriver après `run` (check post-inférence)
Prochain lot prêt : G09

Lot : G09 — multi-sélection et application explicite
Source : même branche ; working tree local
Résultat : sélection individuelle, plage, tout visible / aucune ; barre limitée à la sélection ; état mixte ; facteur/format/accentuation et héritage appliqués seulement aux images visées ; le résumé annonce le nombre visé et les paramètres
Fichiers : `app/src/upscale/batchItemSelection.ts`, `BatchQueueSelectionBar.tsx`, `BatchQueuePane.tsx`, `BatchQueueScreen.tsx`, `batchQueueStyles.ts`, `app/tests/batch-item-selection.test.ts`, `app/tests/e2e/queue-selection.spec.ts`
Vérification : `npx vitest run tests/batch-item-selection.test.ts` → 13 passed ; `npx tsc -b` vert ; `npx playwright test tests/e2e/queue-selection.spec.ts tests/e2e/queue.spec.ts` → 3 passed
Non vérifié : clic dans le paquet Tauri natif ; VoiceOver
Contrats : pas de moteur par image ; overlays path-keyed ; pas de propagation implicite aux non-sélectionnés
Risques ouverts : aucun constaté
Prochain lot prêt : G14

Lot : G14 — reprise visible après déplacement ou erreur de lecture
Source : même branche ; working tree local, non committé
Résultat : l’échec d’inspect du dernier lot affiche une notice (relocaliser / réessayer / oublier) au lieu d’effacer le raccourci ; l’annulation du sélecteur conserve la notice ; oublier n’enlève que `raster-upscale:last-batch` ; un inspect lenient garde les formats mixtes PNG/JPEG si un livrable est absent, mais refuse toujours hash/format/dimensions menteurs
Fichiers : `app/src/upscale/batchRestore.ts`, `BatchRestoreNotice.tsx`, `BatchQueueScreen.tsx`, `app/src/evidence/useHistoryReplay.ts`, `app/src-tauri/src/upscale.rs`, `app/tests/batch-restore.test.ts`, `app/tests/e2e/queue-restore.spec.ts`
Vérification : `npx vitest run tests/batch-restore.test.ts` → 9 passed ; `npx tsc -b` et `npm run lint` verts ; `npx playwright test tests/e2e/queue-restore.spec.ts tests/e2e/queue.spec.ts` → 4 passed ; `cargo test --lib inspect_keeps_mixed_formats` et `rejects_deliveries_that_break_the_item_contract` verts
Non vérifié : clic dans le paquet Tauri natif ; dossier réellement déplacé sur disque ; VoiceOver
Contrats : inspect après run reste strict ; inspect lenient seulement si le fichier livrable est absent ; mount last-batch = `inspect_upscale_batch` seulement ; oublier ≠ supprimer les preuves
Risques ouverts : le contournement `#[cfg(test)]` de `lib.rs` (`generate_context!`) reste limité aux tests unitaires Cargo
Prochain lot prêt : G17

Lot : G17 — accessibilité et lisibilité des états de travail
Source : même branche ; working tree local, non committé
Résultat : import, facteur, destination, lancement et arrêt de file sont au clavier ; Arrêter / Annuler reçoivent le focus au démarrage ; le comparateur de file restitue le focus à Comparer ; contour de focus sur destination, Arrêter et barre de sélection ; `textTertiary` clair porté à 4,5:1 ; Espace+glisser inchangé
Fichiers : `app/src/tokens.stylex.ts`, `BatchQueuePane.tsx`, `BatchQueueSidebar.tsx`, `UpscaleStage.tsx`, `UpscaleSettings.tsx`, `batchQueueStyles.ts`, `app/tests/e2e/queue-keyboard.spec.ts`, `app/tests/tokens-contrast.test.ts`
Vérification : `npx vitest run tests/tokens-contrast.test.ts tests/batch-restore.test.ts` → 11 passed ; `npx tsc -b` et `npm run lint` verts ; `npx playwright test tests/e2e/queue-keyboard.spec.ts tests/e2e/queue-restore.spec.ts tests/e2e/queue-selection.spec.ts tests/e2e/queue.spec.ts` → 6 passed
Non vérifié : VoiceOver sur le paquet Tauri natif (app native non lancée ; Playwright navigateur seulement) ; zoom de texte du système macOS, seulement `documentElement.zoom = 1.5` dans l’E2E
Contrats : pan direct et Espace+glisser conservés ; pas de moteur par image
Risques ouverts : les libellés restent en `px`, donc un zoom « texte seulement » macOS n’agrandit pas autant qu’un zoom de page
Prochain lot prêt : G23

Lot : G23 — guide utilisateur, dépannage et limites utiles
Source : même branche ; working tree local, non committé
Résultat : le guide décrit le parcours actuel (identité/ordre/formats mixtes/200/reprise G14) ; quatre objets distincts (résultat, preuve, aperçu, poids) ; FAQ branchée sur les erreurs réellement affichées ; aucun conseil de vider `.raster-upscale-evidence` ; CLI générée laissée à part
Fichiers : `docs/GUIDE_UTILISATEUR.md`, `docs/INDEX.md`, `README.md`, `app/README.md`, `app/src/FirstRunGuide.tsx`, `tests/test_user_guide.py`, `app/tests/e2e/upscale.spec.ts`
Vérification : `.venv/bin/python -m pytest tests/test_user_guide.py -q` → 3 passed ; `npx tsc -b` et `npm run lint` verts ; `npx playwright test tests/e2e/upscale.spec.ts -g "guides the first local upscale"` → 1 passed
Non vérifié : clic dans le paquet Tauri natif ; parcours SeedVR2 réel (poids locaux) ; VoiceOver
Contrats : `docs/CLI_REFERENCE.md` non édité à la main ; pas de claim Topaz ; oublier ≠ supprimer
Risques ouverts : le README app reste un mur de texte développeur ; G23 le pointe, il ne le réécrit pas
Prochain lot prêt : G18 préparation

Lot : G18 — préparation de matrice de release
Source : même branche ; working tree local, non committé
Résultat : matrice actualisée sans figer `0.5.0` / `0.1.0` ; chemins 8/16 bits, file 200, SeedVR2 et Linux distingués ; notes de version centrées sur comportements ; publication toujours hors périmètre
Fichiers : `docs/RELEASE_MATRIX_PREP_2026-09-08.md`, `tests/test_desktop_versions.py`
Vérification : `.venv/bin/python -m pytest tests/test_desktop_versions.py tests/test_user_guide.py -q` → 5 passed
Non vérifié : build G19 depuis source propre ; QA native G20 ; Intel Mac
Contrats : trio npm/Cargo/Tauri identique et distinct du cœur ; pas de GitHub Actions ; pas d’incrément de version
Risques ouverts : la mesure de chunk G22 n’a pas été rejouée le 9 septembre
Prochain lot prêt : G19 (exécuté sans geler une candidate ; versions inchangées)

Lot : G19 — build Mac reproductible depuis un état propre
Source : `codex/macos-local-workflow` @ `c7457f77ea38b85162ecd2ebf42e084cdaec97cf` ; worktree propre ; pas d’incrément `0.5.0` / `0.1.0`
Résultat : `scripts/macos/build-app.sh` produit `Raster Upscale.app` arm64 signé ad hoc ; helper sans `.venv` ni PyTorch ; trois démarrages sans réparation
Fichiers : `docs/G19_BUILD_RECEIPT_2026-09-09.md`, `docs/G20_NATIVE_QA_RUNBOOK_2026-09-09.md`, `docs/INDEX.md`, `docs/RELEASE_MATRIX_PREP_2026-09-08.md` ; artefacts `.app` gitignorés
Vérification : `scripts/macos/build-app.sh` → exit 0, 859 s ; startups 1,170 s / 498 ms / 721 ms, `generation=1`, `recovered=false` ; Lanczos extrait 8×6 relu `d4a7c5d9…` ; `doctor` hors dépôt `installed-package`, `torch=null` ; `models list` Lanczos ready, Spandrel « PyTorch is not installed » ; `resolves_the_ready_to_run_macos_runtime` vert
Non vérifié : clics dans le `.app` (G20) ; Intel ; compte neuf ; notarisation
Contrats : signature ad hoc exactement (`Signature=adhoc`, `TeamIdentifier` unset) ; runtime incomplet n’emprunte pas `.venv` ; pas d’Actions ni publication
Risques ouverts : métadonnées `spandrel-0.4.2.dist-info` sans module (doctor affiche 0.4.2) ; `worker-reference` reste listé ready dans le sidecar (fixture protocole, pas un moteur neural)
Prochain lot prêt : G20 (ouvert le 10 septembre, non fermé)

Lot : G20 — QA native du paquet G19 (partiel)
Source : même branche @ `686f3a8` ; paquet G19 inchangé (`553ddb2a…` / `CDHash` `37e506ef…`)
Résultat : le `.app` s’ouvre avec sidecar 0.5.0 intégré ; le NSOpenPanel natif s’ouvre ; le rendu 8 bits/TIFF16 des sources `~/Desktop/g20-qa-2026-09-10/` n’a pas été livré (focus volé, AX instable)
Fichiers : `docs/G20_NATIVE_QA_2026-09-10.md`, `docs/INDEX.md` ; captures hors git
Vérification : `open` du bundle ; badge « sidecar intégré » ; panneau « Choisir une image à agrandir » ; Quit menu puis plus de processus après ~3 s
Non vérifié : fichier 320×240 créé par clic ; TIFF16 + aperçu 8 bits ; historique après fermeture complète du parcours G20
Contrats : pas de Playwright / Rust à la place du geste ; pas de publication
Risques ouverts : le WebView ne reçoit pas les clics HID s’il est recouvert ; le panneau fichiers disparaît si le focus part ; Lab peut rester collé après une session
Prochain lot prêt : G20 (terminer à la souris) puis G25

Lot : présentation Simple (hors numérotation G20)
Source : `codex/macos-local-workflow` @ `232ac2d`
Résultat : drop/wipe plein cadre en Simple ; sidecar relégué ; notices G14 en overlay ; Lab conserve diagnostic et challenge
Fichiers : `app/src/upscale/UpscaleScreen.tsx`, `UpscaleDropSurface.tsx`, `upscaleStyles.ts`, e2e upscale/navigation
Vérification : `npx tsc -b` ; Playwright upscale + navigation → 11 passed
Non vérifié : geste natif G20 dans le `.app`
Contrats : pas de moteur par image ; sidecar non masqué
Risques ouverts : G20 toujours à la souris
Prochain lot prêt : G25 (préparation) ; G20 reste ouvert

Lot : G25 — préparation install / désinstall / signature
Source : même branche après `232ac2d`
Résultat : carte des données ; désinstallation qui préserve livrables et `.raster-upscale-evidence` ; inspecteur de paquet qui refuse la notarisation ; 0 identité Developer ID sur l’hôte
Fichiers : `docs/G25_INSTALL_UNINSTALL_2026-09-11.md`, `scripts/macos/inspect-local-bundle.sh`, `tests/test_g25_install_pack.py`, `docs/INDEX.md`, `docs/GUIDE_UTILISATEUR.md`
Vérification : `.venv/bin/python -m pytest tests/test_g25_install_pack.py tests/test_user_guide.py tests/test_desktop_versions.py -q` → 7 passed
Non vérifié : compte neuf ; Intel ; Developer ID ; notarisation ; master uint16 G20
Contrats : pas d’Actions, pas d’achat, pas de publication ; ad hoc ≠ notarisation
Risques ouverts : G20 non fermé (échec JSON TIFF16 du paquet G19) ; aucune identité de signature commerciale dans le trousseau
Prochain lot prêt : diagnostiquer l’enveloppe `batch.run` failed sans `batch_id` (G19) puis G26 seulement si G20 clos

Lot : G20 — QA native du paquet G19 (11 septembre soir, encore partiel)
Source : paquet G19 inchangé (`553ddb2a…` / `CDHash` `37e506ef…`)
Résultat : 8 bits natif 320×240 + preuve ; TIFF16 chargé, destination `out-16bit/`, **Créer 2×** → `réponse JSON locale invalide (missing field batch_id)` ; `out-16bit/` vide ; **Quit Raster Upscale** menu, `pgrep` vide, relance sans réparation
Fichiers : `docs/G20_NATIVE_QA_2026-09-11.md`, `docs/INDEX.md`
Vérification : livrable 8 bits SHA-256 `cd350712…` ; source TIFF `7f04288f…` inchangée ; aucun `g20-16bit-160x120-upscaled-2x.*`
Non vérifié : master uint16 (240, 320, …) ; destination `out-8bit/` du runbook
Contrats : pas de rebuild G19 dans ce lot ; pas de Playwright à la place du livrable 16 bits
Risques ouverts : Rust G19 exige `BatchRunResult.batch_id` sur un `status=failed` sidecar
Prochain lot prêt : ne pas fermer G20 ; traiter l’enveloppe d’échec native16 du paquet
