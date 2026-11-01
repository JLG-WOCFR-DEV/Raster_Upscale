# Handoff Codex — exécution des sous-lots R16

Date : 16 octobre 2026. Ordre, affectations IA/effort, critères de sortie et
dépendances : [ROADMAP.md](../ROADMAP.md), qui fait foi. Ce document ajoute les faits
techniques, fichiers, commandes et points d'arrêt nécessaires pour exécuter chaque
sous-lot. Il n'en crée aucun ; un écart avec ROADMAP.md se signale dans la remise.

## 1. Qui exécute quoi

**Réaffectation du 17 octobre 2026 :** le propriétaire demande à Codex de
reprendre les sous-lots de Grok. Cette autorisation couvre leur travail IA ; les
gestes humains et les accords propres aux licences, poids et installations restent
ceux indiqués dans les contrats. Les mentions Grok ci-dessous conservent le plan
initial. Modèle et effort effectifs : non attestés par l’interface ; tâche Codex.

Codex exécute les sous-lots affectés à **Sol** (`gpt-6-sol`) et **Astra**
(`gpt-6-astra`), avec l'effort indiqué dans ROADMAP.md. Les sous-lots affectés à
**Grok** ne sont exécutés par Codex que si le propriétaire les lui réaffecte
explicitement ; sinon Codex prépare le prompt et passe au prochain sous-lot prêt.
Les sous-lots marqués « + humain » s'arrêtent avant le geste humain.

Consigner dans chaque remise le modèle et l'effort réellement utilisés.

## 2. Interdits

Posés par le propriétaire :

- Aucune dépense ni commande. Pas de compte Apple Developer, donc pas de notarisation.
- Aucune GitHub Action ni CI hébergée. Aucun `git push` ni tag poussé sans accord.
- Ne pas utiliser la messagerie ni les réseaux sociaux du propriétaire.
- Répondre et rédiger en français.

Posés par le projet ([protocole](../.grok/skills/upscale-lab-protocol/SKILL.md)) :

- Aucun moteur au catalogue produit sans décision d'admission archivée.
- Pas de best-of-n, pas de « meilleur que Topaz », pas de score unique de qualité.
- Licences du code, des poids et des modèles de base vérifiées séparément.
- Ne pas éditer à la main le bloc généré de `STATUS.md`.
- Ne pas relever un seuil (lint, chunk, couverture) ni ajouter un skip.
- Aucun `git reset`, `git clean`, `git stash` global ni checkout destructif : l'arbre
  contient un mois de travail non commité.

## 3. État de départ vérifié le 16 octobre

| Élément | Valeur |
| --- | --- |
| Dépôt | `/Volumes/Dev/Code/ChatGPT-Upscale_Lab`, branche `codex/macos-local-workflow`, remote `origin` GitHub |
| HEAD | `574b2a0` (17 septembre) ; environ 50 fichiers modifiés et 200 non suivis |
| Livraison | 26 septembre, [reçu](releases/2026-09-26/RELEASE.md) ; `source-snapshot.json` : `git_head`, `git_dirty: true` et SHA-256 de 688 fichiers |
| Gate | `bash scripts/check-local.sh` vert le 26 septembre (environ 23 min) ; `npm --prefix app run check` vert le 16 octobre |
| Bundle | chunk d'entrée `index-*.js` 519 kB minifié (alerte à 500 kB) ; écrans File, Modèles, Bibliothèque déjà différés par `app/src/lazyScreens.ts` |
| `upscale.rs` | 12 143 lignes ; production lignes 1–8 753, tests après `#[cfg(test)]` ligne 8 754 |
| Ignorés | Résultats Vitest à la racine déjà couverts par `/node_modules/` |

Commandes :

```bash
npm --prefix app run check
cargo test --manifest-path app/src-tauri/Cargo.toml
.venv/bin/python -m pytest -q tests/<fichier>
bash scripts/check-local.sh
bash scripts/macos/build-sidecar.sh && bash scripts/macos/build-app.sh
bash scripts/macos/build-candidate.sh <révision>   # candidate depuis un worktree propre (R17-01)
```

## 4. R16-01 — Versionner le travail

### R16-01a (Grok `low`) — inventaire

À produire dans `docs/r16/R16-01a-inventaire.md` : chaque chemin de
`git status --porcelain -uall`, sa taille, son thème et ses dépendances. Tout fichier
de plus de 5 Mo, poids, sortie de campagne, portrait hors `docs/` ou secret est
marqué « reste local ». Thèmes proposés :

| Thème | Chemins principaux |
| --- | --- |
| Correctif cœur | `src/raster_upscale/planning/preflight.py` et test |
| M18 app | `app/src/**`, `app/tests/**`, `app/src-tauri/src/upscale.rs`, `scripts/macos/build-app.sh` |
| HY-14/HY-25 | `src/raster_upscale/campaign/{hy14_s6,hy25_seedvr2,runner}.py`, `src/raster_upscale/hallucination/chart.py`, `scripts/evaluate_glyph_hallucination.py`, `campaigns/hy25-*.yaml`, `tests/test_hy14_s6.py`, `tests/test_hy25_seedvr2.py`, docs et préenregistrements du 16 septembre |
| Latent ×2 | `scripts/latent_x2/**`, `src/raster_upscale/workers/sd_latent_x2_persistent.py`, test, `docs/latent-x2-lab.md`, bilan et préenregistrement du 20 septembre |
| Détails créatifs | `scripts/creative_detail/**`, `src/raster_upscale/workers/sdxl_*.py`, tests `creative_detail*`/`sdxl_finish*`/`seedvr2_finish*`, `campaigns/creative-detail-pilot-v1.json`, `docs/cd/**`, préenregistrements du 25 septembre |
| Docs et preuves | `docs/audits/2026-09-17/**`, `docs/m18/**`, bilan, handoff M18, autres docs modifiées |
| Livraison | `docs/releases/2026-09-26/**` |
| Pilotage | `ROADMAP.md`, `README.md`, `STATUS.md`, `HANDOFF_GROK.md`, `AGENTS.md`, `docs/INDEX.md`, bandeaux historiques, `docs/archive/ROADMAP_M0-M5.md`, ce handoff, skill de protocole |

### R16-01b (Sol `high`) — commits

1. Recalculer le SHA-256 de chaque fichier de `source-snapshot.json` et lister les
   écarts. Un écart dans `app/`, `src/` ou `scripts/` est consigné et expliqué ; les
   docs modifiées le 16 octobre peuvent différer.
2. Commiter par thème, au format déjà utilisé (`feat(macos): …`, `docs(…): …`), en
   relisant `git diff --cached` avant chaque commit. Un fichier partagé va dans le
   commit dont la compilation dépend.
3. Chaque commit de code laisse verts `npm --prefix app run check` et les tests Python
   du thème ; gate complet sur le dernier commit.
4. Tag local `local-mac-2026-09-26` seulement si aucun écart de code n'existe à
   l'étape 1. Sinon, conserver la réserve prévue par ROADMAP.md.

## 5. R16-02 — Durée et bundle

### R16-02a (Sol `medium`) — durée cohérente

Cause : à la création, `UpscaleResponse.duration_ms` vaut `started.elapsed()` du
pont Rust (`upscale.rs`, vers la ligne 6 466) ; à la réouverture, il vaut
`duration_ms_from_run(&run_evidence)` (ligne 3 431, `timings.total_seconds` du
record). D'où 171 s puis 149 s pour le même résultat SeedVR2.

- Afficher dans les deux cas la durée du record, sous un libellé qui nomme son
  périmètre. Un temps total dans l'app, s'il reste utile, va dans un champ distinct
  réservé au Lab.
- Ancien run sans `timings.total_seconds` : `duration_ms_from_run` renvoie 0 ;
  afficher « non enregistrée » au lieu de « 0 s ».
- Tests : un test Rust compare la réponse de création et celle de réouverture
  construites sur la même preuve ; adapter les tests de `UpscaleSettings.tsx`,
  `BatchQueueSidebar.tsx`, `VariantComparisonPane.tsx` si le libellé change.

### R16-02b (Grok `medium`) — bundle

- Mesurer avant/après avec `npm --prefix app run build`, même commande.
- Inspecter la composition avec un outil lancé par `npx` sur sourcemap temporaire,
  sans dépendance ajoutée.
- Différer, sur le modèle de `lazyScreens.ts` et avec `LazyScreenBoundary`, les
  composants absents du premier écran : candidats `AuditionDialog`,
  `VariantComparisonDialog`, `ComparisonViewer`, `FirstRunGuide`.
- Ne pas toucher `chunkSizeWarningLimit`.

## 6. R16-03 — Installation de SeedVR2

### Fait à intégrer au contrat

`mflux_interpreter_candidate()` (`upscale.rs` ligne 1 980) cherche
`RASTER_UPSCALE_MFLUX_PYTHON`, sinon `repo_root()/.venvs/mflux-seedvr2/bin/python`.
`repo_root()` dérive de `env!("CARGO_MANIFEST_DIR")`, figé à la compilation : **le
paquet livré ne trouve SeedVR2 que si le dépôt de développement reste à son chemin
d'origine.** Les poids, eux, passent déjà par le téléchargement géré avec SHA-256
(`src/raster_upscale/manifests/builtin/mflux-seedvr2-3b.yaml` : transformer 6,8 Go,
VAE 0,5 Go, Apache-2.0). Le runtime se crée avec `scripts/mflux/setup.sh`
(Python 3.11 ou 3.12, `mflux==0.18.0`, accès PyPI), qui accepte déjà
`RASTER_UPSCALE_MFLUX_ENV`.

### R16-03a (Astra `high`) — contrat

Rédiger `docs/r16/R16-03a-contrat-seedvr2.md`. Décisions attendues :

- Emplacement géré du runtime sous le dossier de données de l'app, et ordre de
  recherche (variable d'environnement, emplacement géré, chemin du dépôt seulement en
  build de développement).
- Mode d'installation du runtime : commande affichée à copier, script lancé par
  l'app, ou outil embarqué. Présenter les options au propriétaire avant de figer ;
  aucun choix qui impose un achat.
- Versions, espace disque, licences séparées (code MFLUX MIT, poids Apache-2.0),
  erreurs, annulation, reprise, retrait. « Poids présents » ≠ « runtime prêt ».

### R16-03b (Sol `high`) — implémentation

- Résolution du runtime selon le contrat ; le champ `source` du probe indique
  l'origine retenue.
- Installation et vérification selon le mode choisi ; réutiliser le téléchargement
  géré des poids (HTTPS, licence, SHA-256).
- Tests Rust : chaque source, chemin relatif refusé, interruption, hash invalide,
  hôte incompatible, aucune source disponible avec message d'action.
- Vérification : build release lancé sans `RASTER_UPSCALE_MFLUX_PYTHON`, avec un
  runtime à l'emplacement géré. Ne pas renommer ni déplacer le dépôt sans accord.

### R16-03c (Grok `medium`) — parcours Modèles

Écran Modèles (`app/src/models/ModelManagerScreen.tsx`, `catalog.ts`) : runtime,
poids et compatibilité affichés séparément, actions explicites, progression,
annulation, reprise ; mise à jour de la notice.

## 7. R16-04 — Performance

### R16-04a (Astra `high`) — protocole

Rédiger `docs/r16/R16-04a-protocole-perf.md` avant toute mesure. Points de départ :

- Outil existant : `raster-upscale benchmark measure` (premier passage, `--warmup`,
  `--repeats` ≥ 3, p50/p95) ; pic mémoire par `src/raster_upscale/runs/memory.py` ;
  hôte par `raster-upscale doctor --json`.
- Corpus synthétique validé par `corpus validate`, sans image personnelle ;
  géométries d'entrée et de sortie explicites (1K, 2K, 4K à préciser : côté source ou
  sortie).
- Budget de calcul : repère connu, SeedVR2 met environ 150 s pour 512 → 1024 sur ce
  Mac. Fixer le plafond par cas et la règle d'arrêt ; un échec mémoire est un résultat.

### R16-04b (Grok `medium`) et R16-04c (Astra `high`)

Exécution selon le protocole, une inférence lourde à la fois, sessions sous
`benchmarks/` (ignoré par Git). Tableau final dans `docs/benchmarks/`, p95 seulement
si l'effectif le permet. Aucune comparaison inter-machines ou commerciale.

## 8. R16-05 — Candidate et qualification

### R16-05a (Sol `medium`) — candidate

Reconstruire avec les scripts macOS ; reçu au format de `docs/releases/2026-09-26/`
(commit, hashes après signature ad hoc, snapshot des sources, smoke helper 8/16 bits
hors dépôt). Préparer `docs/r16/R16-05-matrice.md` : VoiceOver, clavier seul,
compte macOS vierge, installation SeedVR2 puis premier résultat.

### R16-05b et R16-05c (Grok `low` + humain)

Codex ne les exécute que sur réaffectation. Dans tous les cas, ne pas activer
VoiceOver, ne pas créer de compte utilisateur et ne pas recruter de testeurs : ces
gestes reviennent au propriétaire.

## 9. R16-06 — Découper `upscale.rs`

### R16-06a (Astra `high`) — frontières

ROADMAP.md demande trois extractions : image/crop, enveloppes, exécution. Repérer
leurs fonctions et figer les contrats publics. Autres zones homogènes repérées le
16 octobre, utiles pour les frontières ou un lot ultérieur :

| Zone | Lignes approximatives |
| --- | --- |
| Interpréteurs, processus, runtime MLX | 1 580–2 170 |
| Recettes | 2 219–2 508 |
| Challenge commercial | 2 509–2 980 |
| Catalogue de modèles | 2 981–3 395 |
| Diagnostic support | 4 333–4 640 |

### R16-06b à R16-06d (Sol `high`)

Une extraction par commit, déplacement et imports seulement ; les tests du module
le suivent ; `cargo test` et `npm --prefix app run check` verts après chacune, gate
complet après la dernière. Les `#[tauri::command]` restent enregistrées par `lib.rs`.

## 10. R16-07 — Candidat fidèle

Matériel existant à reprendre, sans campagne concurrente :
[décision A05](a05-conservative-decision.md),
[préenregistrement](preregistrations/2026-09-16-a05-conservative-admission.md),
`campaigns/a05-conservative-hybrid-v1.yaml`,
`raster_upscale.campaign.a05_conservative.decide_conservative_admission`.

Obstacles relevés le 16 septembre : torch sans MPS dans l'environnement cœur ;
Real-PLKSR Nomos vérifié avec Spandrel prêt ; contrôle Real-ESRGAN sans licence
résolue ni assets ; OCR Paddle non prêt ; aucune revue humaine.

- **R16-07a (Astra `xhigh`)** : choisir et motiver un candidat unique, préenregistrer
  corpus et critères par domaine. Aucun téléchargement ni acceptation de licence sans
  accord du propriétaire.
- **R16-07b (Sol `high`)** : environnement isolé avec torch MPS si nécessaire, sans
  toucher le cœur ; smoke technique, capacités et refus prouvés.
- **R16-07c (Grok `medium` + humain)** : arrêt avant la lecture aveugle. Clé de
  réponse hors du paquet d'évaluation.
- **R16-07d (Astra `high`)** : décision par domaine après votes ; aucune entrée au
  catalogue sans nouveau lot explicite dans ROADMAP.md.

## 11. R16-08 — Glyphes et deux passes

R16-08a et R16-08d (Astra `high`) : rapprocher puis décider selon
[HY-14 S6](hy14-s6-glyph-hardening.md) et [HY-25](hy25-seedvr2-2x2-vs-4x.md) et leurs
préenregistrements, sans les réécrire. R16-08b/c (Grok + humain) : arrêt avant toute
lecture humaine.

## 12. Quand s'arrêter et demander

- Dépense, licence à accepter, téléchargement de plus de 1 Go, compte à créer,
  permission système (VoiceOver, accessibilité, enregistrement d'écran).
- Écart de code entre les sources livrées et l'arbre courant.
- Test existant déjà en échec avant ta modification.
- Choix d'architecture non tranché par un contrat (R16-03a notamment).
- Sous-lot suivant affecté à Grok ou à un humain sans réaffectation.

## 13. Remise après chaque sous-lot

Créer `docs/r16/R16-XXx.md` et mettre à jour la section « État » de ROADMAP.md, au
format de ses règles de pilotage : sous-lot, modèle/effort effectifs, commits,
fichiers, commandes et résultats, preuve, réserves, une seule prochaine action prête.

## 14. Prompt prêt à transmettre à Codex

```text
Tu reprends le dépôt /Volumes/Dev/Code/ChatGPT-Upscale_Lab (app Mac Raster Upscale).
Lis AGENTS.md, ROADMAP.md, puis docs/HANDOFF_CODEX_R16_2026-10-16.md.
Exécute dans l'ordre de ROADMAP.md les sous-lots R16 affectés à Sol ou Astra,
avec l'effort indiqué. Sous-lots Grok réaffectés à Codex par le propriétaire :
[aucun | lister ici, par exemple R16-01a, R16-02b, R16-03c].
Respecte les interdits de la section 2 : aucune dépense, aucune GitHub Action,
aucun push sans accord, aucun reset/clean/stash global.
Pour chaque sous-lot : implémente, lance les contrôles, commite par thème, rédige
la remise de la section 13. Arrête-toi et pose la question dans les cas de la
section 12. Réponds en français.
```
