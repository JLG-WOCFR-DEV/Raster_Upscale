# Roadmap d’exécution Terra / Luna

État de référence : 9 août 2026, branche `main` au commit `a0f4bb1`, complétée par le lot
de durcissement présent dans le worktree.

Cette roadmap ne traite pas chaque idée comme une obligation. Elle ordonne uniquement les
options et améliorations qui renforcent le produit sans affaiblir sa reproductibilité.

État d'exécution local au 11 août 2026 : `G0`, `G1` et `G2` sont intégrés et validés ; `J1` à
`J10` sont implémentés. L'option GitHub « immutable releases » reste volontairement différée à la demande
du propriétaire et ne remet pas en cause l'immuabilité des artefacts construits localement.
`M1`, `M2` et `M3` sont implémentés : le noyau fonctionnel commun des workers est couvert directement,
et les sept rankers partagent désormais le même chargement typé, les mêmes jointures et les
mêmes exports atomiques. `run.json` est leur source de vérité ; `session.json` n'est qu'un index
rétrocompatible. Les axes, profils, IC descriptifs, strates et fronts de Pareto sont versionnés,
sans score global implicite. La fondation `M4` est intégrée : diagnostics et lectures du catalogue
de modèles constituent sa première tranche. La seconde déplace toutes les mutations du cache de modèles
derrière un service typé ; la troisième fait de même pour l'export et la validation canonique des
recettes. Le rendu des enveloppes machine, erreurs, interruptions, preflights et conflits est
également centralisé hors du monolithe. `M5` peut maintenant extraire les sous-apps une par une ;
les services des autres domaines seront introduits au fil de ces extractions. Sa première tranche,
la sous-app `models`, est extraite avec un snapshot golden de son aide et les contrats JSON/codes
existants inchangés. La seconde applique le même contrat à `recipe`, la troisième à `bundle` sans
dupliquer les opérations transactionnelles de `bundles.archive`, et la quatrième à `evaluation`
avec les contrats de synthèse JSON et de conflit préservés. La cinquième isole les diagnostics
`session inspect/compare`, sans déplacer de logique de calcul ; la sixième regroupe les exports
challenge commercial et NVIDIA avec leur résolution de conflits inchangée. La septième isole les
cinq commandes `corpus`, y compris l'extraction FUNSD confinée et les valeurs de matrice versionnées.
La huitième déplace `batch run` comme une unité, avec géométrie, recette, livraison, reprise,
annulation et résultat partiel inchangés. La neuvième isole `benchmark run` avec le même fingerprint,
gate de provenance, reprise, annulation et résumé agrégé. Les dixième et onzième tranches isolent
enfin `campaign` et `judge`, en partageant les opérations génériques de journal, interruption et
reprise sans déplacer la planification métier. `M5` est donc terminé : `cli.py` ne conserve que le
câblage des sous-apps et les commandes racine, et chaque sous-app possède un snapshot golden de son
aide publique.
`M6` est également terminé : mypy 2.x vérifie en mode strict les contrats, migrations, services et
le protocole worker sur Python 3.12, sans ignore global. La référence complète des commandes est
générée depuis l'arbre Typer, versionnée et contrôlée par les tests, la CI et le gate de release.
La tranche locale de `M7` est intégrée : catalogue et rapports de probes versionnés, providers
demandés/réels, licences, formats à risque et plan de bakeoff ncnn/ONNX Runtime sont exposés sans
transformer une disponibilité en qualification. `M7` reste ouvert tant que les seuils ne sont pas
gelés et que les lanes Windows NVIDIA/AMD/Intel, Apple Silicon et CPU ne sont pas mesurées.
La tranche locale de `M8` est également intégrée : les 32 métriques enregistrées sont rattachées
une seule fois à neuf manifestes d'évaluateurs, avec packages, poids connus, prétraitement,
couleur/transfert, alignement, dtype/device, agrégation, licences et preuves de développement
séparées d'un futur test gelé. Les rapports conservent versions résolues et hash du module source.
`M8` reste ouvert pour la parité officielle LPIPS/DISTS/FaceNet/PaddleOCR, les pins de poids OCR et
la calibration humaine ; aucun évaluateur n'est aujourd'hui `human-calibrated`.
`P1` est intégré localement : `session workspace` construit transactionnellement un viewer HTML
portable depuis deux à quatre sessions d'un même corpus. Il confine et re-hashe les artefacts de
`run.json`, refuse les entrées ou géométries divergentes, et expose grille, split, différence,
pan/zoom synchronisé, 100 %, ROI, filtres, métriques brutes et exports JSON/PNG sans classement ni
score global. Son manifeste `comparison-workspace-v1` est versionné et exporté en JSON Schema.
`P2` est intégré localement : chaque nouveau run émet un sidecar reference-free versionné pour la
géométrie, l'alpha, l'ICC, le clipping RGB encodé, la redégradation et les raccords de tuiles. Les
signaux gardent protocole, disponibilité, calibration et limite d'interprétation ; aucun verdict,
badge pass/fail ni agrégat n'existe dans le schéma. Le rapport et le workspace v2 les présentent par
catégorie, et les bundles contrôlent le hash du sidecar.
La tranche locale de `P3` est intégrée : le batch v4 distingue dimensions encodées et orientées,
fige profondeur/alpha/ICC/EXIF/GPS/thumbnail, applique une politique de livraison sûre vérifiée
après encodage et migre l'historique en `legacy-partial` sans fabriquer d'observations. Le protocole
`large-image-transport-v1` compare Pillow et libvips dans des processus séparés sur RGB+ICC, RGBA
et 16 bits, sans champ de gagnant ni ajout automatique de dépendance. Le smoke Pillow est vert ;
`P3` reste ouvert car pyvips/libvips n'est pas disponible localement et parce que S5 bloque encore
l'activation du 16 bits.
La fondation locale de `S5` est amorcée : un rapport versionné refuse les images RGB non profilées,
transforme chaque profil vers Lab D50, calcule CIEDE2000 contre les paires de référence publiées et
sépare une comparaison sRGB linéarisée. Il reste explicitement `exploratory`, `uncalibrated` et
`quantized-8-bit` ; aucune sortie 16 bits, aucun seuil ni claim couleur n'est activé. S5 reste ouvert
pour le chemin haute précision, les fixtures wide-gamut/16 bits portables et la calibration.
`S0` est intégré localement : une évaluation stricte couvre besoin produit, code, assets, données
d'entraînement, plateformes, ressources, tiling, déterminisme, hallucination et distribution. Le
rapport lie manifeste et évaluation par SHA-256 et ne produit que `eligible-for-human-review` ou
`research-external-only`, avec `automatic_admission: false` dans tous les cas. Le gate ne modifie
jamais le manifeste, n'ajoute aucun moteur et ne remplace pas la décision humaine d'admission.

Elle s'appuie sur l'[état de l'art open source et commercial au 9 août
2026](STATE_OF_THE_ART_2026.md). Une capacité décrite par un fournisseur ou un papier reste
un fait documentaire, pas une performance acquise par Raster_Upscale tant qu'elle n'a pas
été rejouée dans le lab.

## Comment lire les affectations

| Champ | Valeurs | Interprétation |
| --- | --- | --- |
| Modèle | `Terra`, `Luna` | Terra pour architecture, état, migrations, sécurité et science ; Luna pour une implémentation bornée derrière un contrat clair. |
| Raisonnement | `medium`, `high`, `xhigh` | Effort de raisonnement recommandé au modèle. |
| Réalisation | `S`, `M`, `L`, `XL` | `S` < 1 session ; `M` 1–2 sessions ; `L` 3–5 sessions ; `XL` > 5 sessions ou dépendance à du matériel/des humains. |

Les charges incluent tests et documentation, mais pas le temps de calcul d’un benchmark ni
la disponibilité d’un Mac, d’un RTX ou d’évaluateurs humains.

## Cible produit

Raster_Upscale doit devenir un upscaler desktop local dont la CLI reste le backend de
référence. Une action lancée depuis l’UI et la même action lancée depuis la CLI doivent
produire les mêmes plans, hashes, états, artefacts et preuves.

Ordre obligatoire :

```text
intégrité des preuves
  → contrat machine stable
    → jobs annulables et reprenables
      → batch et sorties produit
        → comparaison et livraison couleur
          → shell desktop
            → recommandations commerciales/statistiques
```

## Ce que l'état de l'art 2026 change

| Signal vérifié | Décision pour Raster_Upscale |
| --- | --- |
| NTIRE 2026 sépare restauration et perception ; le compromis perception–distorsion interdit un « meilleur » universel | Conserver des axes `fidelity`, `perception`, `task` et `risk` séparés ; aucun score global par défaut. |
| Le track mobile NTIRE combine qualité et vitesse ; le track visage vérifie aussi l'identité | Qualifier chaque moteur par latence, mémoire et taille en plus de la qualité ; tout traitement visage reste opt-in et soumis à un gate identité. |
| PiSA, OSEDiff et VOSR convergent vers du génératif one-step contrôlable | Exposer l'intention d'invention, jamais un curseur opaque ; n'admettre qu'un moteur qui couvre un besoin non satisfait. |
| Topaz, Adobe, ON1, Magnific et les services API convergent sur intention, batch, comparaison et export | Ces quatre blocs forment la parité produit minimale ; masques, retouche et édition photo générale restent hors scope. |
| Adobe a annoncé en juin 2026 un accord pour acquérir Topaz Labs | Ne pas bâtir le produit comme simple clone d'un catalogue propriétaire en consolidation ; défendre le local, l'interopérabilité, les preuves et un challenge commercial rejouable par version. |
| Spandrel et OpenModelDB rendent des centaines de poids accessibles, avec licences et formats hétérogènes | Garder un registre curaté et une allow-list ; ne jamais transformer le gestionnaire en marketplace ni charger automatiquement un poids communautaire. |
| Les sorties génératives peuvent sembler meilleures tout en inventant texte, identité ou texture | Afficher le moteur réel, son domaine mesuré et un niveau de risque ; corréler tout scorer d'hallucination avec des jugements humains avant usage décisionnel. |

La différenciation défendable n'est donc pas « plus de modèles ». C'est une expérience au
niveau du marché sur intention, batch, comparaison et export, avec des preuves, limites et
coûts que les produits boîte noire exposent peu.

## Version 0.5.1 — Intégrité avant fonctionnalités

Objectif : rendre le socle sûr pour les longues exécutions et réconcilier la release avec
les faits actuels.

| ID | Amélioration | Modèle | Raisonnement | Réalisation | Dépendances | Définition de done |
| --- | --- | --- | --- | --- | --- | --- |
| I1 | Intégrer le lot de durcissement courant par commits atomiques et réconcilier `ROADMAP`, `STATUS`, notes de release et checksum documenté | Terra | high | M | aucune | Diff relue ; wheel/test/checksum générés ensemble ; aucun document ne conserve un hash ou un résultat obsolète. |
| I2 | Requalifier les sessions MFLUX historiques étiquetées `fp16` | Terra | xhigh | L + Mac | correctif dtype présent | Les anciens résultats sont marqués `precision_unverified` ou rejoués ; `requested_dtype` et `actual_dtype` sont distincts ; scoreboards régénérés. |
| I3 | Introduire les états worker `healthy`, `poisoned`, `closed` | Terra | xhigh | L | tests de contrat worker | Timeout, mismatch protocole ou sortie process capturent les diagnostics, terminent la session et interdisent sa réutilisation ; restart explicite testé. |
| I4 | Étendre les écritures atomiques à tous les états canoniques | Terra | high | L | helper atomique existant | `run.json`, `session.json`, campagnes, reçus et commandes de load résistent aux crashs avant/après replace ; fsync fichier et répertoire ; jamais de JSON tronqué. |
| I5 | Rendre les evidence bundles transactionnels et stricts sur leur arbre source | Terra | high | L | I4 | Extraction en staging puis swap ; ancienne destination intacte si échec ; overwrite sans fichiers obsolètes ; symlinks/fichiers spéciaux rejetés ; seuls les fichiers déclarés sont inclus. |
| I6 | Borner stdout/stderr et la mémoire des workers | Terra | high | L | I3 | One-shot streamé sans `capture_output` illimité ; cap/rotation persistante ; pipes drainés ; métriques `truncated` et `dropped_bytes` ; test avec worker bavard. |
| I7 | Réduire l'environnement transmis aux workers | Terra | high | M | tests d'environnements | Allow-list par défaut, passthrough explicite dans le manifeste ; faux tokens AWS/GitHub/HF absents du child ; variables CUDA/MLX requises documentées. |
| I8 | Compléter les tests critiques et les jobs extras | Luna | high | L | I3–I7 spécifiés | Tests directs campagne/XFUND/readiness/PiSA ; jobs Spandrel et Face ; allow-list des skips ; zéro skip inattendu dans les jobs extras. |
| I9 | Durcir la supply chain des modèles | Terra | xhigh | L | I7, A7 spécifié | `safetensors` préféré ; `.pth/.pkl/.ckpt` quarantenés dans un worker sans réseau et à privilèges réduits ; `trust_remote_code` interdit ; taille/hash vérifiés avant chargement ; provenance, scanner et décision de confiance enregistrés. |

Gate `G0` : CI core verte sur Python 3.11–3.13 et les trois OS, extras verts, release
réconciliée, aucune session officielle avec précision ou assets ambigus.

Les lignes I3, I5, I6 et I7 peuvent être développées en parallèle après accord sur leurs
contrats. I8 suit leurs interfaces stabilisées ; I9 réutilise l'isolation d'I7.

## Version 0.6 — Contrat machine et automatisation

Objectif : faire de la CLI une API fiable pour scripts, agents et future UI.

| ID | Option ou amélioration | Modèle | Raisonnement | Réalisation | Dépendances | Définition de done |
| --- | --- | --- | --- | --- | --- | --- |
| A1 | Versionner les schémas et leurs migrations | Terra | xhigh | L | G0 | Lecteurs v1→v2 ; fixtures golden d’anciens runs/sessions/bundles ; JSON Schema exporté ; politique additive documentée. |
| A2 | Définir une enveloppe de résultat machine et un flux d’événements | Terra | xhigh | L | A1 | Contrat `{schema_version, command, status, result, warnings, error}` et événements `started/progress/artifact/warning/completed/failed` ; transport sans mélange texte/JSON. |
| A3 | Déployer `--json` sur les commandes automatisables | Luna | high | L | A2 | `version`, modèles, `run`, benchmark, évaluation, campagne et juges ont des snapshots JSON stables ; stdout ne contient aucun bruit en mode machine. |
| A4 | Uniformiser erreurs et codes de sortie | Luna | high | M | A2 | `0` succès total, `1` exécution partielle/échouée, `2` usage/configuration ; même taxonomie dans toutes les sous-commandes. |
| A5 | Ajouter un préflight hashé et `--dry-run` | Luna | high | M | A1, A2 | Valide corpus, paramètres, device/dtype, assets, licence, juges, espace et collisions sans modèle chargé ni mutation ; le plan exécuté porte le même hash. |
| A6 | Uniformiser les politiques de mutation | Luna | high | M | A4, A5 | `--overwrite`, `--yes` seulement lorsqu’utile et `--on-conflict fail\|skip\|rename\|overwrite` sur les commandes concernées ; comportement testé. |
| A7 | Ajouter provenance multi-assets et `reproducibility_status` | Terra | xhigh | XL | A1 | Checkpoint, base, VAE, tokenizer et code ont révision immuable, hash fichier/arbre et fingerprint d'environnement ; benchmark officiel refusé ou marqué non qualifié si incomplet. |
| A8 | Automatiser une release immuable | Luna | high | M | A1, G0 | Wheel + sdist construits en CI, install smoke hors source, tag = version, checksum/docs issus du même artefact, actions pinnées, impossible de republier silencieusement `0.5.0`. |
| A9 | Séparer les contrats modèle et runtime | Terra | xhigh | L | A1, A7, I9 | Le modèle déclare famille, domaines, scale natif, canaux, tiling, contrôles et licences ; le runtime déclare Torch/MLX/ORT/ncnn, provider, device, précision, conversion et cache ; valeurs demandées et réellement résolues sont conservées, sans fallback silencieux. |
| A10 | Versionner les profils de confidentialité des bundles | Terra puis Luna | high | M | A1, I5 | `strict\|structured\|none` ont une sémantique stable ; `strict` expurge et scanne JSON/YAML/JSONL/TXT/LOG/HTML/CSV, publie un statut par fichier et échoue fermé ; tests sans chemin `HOME`/temp ni secret factice. |

Gate `G1` : chaque commande possède un contrat human/JSON testé, les erreurs sont stables,
les migrations relisent les preuves 0.5 et un benchmark qualifié expose toute sa provenance
ainsi que ses capacités résolues.

## Version 0.7 — Moteur de jobs, reprise et batch

Objectif : traiter de longues séries d’images sans perdre le travail ni confondre sortie
produit et preuve canonique.

| ID | Option ou amélioration | Modèle | Raisonnement | Réalisation | Dépendances | Définition de done |
| --- | --- | --- | --- | --- | --- | --- |
| J1 | Définir le fingerprint et le journal durable d’un job | Terra | xhigh | XL | G1, I4 | Identité = corpus/entrée + manifeste/assets + paramètres + seed + version protocole ; états `planned/running/interrupted/partial/succeeded/failed/cancelled` migrables et auditables. |
| J2 | Ajouter progression et ETA prudente | Luna | high | M | A2, J1 | Progression par phase/case, temps écoulé, ETA marquée estimative ; modes human et machine ; aucune attente silencieuse pendant le chargement modèle. |
| J3 | Ajouter annulation propre | Terra | xhigh | L | I3, J1 | SIGINT/UI cancel marque l’état, ferme ou empoisonne le worker, conserve les succès vérifiés et laisse un journal reprenable. |
| J4 | Ajouter `--resume`, `--rerun-failed` et `--retry N` | Terra | xhigh | XL | J1–J3 | Kill/restart testé ; aucun succès réutilisé si un hash diverge ; historique des tentatives conservé ; résultat équivalent à un run frais. |
| J5 | Ajouter un batch utilisateur hors corpus | Terra | high | L | J1–J4 | Fichiers/dossiers/globs, ordre déterministe, pipeline borné decode → une lane GPU → encode avec backpressure, un chargement modèle, destination/nommage explicites, statut par fichier et conservation d'arborescence optionnelle. |
| J6 | Séparer artefact canonique et livrable | Terra | high | L | J5 | Le PNG canonique reste inchangé ; le livrable dérivé enregistre format, profil couleur, profondeur, qualité, transformations et hash ; politique de conflit appliquée seulement au dérivé. |
| J7 | Ajouter intentions et recettes versionnées | Terra | xhigh | L | A7, A9, J5 | Intention `faithful\|restore\|creative-experimental` et domaine `photo\|portrait\|document-text\|illustration-screen\|archive` résolvent un plan explicite ; l'intermédiaire fidèle est conservé et toute passe générative devient un artefact distinct, réversible et étiqueté ; import/export de recette ; aucune recette « recommandée » avant qualification dans son domaine. |
| J8 | Compléter le gestionnaire de modèles | Luna | high | L | A7, A9, J2 | États installed/verified/runtime-ready/missing-assets/licence-unresolved, taille et espace, licences séparées pour code/poids/base/VAE/données, format de sérialisation et niveau de confiance visibles ; download reprenable ; aucun poids non sûr chargé implicitement. |
| J9 | Ajouter les cibles de taille produit | Luna | high | M | J5, J6, A9 | Scale, largeur/hauteur, côté long, mégapixels, taille physique + PPI et restauration `1x` sont exclusifs, validés au préflight et enregistrés ; aucune géométrie ou interpolation cachée. |
| J10 | Rendre le cache runtime reproductible | Terra | xhigh | L | A9, J1 | Clé = poids + graphe converti + runtime/provider + GPU/pilote + précision + profils de formes + tiles ; incompatibilité reconstruit explicitement le cache et apparaît dans événements et provenance. |

Options CLI cibles pour cette version :

- `--json` et événements structurés selon A2 ;
- `--dry-run` ;
- `--resume SESSION`, `--rerun-failed`, `--retry N` ;
- `--progress auto|plain|off` ;
- `--on-conflict fail|skip|rename|overwrite` ;
- `--preset NAME` et surcharges avancées enregistrées ;
- `--intent faithful|restore|creative-experimental` et
  `--domain photo|portrait|document-text|illustration-screen|archive`, résolus en recette
  avant exécution ;
- une seule cible parmi `--scale`, `--width/--height`, `--long-edge`, `--megapixels`,
  `--physical-width/--physical-height` + `--physical-unit` + `--ppi`, ou `--restore-1x` ;
- `--output-dir` pour les livrables, distinct du store de preuves ;
- `--output-format`, `--quality` et `--bit-depth`, validés selon le format et enregistrés ;
- `--metadata safe|strip|copy` et `--color preserve|srgb` seulement après validation J6 et S5 ;
- `bundle create --privacy strict|structured|none` selon A10 ;
- `--max-download-bytes` exposé par configuration et préflight.

Gate `G2` : une campagne interrompue reprend sans recalculer les succès valides, toute reprise
est traçable, et batch/CLI/UI potentielle utilisent le même journal de jobs.

## Réduction du coût de maintenance après gel des contrats

Ces travaux deviennent utiles après G2 ; avant, ils risqueraient surtout de déplacer du code
pendant que ses contrats changent.

| ID | Amélioration | Modèle | Raisonnement | Réalisation | Dépendances | Définition de done |
| --- | --- | --- | --- | --- | --- | --- |
| M1 | Noyau fonctionnel commun des workers par callbacks | Terra | high | L | I3, I6, I8 | Boucle load/run/shutdown/error commune, contrats reference/MFLUX/PiSA, compatibilité Python 3.10 ; pas de mixin. |
| M2 | Moteur de ranking partagé | Terra | high | L | A1 | `run.json` source de vérité, session comme index/agrégat ; jointures case/ROI et exports communs ; parité golden avec les sept scripts. |
| M3 | Registre de métriques et profils de benchmark | Terra | xhigh | L | M2 | Axe `fidelity\|perception\|task\|risk\|cost`, libellé, unité, meilleur sens, domaine, calibration et protocole ne sont plus codés en dur ; résultats bruts, IC et strates sont conservés ; le rapport expose le front de Pareto ; un composite n'existe que dans un profil nommé et conserve ses composantes. |
| M4 | Couche services puis split progressif de `cli.py` | Terra | high | XL | G2 | Commandes Typer minces, services testables sans `CliRunner`, erreurs/JSON centralisés ; déplacement domaine par domaine, jamais big-bang. |
| M5 | Implémenter chaque extraction CLI bornée | Luna | high | M par sous-app | M4 | Snapshots `--help`, JSON et codes de sortie inchangés pour chaque sous-app déplacée. |
| M6 | Type-check progressif et référence CLI générée | Luna | high | M | A1, M4 | Schémas/protocoles/services sous pyright ou mypy strict progressif ; docs de commandes générées et vérifiées en CI. |
| M7 | Qualifier les backends d'inférence au lieu de les multiplier | Terra | xhigh | XL | A7, A9, G2 | Matrice Spandrel/PyTorch, CUDA, MLX et bakeoff ncnn vs ONNX Runtime sur Windows NVIDIA/AMD/Intel, macOS et CPU ; providers demandés/réels, parité, sécurité, licence et mémoire documentés ; au plus un runtime rapide portable retenu initialement. |
| M8 | Versionner les manifestes des évaluateurs | Terra puis Luna | xhigh puis high | L | A1, A7, M3 | Chaque métrique fixe package/commit, poids, prétraitement, espace couleur/transfert, recadrage/alignement, dtype/device, agrégation et licence ; fixtures golden contre l'implémentation officielle ; statut `exploratory\|human-calibrated\|rejected` ; développement et test final gelé sont séparés. |

## Version 0.8 — Produit visible avant Tauri

Objectif : valider les workflows et la visualisation dans des artefacts HTML portables avant
d’engager le packaging desktop.

| ID | Option produit | Modèle | Raisonnement | Réalisation | Dépendances | Définition de done |
| --- | --- | --- | --- | --- | --- | --- |
| P1 | Workspace de comparaison statique multi-session | Luna | high | L | M2, M3 | Original + deux à quatre candidats, pan/zoom synchronisé, split, différence, 100 %, ROI, filtres et métriques dynamiques, export de la vue ; aucune note globale par défaut. |
| P2 | Garde-fous post-traitement sans référence | Terra | high | L | M3, J6 | Géométrie, alpha, ICC, clipping, redégradation et seams présentés séparément ; un diagnostic non calibré ne devient jamais un badge pass/fail. |
| P3 | Formats et métadonnées de livraison | Terra | xhigh | XL | J6, J9, S5 | PNG/TIFF lossless d'abord, JPEG/WebP ensuite ; alpha, profondeur, orientation EXIF, ICC, GPS et thumbnails ont une politique explicite ; Pillow vs libvips est benchmarké sur grandes images avant toute nouvelle dépendance. |
| P4 | Conseiller moteur explicable | Terra | xhigh | L | J7, G4 | Plusieurs choix avec compromis fidélité/perception/tâche/risque/coût séparés, position sur le front de Pareto, domaine des preuves et statut `documented\|measured\|qualified\|experimental` affichés ; il refuse de recommander hors domaine et ne sélectionne jamais silencieusement. |

## Gate scientifique avant le shell desktop

| ID | Travail | Modèle | Raisonnement | Réalisation | Dépendances | Définition de done |
| --- | --- | --- | --- | --- | --- | --- |
| S0 | Créer le gate d'admission d'un moteur | Terra | xhigh | M | A7, A9 | Code, poids, base, VAE, datasets et formats de sérialisation ont licences/revisions/hashes ; besoin produit, plateformes, tiling, déterminisme, disque/VRAM et risque d'hallucination sont documentés ; sinon statut recherche externe seulement. |
| S1 | Rejouer MFLUX fp16/bf16/q8 | Terra | xhigh | L + Mac | I2, A7 | Comparaison contrôlée avec précision réellement enregistrée. |
| S2 | Exécuter Real-PLKSR et le contrôle Real-ESRGAN sur RTX | Terra | xhigh | XL + RTX | S0 | Baseline classique + SeedVR2 + deux profils open rapides partagent corpus, géométrie et tiles ; bundles vérifiés sur une autre machine ; aucune intégration produit implicite. |
| S3 | Calibrer seams et déterminisme | Terra | xhigh | L + calcul | S1, S2 | Répétitions, full-frame/tiled, seeds, dtype et quantification réellement appliqués ; égalité de hash ou tolérance nommée ; seams calibrés contre de vrais outputs ; aucun claim `deterministic` sans preuve. |
| S4 | Étude humaine apte à soutenir une allégation | Terra | xhigh | XL + humains | P1, M8, S6, S7 | Critère principal et marge pratique préenregistrés ; ordre et position randomisés, moteur masqué, écran/zoom documentés, sélection des évaluateurs et contrôles d'attention ; taille issue d'une analyse de puissance, avec 15 jugements indépendants par paire comme plancher par défaut à justifier ; égalités/abstentions, effets, IC par bootstrap groupé ou modèle hiérarchique et comparaisons multiples. |
| S5 | Couleur scène-linéaire et politique EXIF | Terra | xhigh | XL | P2 | ICC, wide gamut, 16 bits, Delta-E et metadata testés ; bloque tout claim « pro color ». |
| S6 | Localiser les hallucinations et mesurer le risque stochastique | Terra | xhigh | XL | S3, S7, M8 | Stress suite contrôlée pour caractères/chiffres, traits, visages, objets et textures, avec masques GT ; ajouts et suppressions séparés ; probabilité d'au moins une hallucination et pire quantile sur plusieurs seeds ; validation humaine ciblée ; aucun VLM n'est vérité terrain et `best-of-n` reste interdit. |
| S7 | Construire une distribution de dégradations représentative | Terra | xhigh | XL | M3, M8, S2 | Distribution synthétique versionnée et corpus réels séparés ; strates/medoids représentatifs ; test final sur appareils, captures ou domaines non vus ; résultats par strate, pire décile, taux d'acceptation face à LR/Lanczos et stabilité au rééchantillonnage. |
| S8 | Créer un gate documentaire réellement downstream | Terra | xhigh | L | S7, M8 | LR natif, Lanczos et SR comparés sur GT textuel ; CER/WER, chiffres, champs structurés et tâche d'extraction/raisonnement ; EN/FR, ×2/×4, réel/synthétique et sévérités séparés ; un second OCR est requis pour un claim générique. |
| S9 | Créer un gate portraits identité + anomalies | Terra | xhigh | XL | S7, M8 | Détection/alignement et échecs comptés ; FaceNet complété par AdaFace ou ArcFace sans moyenne opaque ; landmarks/parsing et anomalies localisées ; identités tenues à l'écart ; seuils calibrés par source et dégradation ; aucun claim biométrique. |
| S10 | Publier le Pareto qualité/coût sur le matériel cible | Terra puis Luna | high | L + matériel | S1–S3, M3 | Profils Mac/RTX/CPU ; load, première inférence, warm p50/p95, débit, coût batch, RSS/VRAM, disque et énergie quand mesurable ; tailles, dtype, tiles et power mode fixés ; aucune comparaison de vitesse sous un plancher qualité. |
| S11 | Rejouer un challenge commercial versionné | Terra | xhigh | L + licences apps | S4, S7, S8/S9 selon domaine | Topaz puis au moins un flux Adobe/ON1 ou cloud sont importés avec version, modèle, preset, local/cloud et géométrie ; mêmes cases et votes aveugles ; condition obligatoire à tout claim comparatif. |
| S12 | Conduire un shootout génératif borné | Terra | xhigh | XL + RTX + humains | S0, S6, S7, S10 | PiSA, OSEDiff et VOSR sont évalués comme candidats externes ; un seul entre au produit uniquement s'il couvre un besoin non satisfait et passe licences, provenance, Pareto coût/qualité et hallucination. |

Gate `G4` : les résultats Mac corrigés et CUDA partagent le même protocole, tous les assets
sont pinnés, les preuves se vérifient cross-machine, qualité/risque/coût sont publiés par
domaine et l'étude humaine satisfait S4. S8 et S9 bloquent seulement les presets et claims
de leurs domaines. S11 ne bloque pas l'alpha mais tout claim commercial ; S12 ne bloque pas
l'alpha mais tout ajout de moteur génératif. Les recettes J7 peuvent exister avant G4 sous
statut expérimental, jamais comme recommandation.

## Version 0.9 — Shell desktop alpha

Les spécifications et prototypes visuels peuvent commencer avant G4. Le shell produit ne
doit pas devenir la priorité d’implémentation avant G4.

| ID | Option app | Modèle | Raisonnement | Réalisation | Dépendances | Définition de done |
| --- | --- | --- | --- | --- | --- | --- |
| U1 | Pont Tauri ↔ contrôleur Python persistant | Terra | xhigh | XL | G2, A2 | Sidecar allowlisté, handshake de schéma, IPC/événements bornés et capacités filesystem minimales ; l'UI ne parse jamais le texte humain ; lifecycle et crash recovery E2E. |
| U2 | Shell, onboarding, doctor et modes Simple/Lab | Luna | high | L | U1 | Drag-and-drop, intentions guidées, moteur/recette résolus visibles, contrôles avancés générés depuis A9 ; le créatif est explicitement expérimental ; navigation clavier et reduced motion. |
| U3 | Queue batch | Terra | high | L état + L UI | U1, J4, J5 | Add/reorder/pause entre jobs/cancel/retry/resume ; un job GPU par défaut ; redémarrage app récupérable. |
| U4 | Viewer et preview comparative | Luna | high | L | U1, P1 | Zoom/pan synchronisé, split, grille de deux à quatre candidats, 100 %, ROIs/diff ; previews mises en cache par plan hashé et mémoire bornée sur grandes images. |
| U5 | Modèles, licences et cache | Luna | high | L | U1, J8 | Install/progression/verify/remove, espace disque, carte code/poids/assets/runtime, format de sérialisation, statut de preuve et raisons exactes d'un état non prêt. |
| U6 | Historique, recettes, preuves et exports | Luna | high | M | U1, J1, J6, J7 | Recherche locale, réouverture d'un run, import/export de recette, livrable/evidence, challenge externe et diagnostics redacted opt-in ; aucun compte ni cloud. |

Écrans alpha : `Upscale`, `Queue`, `Compare`, `Models`, `History`, `Diagnostics`.

Gate alpha : Lanczos et le worker fixture passent en E2E CLI/UI, une annulation est
reprenable, les hashes sont identiques entre interfaces, aucune télémétrie n’existe et les
workflows essentiels sont accessibles au clavier.

## Version 1.0 — Critères de sortie

- installation/signature macOS et Windows reproductibles ;
- migrations de schémas et presets testées depuis la dernière version supportée ;
- queue, reprise, viewer, modèles et export stables ;
- parité produit sur intention, batch, comparaison et livraison, sans devenir un éditeur photo ;
- crash bundle local redacted et explicitement opt-in ;
- FR/EN cohérents ;
- budgets mémoire/CPU/GPU documentés ;
- aucune recommandation présentée comme mesurée hors de son domaine de preuve ;
- release automation et install smoke depuis les artefacts publiés.

## Watchlist moteurs et infrastructures

| Projet | Décision | Condition de réouverture |
| --- | --- | --- |
| Real-ESRGAN | Contrôle open source du benchmark, pas automatiquement un moteur produit | S2 démontre un profil qualité/vitesse utile au-delà de Real-PLKSR. |
| VOSR | Premier candidat image-native à surveiller après les moteurs actuels | S0 puis S12 ; audit des poids/VAEs/données et gain mesuré sur écrans/texte ou fidélité. |
| OSEDiff | Référence one-step, priorité inférieure à ses descendants PiSA/VOSR | S12 révèle un meilleur compromis réel sur le corpus cible. |
| PiSA-SR | Recherche externe seulement ; `LICENSE` annoncé mais absent au snapshot | Licence clarifiée et tous les assets SD2.1/RAM/checkpoint résolus avant download ou bundle géré. |
| SwinIR/HAT | Plafonds fidèles de recherche, non prioritaires pour le runtime | Gain utile contre Real-PLKSR sur cas réels, avec coût acceptable. |
| SUPIR/HYPIR/StableSR | Exclus du produit distribuable sous leurs licences actuelles | Licence commerciale explicite et avantage non couvert par S12. |
| Spandrel core | Frontière d'intégration curatée pour architectures permissives | Allow-list, tests de contrat, sérialisation sûre et licence de chaque poids. |
| libvips | Candidat I/O grandes images, pas une dépendance acquise | Benchmark P3 supérieur sur mémoire, ICC, alpha et 16 bits, avec packaging LGPL conforme. |

## À rejeter maintenant

- tout nouveau moteur qui contourne S0/S12 ou ne couvre aucun besoin mesuré ;
- `best-of-n` avant validation du scorer ;
- score qualité unique ou badge rouge/vert pour une métrique non calibrée ;
- auto-sélection silencieuse du contenu ou du moteur ;
- concurrence GPU par défaut ou pools de workers sans budget mémoire ;
- grand refactor isolé de `cli.py` ;
- mixin de workers ;
- claims « meilleur que Topaz » ;
- télémétrie, compte, cloud obligatoire ou upload implicite ;
- catalogue OpenModelDB non curaté, chargement automatique de `.pth`/`.pkl` ou marketplace ;
- éditeur nodal façon chaiNNer/ComfyUI et éditeur photo généraliste avant 1.0 ;
- UI décorative qui masque provenance, paramètres ou avertissements.

## À différer après 1.0

- auto-update ;
- workers distants, multi-GPU et ferme de rendu ;
- vidéo ;
- entraînement/fine-tuning ;
- marketplace de plugins ou de modèles ;
- watch folders et automatisations système permanentes.
- Content Credentials C2PA 2.4 signés ; conserver d'abord le sidecar de preuve, puis évaluer
  signature, identité et interopérabilité après stabilisation des exports.

Les prochaines actions mesurables sont le protocole P3 avec libvips sur les plateformes de
packaging, puis un transformeur S5 haute précision et des fixtures wide-gamut/16 bits portables.
La dépendance libvips, la sortie 16 bits et les options de conversion restent désactivées jusqu'à
ces résultats. Les mesures matérielles M7 et les validations externes M8 restent ouvertes et ne
doivent pas être simulées.
