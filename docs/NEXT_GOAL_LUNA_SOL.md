# Prochain goal — LUNA / SOL uniquement

> **Historique depuis le 16 octobre 2026.** L'ordre des travaux est fixé uniquement
> par [ROADMAP.md](../ROADMAP.md).

> **Historique au 4 septembre 2026.** Ce handoff conserve la séquence Windows/RTX et son
> transfert vers le Mac. Il n'est plus le pointeur du prochain travail produit. La roadmap
> active post-U6 est [`ROADMAP_AI_EFFORT_MACOS_LINUX.md`](ROADMAP_AI_EFFORT_MACOS_LINUX.md).

État de départ : 15 août 2026. Ce document est le handoff opérationnel pour le prochain
mode `/goal`. Il complète la roadmap normative sans renommer rétroactivement ses anciens
lots. **Aucune tâche n'est affectée à Terra.**

> **Pivot macOS du 20 août 2026 :** l’automatisation GitHub est retirée au profit du source
> gate local `scripts/check-local.sh`. Le prochain travail actif se concentre sur la partie
> Mac de NG4. Le pack `exports/rtx-4080-transfer-v1/` étant hors Git, son absence locale ne
> peut pas être compensée par une preuve synthétique ou un téléchargement implicite.

## Objectif du goal

Transformer le premier smoke Real-PLKSR réussi sur RTX 4080 en une lane Windows
reproductible et exploitable pour S2/S3/S10, puis préparer le transfert macOS, sans ajouter
de claim qualité, de nouveau moteur génératif ni de shell produit.

## Affectation et effort

| Profil | Usage dans ce goal | Effort autorisé |
|--------|--------------------|-----------------|
| `LUNA` | changements bornés, tests, générateurs, documentation et packaging | `high` |
| `SOL` | architecture de preuve, protocole scientifique, reproductibilité et changements transverses | `xhigh` |

Un lot SOL doit d'abord figer son contrat et ses critères de sortie. Les lots LUNA peuvent
ensuite implémenter les tranches bornées derrière ce contrat. Un agent ne ferme jamais un
gate matériel, humain, licence ou macOS avec une preuve CPU ou un simple test unitaire.

## Invariants

- aucun GPU loué, cloud payant ou API payante ; CUDA sur la RTX 4080 locale seulement ;
- ne pas distribuer de poids ; séparer licence du code, checkpoint, base, VAE et données ;
- ne pas qualifier le smoke actuel de benchmark S10, de Pareto ou de preuve qualité ;
- ne pas modifier les artefacts ignorés sous `benchmarks/`, `evidence/` ou `evaluations/`
  sauf lors d'un run explicitement prévu ;
- conserver les runs échoués et leurs diagnostics ;
- tout changement de contrat a une migration ou une compatibilité additive, des fixtures
  et un test de régression multi-OS ;
- les chemins relatifs portables d'artefacts, corpus, runs et sessions restent POSIX sur tous
  les OS et les anciens séparateurs Windows restent lisibles ; les chemins absolus de
  provenance restent natifs à l'hôte et sont redacted au transport ; la vérification d'un
  bundle prouve sa cohérence, pas son authenticité tant qu'aucune signature ou empreinte
  transférée séparément n'existe ;
- pas de PiSA géré, OSEDiff, AuraSR produit ou Tauri avant leurs gates existants.

Les identifiants `NG0` à `NG4` ci-dessous appartiennent uniquement à ce prochain goal. Ils ne
remplacent pas les gates normatifs `G0` à `G4` de la roadmap ; le gate normatif `G4` reste ouvert.

## Découpage ordonné

### NG0 — Baseline de reprise

- **État Windows (15 août 2026) :** gate automatisé exécuté sur Python 3.13.7 :
  générateurs, Ruff, slice mypy strict et `pip check` verts ; suite complète à 462 tests
  réussis, 2 skips autorisés et 82,19 % de couverture. Les `--basetemp` locaux sont ignorés
  explicitement ; les répertoires inaccessibles restent hors Git, sans nettoyage forcé.
- **Propriétaire :** `LUNA`
- **Effort :** `high`
- **Charge :** `S`
- **Dépendances :** lot de review du 15 août commité
- **Travail :** inventorier et fingerprinter le baseline existant sans reset, puis exécuter
  les générateurs en mode `--check`, Ruff, le slice mypy, la suite pytest avec un
  `--basetemp` local et `pip check`.
- **Gate :** aucune dérive non attribuée dans le périmètre suivi ; un worktree déjà sale est
  préservé et documenté, jamais nettoyé par hypothèse. Les échecs de permissions du temp
  global Windows sont distingués des échecs du dépôt.

### NG1 — Empreinte matérielle et contrat de mesure S10

- **État Windows (15 août 2026) :** contrat et intégration technique implémentés : identité
  source exacte, reçus `inventory`/`execution`, cache runtime v2, schémas run/session v6,
  mémoire CUDA typée, validation autonome de la qualification et vérification bundle. Le
  collecteur d'exécution est vérifié sur la RTX 4080 locale. Le runner répété et toute
  publication p50/p95 restent NG2.
- **Propriétaire :** `SOL`
- **Effort :** `xhigh`
- **Charge :** `L`
- **Dépendances :** NG0
- **Travail :** définir puis implémenter un reçu matériel versionné contenant au minimum GPU,
  pilote, runtime CUDA, version Torch/Spandrel, dtype réellement résolu, power mode quand
  observable et définition exacte de la mémoire. Y lier aussi la révision source de
  l'application et l'état dirty, avec un digest du package lorsque le pack n'embarque pas
  `.git`. Corriger l'identité du runtime cache CUDA pour qu'elle consomme ce reçu sans
  fallback silencieux. Ajouter un protocole séparant chargement, première inférence et
  répétitions warm, avec p50/p95 et débit.
- **Tests :** fixtures CPU/factices pour reçu complet, reçu incomplet, changement de pilote,
  changement de GPU/dtype/tiles et absence de `nvidia-smi`; compatibilité lecture des anciens
  runs.
- **Gate :** aucune session CUDA candidate à S10 n'est `qualified` si une composante CUDA
  exigée ou l'identité du code manque ; les anciens runs restent explicitement non qualifiés
  et les champs requis restent conditionnels au backend pour CPU et MLX. La mémoire PyTorch
  allouée n'est jamais présentée comme VRAM totale.

### NG2 — Runner RTX répété et preuve technique

- **État Windows (18 août 2026) :** runner et runbook exécutés sur la RTX 4080
  locale (`scripts/rtx/realplksr-repeated.ps1 -SkipDownload`). p50/p95 publiés
  uniquement depuis `benchmarks/rtx-4080/realplksr-repeated/machine-summary.json`
  pour 160×120→640×480, warmup=2, measured=5, BF16, driver 610.62. Le checkout
  était `git_dirty=true`. Pas de Pareto, pas de plancher qualité, pas d'énergie.
- **Propriétaire :** `LUNA` pour le runner, `SOL` pour la revue du protocole
- **Effort :** `high` puis `xhigh`
- **Charge :** `M`
- **Dépendances :** NG1
- **Travail :** étendre le runbook RTX pour exécuter full-frame et tiled sur les mêmes cas,
  avec warmup et répétitions paramétrables, sortie dédiée, reprise sûre et résumé machine.
  Faire échouer PowerShell dès qu'une commande ou un artefact obligatoire manque.
- **Preuve locale :** exécuter sur la RTX 4080 et conserver les nouveaux reçus/bundles hors
  Git ; publier uniquement des valeurs issues du rapport généré.
- **Gate :** p50/p95 ne sont publiés qu'avec le nombre de répétitions, les dimensions, tiles,
  dtype, pilote et modèle exacts. Aucun Pareto tant qu'un plancher qualité commun n'existe pas.

### NG3 — Calibration seams et déterminisme

- **État Windows (18 août 2026) :** protocole figé `seam-calibration-v1`,
  générateur de mires, split calibration/holdout, replay bit-exact du détecteur
  et étude `not-a-gate`. Observation RTX tiled `technical-seams` enregistrée
  sans servir au seuil. Revue visuelle humaine et claim `deterministic` restent
  ouverts.
- **Propriétaire :** `SOL`
- **Effort :** `xhigh`
- **Charge :** `L`
- **Dépendances :** NG2 et sorties tiled réelles
- **Travail :** construire des mires avec coutures injectées à offsets/amplitudes connus,
  séparer calibration et holdout, rejouer full/tiled plusieurs fois et mesurer stabilité des
  hashes ou tolérance nommée. Confronter les sentinelles aux sorties RTX réelles sans calibrer
  sur le holdout.
- **Tests :** non-régression sur couture absente, couture injectée, vraie arête traversant une
  frontière et changement d'échelle/tile overlap.
- **Gate :** aucun badge pass/fail et aucun claim `deterministic` sans seuil préenregistré,
  holdout intact et revue visuelle humaine ciblée.

### NG4 — Consolidation du smoke Real-PLKSR et transfert macOS

- **État Windows (18 août 2026) :** paquet `exports/rtx-4080-transfer-v1/`
  (bundles vérifiés ici, evaluator aveugle, reçu redacted, `winner=null`).
  Workspace local full/tiled sur `technical-seams` pour inspection, pas pour
  voter. La vérification hors machine et les votes restent un gate Mac.
- **Propriétaire :** `LUNA`
- **Effort :** `high`
- **Charge :** `M` + gate Mac
- **Dépendances :** NG2 ; NG3 peut rester partiel
- **Travail Windows :** produire un manifeste de transfert avec SHA-256 des deux bundles,
  reçu matériel redacted et commandes exactes de vérification. Préparer la comparaison sur un
  corpus commun, sans déclarer vainqueur.
- **Travail macOS :** vérifier les bundles hors machine sans exécuter CUDA, importer les sessions,
  remplir l'A/B full/tiled avant lecture de l'answer key, puis préparer une comparaison de
  **sorties** CUDA↔MLX sur cases communes. Les timings et mémoires restent des profils séparés
  par hôte ; aucun ratio RTX/Mac ni Pareto fusionné.
- **Gate :** la partie Mac reste ouverte tant que ces commandes n'ont pas réellement tourné
  sur le Mac. Une vérification sur le même PC ne la ferme pas et NG4 ne ferme ni S2 ni le
  gate normatif G4.

## Hors scope de ce goal

- PiSA-SR reste un worker de recherche externe tant que chemins, hashes et frontières de
  licence ne sont pas résolus ; son exécution peut être un goal séparé ;
- **État Windows (20 août 2026) :** le slot
  `realesrgan-x4plus-control`, son admission `research-external-only` et le runbook RTX
  opt-in sont préparés. Aucun poids n'a été téléchargé et aucune exécution n'est revendiquée.
  La licence des poids, la fidélité de conversion, les preuves RTX et le transfert Mac restent
  ouverts ;
- Real-ESRGAN reste le contrôle requis par S2. Sa préparation statique n'autorise ni promotion
  produit, ni redistribution, ni fermeture de S2 ;
- ADR 0001/0002 et §7.1 doivent être acceptés avant toute priorité Tauri/React ;
- études humaines larges, claims commerciaux, Topaz et shootout génératif restent séparés.

## Prompt `/goal` prêt à coller

```text
Poursuis Raster_Upscale depuis le checkout Windows courant. Utilise uniquement des agents
LUNA (effort high) et SOL (effort xhigh), jamais Terra. Exécute docs/NEXT_GOAL_LUNA_SOL.md
dans l'ordre NG0 → NG4. Commence par vérifier le baseline et les preuves existantes. Préserve
le worktree et les artefacts utilisateur, ajoute des tests de régression multi-OS, et ne ferme
aucun gate matériel, humain, licence ou macOS par inférence. CUDA reste local à la RTX 4080,
sans dépense. Ne lance ni nouveau moteur génératif ni UI produit. À chaque lot, mets à jour
docs/roadmap-state.yaml puis régénère STATUS.md, fournis les commandes de preuve et distingue
test technique, mesure smoke, qualification reproductible et claim qualité.
```

## Sortie attendue

Le goal est techniquement réussi quand NG0–NG2 et la partie automatisée de NG3 sont verts sur
Windows, que les nouveaux artefacts RTX vérifient localement et que le paquet NG4 est prêt.
La revue humaine ciblée de NG3 et la vérification hors machine de NG4 restent des gates externes
explicites ; elles ne sont closes qu'après exécution réelle.
