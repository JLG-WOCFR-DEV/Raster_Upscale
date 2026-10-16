# Roadmap IA / effort — macOS puis Linux

> **Historique depuis le 16 octobre 2026.** L'ordre des travaux est fixé uniquement
> par [ROADMAP.md](../ROADMAP.md).

> **Historique depuis le 8 septembre 2026.** La roadmap active est
> [ROADMAP_ASTRA_GROK_2026-09-08.md](ROADMAP_ASTRA_GROK_2026-09-08.md), selon la nouvelle
> demande du propriétaire : contrats difficiles réservés à Astra, lots bornés remis à Grok.
> Les affectations, « prochaines tâches » et mentions « actif » ci-dessous décrivent leur
> date de rédaction. Consulter le [bilan](BILAN_APP_2026-09-08.md) et le
> [handoff](../HANDOFF_GROK.md) avant toute reprise ; conserver les preuves historiques.

État de départ : 4 septembre 2026, branche `codex/macos-local-workflow`, commit source
`8345ad1`, après livraison de U1–U6. Ce document est le plan d'exécution actif pour faire
évoluer l'application desktop.
Il complète la roadmap normative [`ROADMAP_TERRA_LUNA.md`](ROADMAP_TERRA_LUNA.md) sans
réinterpréter les preuves historiques Windows/RTX ni fermer les gates scientifiques ouverts.

**Reprise actualisée le 6 septembre 2026 pour Cursor / Grok 4.6 :** commencer par
[le handoff](../HANDOFF_GROK.md), puis [la séquence R0–R7](#7-reprise-active--cursor--grok-46).
AE0–AE4 sont acquis ; AE9.4.3, AE9.4.4 (R1) et AE9.4.5 (R2) sont dans ce worktree.
La prochaine tâche n’est pas R6–R7 ni 200 inférences ; un moteur d’item distinct reste non exécuté.
Les paragraphes datés ci-dessous sont un historique : leur liste de restes à faire décrit
la date du paragraphe, pas nécessairement l'état actuel. Ne pas refaire un lot livré depuis.

## 1. Objectif produit

Construire le meilleur **upscaler local, explicable et auditable** pour macOS puis Linux,
avec un parcours plus direct que Topaz sur l'inspection et la confiance :

1. un premier résultat local fiable, même sans modèle neural installé ;
2. une audition rapide de deux à quatre traitements sur une petite zone ;
3. une distinction visible entre `Fidèle`, `Restauration` et `Créatif` ;
4. des alertes mesurables sur texte, identité et détails reconstruits ;
5. une file d'attente durable et des sorties professionnelles ;
6. les mêmes contrats, recettes et preuves sur Mac et Linux.

La cible n'est pas de reproduire tout Topaz Photo. Toute allégation « meilleur que Topaz »
reste interdite avant le challenge S11 sur un corpus commun et une évaluation aveugle.

## 2. Affectation IA et échelle d'effort

| Profil | Modèle | Usage | Effort de raisonnement |
| --- | --- | --- | --- |
| `LUNA` | `gpt-5.6-luna` | UI bornée, tests, intégration, documentation, packaging | `medium` ou `high` |
| `SOL` (historique) | `gpt-5.6-sol` | Lots d’architecture AE1–AE4 déjà exécutés | `high` ou `xhigh` |
| `ASTRA` | `gpt-6-astra` | Architecture, contrats, sécurité, benchmarks, choix moteur | `high` ou `xhigh` |
| `HUMAIN` | propriétaire/testeurs | gestes natifs, choix visuels, licences, votes aveugles, signature | non applicable |

Charge de réalisation : `S` < 1 session agent ; `M` = 1–2 ; `L` = 3–5 ; `XL` = plus de
5 sessions ou dépendance à du matériel, une licence ou des évaluateurs. Cette charge inclut
tests et documentation, pas le temps d'inférence ni l'attente humaine.

À partir d’AE5, Astra remplace Sol. Quand un lot associe `ASTRA → LUNA`, Astra fige d'abord le contrat et les
critères de sortie ; LUNA implémente ensuite sans élargir le périmètre.

**Relais Cursor :** les affectations ci-dessus conservent l'historique, elles n'imposent plus
un changement d'outil ou de modèle. Grok 4.6 reprend les lots restants **séquentiellement**,
avec une passe de conception/tests avant l'implémentation sur les contrats sensibles.
`high`/`xhigh` décrivent la profondeur attendue, pas des réglages Cursor vérifiés ni des
garanties de capacité du modèle. Les charges S/M/L/XL sont des estimations de découpage,
pas des délais calendaires ni un engagement de coût.

## 3. Invariants

- aucun job GitHub, runner distant, GPU loué, cloud payant ou upload implicite ;
- gate complet par `scripts/check-local.sh` et release par `scripts/release-local.sh` ;
- aucune équivalence RTX 4080 ↔ Apple Silicon : qualité commune possible, temps, mémoire et
  énergie toujours séparés par hôte ;
- aucun fallback de moteur silencieux ; le moteur demandé et le moteur résolu restent visibles ;
- toute action générative signale que des détails peuvent être synthétisés ;
- aucun poids téléchargé sans action utilisateur, licence, taille, hash et validation du format ;
- aucune nouvelle largeur produit avant d'avoir réparé le premier traitement et le comparateur ;
- conserver les erreurs et preuves ; ne jamais transformer un smoke en benchmark qualifié.

## 4. Vue d'ensemble ordonnée

| ID | Lot | Statut | Impact | Priorité | IA | Effort | Charge | Dépend de |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AE0 | Baseline et vérité documentaire | `done` | support | P0 | LUNA | `medium` | S | — |
| AE1 | Runtime auto-réparable et états bornés | `done` | très fort | P0 | SOL → LUNA | `high` → `high` | M | AE0 |
| AE2 | Parcours macOS direct et navigation simplifiée | `done` | très fort | P0 | LUNA | `high` | M | AE1 |
| AE3 | Inspecteur vrai 1:1 | `done` | fort | P0 | SOL → LUNA | `high` → `high` | L | AE2 |
| AE4 | Audition ROI de 2–4 traitements | `done` | très fort | P0 | SOL → LUNA | `xhigh` → `high` | XL | AE1, AE3 |
| AE5 | Challenge Topaz reproductible | `in_progress` | stratégique | P0 | ASTRA + HUMAIN | `xhigh` | L + apps | AE0 |
| AE6 | Bakeoff moteur Mac fidèle/restauration | `open` | très fort | P0 | ASTRA | `xhigh` | XL + Mac | AE4, AE5 |
| AE7 | Advisor explicable et trois intentions | `open` | très fort | P1 | ASTRA → LUNA | `xhigh` → `high` | L | AE5, AE6, P4/G4 |
| AE8 | Bouclier de fidélité | `open` | très fort | P1 | ASTRA → LUNA + HUMAIN | `xhigh` → `high` | XL | AE4, AE5 |
| AE9 | Dimensions et livraison professionnelles | `in_progress` | fort | P1 | LUNA | `high` | L | AE2, P3 |
| AE10 | File d'attente par image | `open` | fort | P1 | ASTRA → LUNA | `high` → `high` | L | AE7, AE9 |
| AE11 | Release macOS, accessibilité et intégrations | `in_progress` | fort | P1 | LUNA + HUMAIN | `high` | L | AE1–AE4, AE9 |
| AE12 | Application Linux locale | `open` | stratégique | P2 | ASTRA → LUNA | `xhigh` → `high` | XL + Linux | AE1, AE6, AE9, AE11 |

Chemin critique produit initial : `AE0 → AE1 → AE2 → AE3 → AE4 → AE6 → AE7 → AE10 → AE11 → AE12`.
AE5 démarre après AE0 en parallèle du travail UI ; il bloque les recommandations, pas les
correctifs d'expérience. AE8 et AE9 peuvent avancer en parallèle après stabilisation des contrats.
Pour la reprise actuelle, suivre la section 7 : la préparation technique d'AE6 et les réglages
explicites d'AE10 peuvent avancer sans attendre les votes Topaz ou l'Advisor. La sélection
commerciale et les recommandations restent bloquées par leurs vraies preuves manquantes.

## 5. Lots détaillés

### AE0 — Baseline et vérité documentaire

- Réconcilier les pointeurs de roadmap et retirer les mentions disant que les flows Tauri
  restent en lecture seule ou non écrits alors que U1–U6 sont terminés.
- Enregistrer la branche, le commit, les versions app/core et les commandes locales de gate.
- Baseline enregistré : core Python `0.5.0`, app/Tauri `0.1.0`. Cette divergence est un fait
  à résoudre dans AE11, pas une raison de réécrire l'historique.
- Validation documentaire exécutée : `git diff --check` et
  `.venv/bin/python scripts/generate_roadmap_state.py --check`.
- **Done le 4 septembre 2026 :** une seule roadmap active est indiquée ; aucun résultat
  matériel n'a été modifié.

### AE1 — Runtime auto-réparable et états bornés

- Remplacer toute attente indéfinie par `démarrage`, `prêt`, `réparation possible`, `échec` ou
  `annulé`, avec timeout et action de nouvel essai.
- Réparer/recréer le contrôleur local depuis l'app quand le sidecar est présent mais non joignable.
- Le gestionnaire de modèles conserve son dernier inventaire, affiche l'erreur et ne laisse
  jamais une roue tourner seule.
- Une comparaison périmée propose `Relocaliser` ou `Oublier`, sans boucle d'échec.
- **Done :** tests Rust/React des timeouts et crashs ; smoke Lanczos depuis le bundle installé ;
  chaque opération longue a libellé, progression ou état indéterminé borné, annulation et retry.
- **Done le 4 septembre 2026 :** le contrôleur redémarre après échec et peut être réparé
  explicitement depuis l'app ; son handshake accepte le processus enfant PyInstaller uniquement
  dans le groupe isolé lancé par Tauri. Les sondes runtime, catalogue et preuves ont un délai
  maximal et un nouvel essai visible. Le dernier catalogue reste affiché pendant le rafraîchissement
  ou après erreur, et une comparaison déplacée peut être relocalisée sans perdre ses régions.
  `scripts/check-local.sh` passe avec 547 tests Python (2 skips autorisés, couverture 82,51 %),
  40 tests Rust et 51 tests interface. Le sidecar signé copié dans le bundle a produit un Lanczos
  ×2 vérifié de 160×120 vers 320×240 ; React Doctor reste à 90/100, sans erreur bloquante.

### AE2 — Parcours macOS direct et navigation simplifiée

- Navigation Simple : `Upscale`, `File d'attente`, `Bibliothèque`, `Modèles`.
- Regrouper Sessions, Journaux, Compare et Historique dans `Bibliothèque`, avec leurs vues
  techniques conservées en mode Lab.
- Rendre l'action principale collante et supprimer le double défilement du panneau de réglages.
- Garder le vocabulaire français `file d'attente` partout.
- **Done :** une image peut être déposée, configurée et lancée sans changer d'écran ; navigation
  clavier, focus après dialogue natif et fenêtre étroite testés.
- **Done le 4 septembre 2026 :** le mode Simple expose exactement `Upscale`, `File d'attente`,
  `Bibliothèque` et `Modèles`, tandis que Lab conserve les sept vues techniques et remappe
  `Bibliothèque` vers `Historique`. L'action principale reste disponible en haut des réglages,
  le panneau de réglages partage le défilement de la page, et le focus revient au titre de
  préparation après les dialogues d'image. Le bundle macOS signé ad hoc a borné un premier échec
  de handshake, proposé la réparation explicite, puis relancé son sidecar intégré avec 2/2 moteurs
  prêts. `scripts/check-local.sh` passe avec 547 tests Python
  (2 skips autorisés, couverture 82,51 %), 40 tests Rust et 55 tests interface ; les 15 parcours
  Playwright couvrent notamment la fenêtre étroite, le clavier, le focus natif et l'action collante.
  React Doctor reste stable à 90/100, avec 23 avertissements de maintenabilité préexistants.

### AE3 — Inspecteur vrai 1:1

- Séparer clairement `Adapter`, `1:1`, paliers de zoom et valeur personnalisée.
- Garantir qu'en `1:1`, un pixel image correspond à un pixel logique du canvas, avec règle
  documentée pour les écrans Retina.
- Ajouter mini-navigateur, coordonnées, sonde RGBA/luminance et checkerboard alpha.
- Conserver glisser direct et `Espace + glisser`, avec pan synchronisé et option de dissociation.
- **Done :** tests géométriques DPR 1/2, images portrait/paysage, zoom clavier/souris/trackpad et
  même ROI après changement de vue.
- **Done le 4 septembre 2026 :** le comparateur partage désormais les modes `Adapter` et vrai
  `1:1`, des paliers 25/50/200/400 et une valeur personnalisée de 10 à 800 %. À 100 %, un pixel
  image occupe un pixel logique CSS ; l'interface explicite qu'un écran Retina peut le rendre sur
  plusieurs pixels physiques. Le glisser direct, `Espace + glisser`, les flèches, le zoom
  clavier/trackpad, le pan synchronisé ou indépendant et la conservation du centre relatif sont
  couverts dans les vues simple et multiversion. Mini-navigateur, checkerboard alpha et sonde
  locale x/y, RGBA et luminance complètent l'inspection ; dans le bundle natif, la sonde lit
  l’image par la commande locale bornée existante plutôt que de contourner la politique WebKit.
  Six tests géométriques couvrent DPR 1/2, portrait/paysage, ROI, paliers et coordonnées. Le gate
  local passe avec 547 tests Python (2 skips autorisés, couverture 82,51 %), 40 tests Rust et
  61 tests interface ; les 15 parcours Playwright passent, dont cinq répétitions séquentielles du
  parcours AE3. React Doctor reste à 90/100 sans erreur de design. Le bundle macOS signé ad hoc a
  réalisé un Lanczos 480×300 → 960×600, puis exposé en 1:1 la sonde
  `x 483 · y 294 · RGBA 236 / 235 / 230 / 255 · L 83,0 %`.

### AE4 — Audition ROI de 2–4 traitements

- L'utilisateur dessine ou rappelle une zone ; l'app calcule seulement cette zone avec contexte.
- Comparaison aveugle facultative de deux à quatre moteurs/recettes : A/B/C/D, maintien de
  l'original, wipe, côte-à-côte, différences et pan/zoom synchronisés.
- Le gagnant prépare le rendu complet sans le lancer silencieusement.
- Cache borné et déductible du hash source + ROI + recette + moteur + runtime.
- **Done :** annulation/reprise, grande image, alpha et échec partiel testés ; provenance du crop
  visible ; aucune métrique ou préférence présentée comme vérité globale.
- **AE4.0 le 4 septembre 2026 :** le contrat [`audition-roi-plan-v1`](audition-roi.md) fige la
  zone en pixels source orientés, sa marge de contexte, le crop réellement calculé et la zone de
  sortie exacte. Il refuse les traitements pixel identiques, même si leur domaine descriptif
  diffère, et produit une clé de cache seulement avec l’identité du runtime résolu. Le service
  local normalise l’orientation, conserve alpha et ICC,
  retire EXIF/GPS et écrit un crop PNG privé.
- **AE4.1 le 4 septembre 2026 :** `audition run`, le contrôleur desktop et le pont Tauri macOS
  exécutent réellement deux à quatre traitements locaux, gardent les succès partiels, vérifient
  chaque hash/chemin/runtime et réutilisent un cache privé borné. L’app expose `Tester une zone`,
  un déplacement direct ou clavier en pixels source, les profils `Fidèle`, `Net` et `Photo IA`
  si SeedVR2 est prêt, puis une comparaison `Ajuster`/vrai `1:1` avec glisser direct et
  `Espace + glisser`. La roue d’activité, la progression et l’annulation sont bornées. Une vraie
  intégration Rust a produit et réutilisé les deux sorties Lanczos distinctes. La préparation du
  traitement choisi, l’anonymisation A/B/C/D et les vues original/wipe/différence restent alors
  ouvertes.
- **AE4.2 le 4 septembre 2026 :** le crop contient désormais une zone source exacte, privée et
  hashée. L’interface mélange réellement l’ordre en mode aveugle, masque durée et cache, conserve
  l’original, offre `Côte à côte`, `Wipe` et `Différences RVB écran`, puis synchronise le pan en
  vrai `1:1`. Un choix humain explicite prépare le profil exact (`Fidèle`, `Restauration` ou
  `Photo IA`) pour l’image complète sans lancer le calcul. Le profil est conservé dans les requêtes
  unitaires et batch ainsi que dans l’import/export de recette ; toute combinaison moteur/profil
  non autorisée est rejetée. Le gate local passe avec 570 tests Python (2 skips autorisés,
  couverture 82,55 %), 42 tests Rust et 65 tests interface ; les 16 parcours Playwright passent.
  React Doctor ne relève aucun avertissement dans les fichiers d’audition modifiés ; sa base
  globale reste à 75/100. AE4 est `done`.

### AE5 — Challenge Topaz reproductible

- Étendre `challenge-v2` avec un corpus réel licencié et stratifié : photo, portrait, texte,
  scan/archive, illustration, faible résolution et forte compression.
- Importer des sorties Topaz Photo/Gigapixel avec version, modèle, réglages, local/cloud,
  géométrie et espace couleur exacts.
- Mesurer axes fidélité, perception, tâche et risque séparément ; organiser le vote aveugle
  préenregistré avant lecture de l'identité des moteurs.
- **Done :** au moins trois évaluateurs indépendants pour le premier rapport exploratoire,
  intervalles de confiance, cas et échecs publiés ; aucune allégation générale.
- **AE5.0 le 4 septembre 2026 :** le challenge macOS peut désormais réimporter son dossier complet
  depuis le Finder après saisie obligatoire de l’app, sa version, son modèle, son preset/réglages,
  du mode local/cloud et de l’espace couleur déclaré. Le cœur vérifie l’identité et les hashes du
  challenge/corpus, les huit sorties sans ambiguïté et leur géométrie avant mutation. La session
  conserve un reçu `commercial-import-v1` avec SHA-256, dimensions, profondeur et hash ICC détecté
  par sortie ; le pont Tauri revérifie le reçu et borne la session au stockage privé de l’app.
  Les sorties Topaz réelles, la préinscription du vote et les trois évaluateurs restent ouverts :
  AE5 n’est donc pas `done`. Le gate local passe avec 574 tests Python (2 skips autorisés,
  couverture 82,57 %), 42 tests Rust et 65 tests interface ; les 16 parcours Playwright passent.

- **AE5.1 le 4 septembre 2026 :** l’import traite une copie privée hashée du challenge et la
  conserve dans la session avec les sorties originales. La publication est atomique ; modification
  concurrente, lien symbolique et échec partiel ne produisent pas de session validée. Les ZIP
  conservent les JSON propres octet pour octet et recoupent le reçu avec les fichiers et les runs.
  Un test complet déplace la session, supprime le dossier source, exporte/extrait le ZIP, réimporte
  le challenge et construit une comparaison aveugle avec un rendu Lanczos réel. Les durées d’import
  sont exclues des temps d’inférence commerciaux. Le corpus réel licencié, les résultats Topaz
  authentiques et l’évaluation humaine restent nécessaires pour terminer AE5.
  Validation locale complète : 590 tests Python (2 skips autorisés, couverture 82,69 %),
  42 tests Rust et 65 tests interface. L’UI n’ayant pas changé dans ce lot, les 16 parcours
  Playwright restent ceux exécutés pour AE5.0, sans nouveau passage navigateur.

- **AE5.2 le 4 septembre 2026 :** `evaluation preregister` lie le paquet de vote, son answer key
  privé et le bilan des cas à un protocole local : critère principal, pseudonymes attendus,
  recrutement, écran/zoom et règle de collecte sont fixés avant les exports de votes.
  `summarize --protocol` refuse changements de fichiers, doublons, évaluateurs non déclarés et
  dates incohérentes ; les rapports conservent le protocole, les exclusions et les réponses
  manquantes. Les abstentions explicites ne deviennent ni victoires ni preuve statistique.
  L’outil ne vérifie pas l’indépendance réelle des personnes et n’offre pas d’horodatage externe.
  Il ne remplace pas l’étude documentaire différée d’août. Aucune sortie Topaz réelle n’a été
  trouvée dans les résultats du projet ; corpus licencié, votes humains et intervalles de confiance
  restent ouverts. AE5 reste `in_progress`.
  Gate local complet : 611 tests Python (2 skips autorisés, couverture 82,75 %), 42 tests Rust
  et 65 tests interface. Les 21 nouveaux tests couvrent le protocole, les fichiers liés, les
  exclusions, la collecte et la CLI. Aucun nouveau test navigateur ou du bundle installé.

### AE6 — Bakeoff moteur Mac fidèle/restauration

- Comparer sur Apple Silicon les candidats admissibles MPS, MLX et portable
  ncnn/ONNX Runtime/Core ML, sans présélection marketing.
- Mesurer cold start, première inférence, warm p50/p95, mémoire unifiée, tuilage, coutures,
  qualité et taille disque sur plusieurs enveloppes Mac.
- Retenir au plus un moteur rapide de produit en plus de Lanczos ; SeedVR2 reste la voie
  créative tant qu'il est expérimental.
- **Done :** licence et hashes complets, seuil qualité nommé, aucun fallback silencieux,
  matrice de compatibilité et repli explicite documentés.

### AE7 — Advisor explicable et trois intentions

- Remplacer `Photo` par trois intentions compréhensibles : `Fidèle`, `Restauration`, `Créatif`.
- Détecter localement signaux utiles — texte, visage, compression, bruit, faible résolution —
  et expliquer chaque proposition avec confiance, coût prévu et domaine de preuve.
- Ne jamais auto-exécuter ni apprendre implicitement des choix de l'utilisateur.
- **Done :** comportement fail-closed hors domaine ; golden tests de recommandations ; moteur,
  paramètres et raison inclus dans la recette et les preuves.

### AE8 — Bouclier de fidélité

- Comparer OCR avant/après, chiffres et champs structurés ; ajouter contrôle identité visage
  opt-in et alertes logos/lignes, halos, clipping et zones fortement reconstruites.
- Produire une carte de risque locale et un sidecar de provenance exportable.
- Les alertes restent descriptives jusqu'à calibration humaine ; aucun badge « bon/mauvais »
  depuis une métrique non validée.
- **Done :** gates document EN/FR ×2/×4, portraits séparés, jeux de calibration/holdout distincts
  et faux positifs documentés.

### AE9 — Dimensions et livraison professionnelles

- **AE9.0 le 5 septembre 2026 :** le [contrat desktop de dimensions](desktop-output-geometry.md)
  expose les six modes existants du cœur au contrôleur local, avec prévisualisation sans rendu,
  validation exclusive et valeurs finies. L’exécution desktop d’une taille personnalisée exige
  le hash du plan prévisualisé ; la CLI reconstruit ce plan et refuse un écart avant mutation.
  Les tests passent par le contrôleur réel, comparent les intentions/hashes CLI et desktop puis
  vérifient les pixels Lanczos, PPI, orientation/alpha et refus de plans périmés. Les commandes
  Tauri et contrôles React restaient à brancher à ce stade ; l’app demeurait à ×2/×4.
  Le gate local complet passe : 654 tests Python (2 skips autorisés, couverture 82,91 %),
  42 tests Rust et 65 tests interface. Les 43 nouveaux tests concernent le contrat desktop/CLI ;
  aucun nouveau parcours navigateur ou test du bundle installé n’est revendiqué.

- **AE9.1 le 5 septembre 2026 :** les six cibles sont raccordées au parcours mono-image macOS,
  avec divulgation progressive, saisie française, annulation et confirmation du plan exact.
  Toute modification invalide l’approbation, sans réactivation par une réponse périmée.
  Historique et comparateur conservent la géométrie et les anciens facteurs. La file d’attente
  et l’audition ROI restent ×2/×4. Le gate passe avec 654 tests Python (2 skips autorisés,
  couverture 82,93 %), 47 Rust, 86 Vitest et 16 parcours navigateur. Le bundle à sidecar intégré
  crée réellement une sortie 600×450 depuis une demande de largeur 600 puis la rouvre avec sa
  géométrie et ses preuves vérifiées. Aucun rendu MLX ni benchmark comparatif n’est revendiqué.
  AE9 reste `in_progress` : presets de destination, nommage, livraisons multiples et couleur
  professionnelle restent ouverts.

- **AE9.2 le 5 septembre 2026 :** presets de livraison locaux (dimensions, format, dossier,
  nommage), création/remplacement explicites et suppression annulable. L’application prépare
  les champs sans changer de moteur ni lancer de rendu. Les quatre jetons `{name}`, `{width}`,
  `{height}`, `{index}` sont résolus dans le cœur, liés au hash et restaurés par l’historique.
  Le schéma batch v6 conserve la règle ; v5 reste figé et lisible, et la Bibliothèque accepte v6
  sans assouplir le refus des versions futures. Le gate complet passe avec 681 tests Python
  (2 skips autorisés, 82,97 % de couverture), 47 Rust et 103 Vitest, dont les régressions de
  lecture v5/v6 ; les 16 parcours Playwright passent aussi. La vérification navigateur couvre les
  presets, les erreurs de stockage, l’invalidation du nommage et les champs étroits. Le bundle crée puis rouvre réellement un JPEG
  `0001-output-preview-600x450.jpg` après application d’un preset de largeur 600, sans changer
  le SHA-256 de l’original. Après redémarrage du bundle final, la Bibliothèque reconnaît les trois
  preuves et rouvre le résultat avec ses dimensions et sa règle de nommage. Le démarrage natif a
  nécessité `Réparer et vérifier` après un timeout initial ; ce point de fiabilité reste à qualifier
  en AE11. Aucun résultat MLX ou Topaz n’est
  revendiqué. **AE9 reste `in_progress` :** livraisons multiples et qualification couleur ouvertes.

- **AE9.3.0 le 5 septembre 2026 :** le [contrat d’exports multiples](multiple-deliveries.md)
  prépare et publie 1–8 livrables PNG/JPEG/WebP/TIFF depuis un seul master canonique vérifié,
  sans moteur ni nouveau run IA. Le hash engage les sorties exactes ; toute modification du
  master, du run, des cibles ou des noms invalide l’accord. La publication exclusive protège
  les fichiers arrivés tardivement et le journal v1 conserve les succès après erreur/annulation.
  L’inspection relit les copies source, sorties, métadonnées et PPI. Les limites restent explicites :
  8 bits, 100 MP par image, Lanczos relatif au master, pas de reprise automatique après crash.
  Le gate local complet passe : 726 tests Python (2 skips autorisés, couverture 83,11 %),
  49 Rust et 103 Vitest. Les 45 nouveaux tests couvrent moteur, CLI et publication exclusive.
  Un smoke CLI indépendant repart du master 600×450 créé par le bundle AE11.1 et vérifie quatre
  formats, dont un TIFF à 300 PPI, sans modifier source/master/run. Aucun nouveau test GUI ou
  benchmark IA n’est revendiqué.
  **AE9 reste `in_progress` :** ce lot est moteur/CLI ; contrôleur desktop, Tauri/React,
  Bibliothèque, validation du bundle et couleur professionnelle restent à réaliser.

- **AE9.3.1 intégré et vérifié localement le 5 septembre 2026 :** le contrôleur desktop, le pont Tauri
  et le panneau contextuel du résultat sont implémentés. Le bundle signé crée quatre formats
  depuis le master conservé, puis vérifie leur journal ; le PNG conserve les pixels du master.
  Les plans restent liés aux chemins et dimensions exacts, sans nouvelle inférence. Le gate
  complet passe : 734 Python (2 skips, 83,12 %), 52 Rust, 107 Vitest ; les 16 parcours navigateur
  existants restent verts. Les détails et limites sont dans [le contrat de livraison](multiple-deliveries.md).
  La reprise confirme la réouverture après fermeture complète du processus : le raccourci
  conservé permet de revérifier les quatre fichiers. Le détecteur UI ne signale rien.
  La revue de finition a conduit à corriger les noms longs, recapturés dans le bundle signé.
  La reprise du soir valide aussi la taille native exacte 960×640, la sélection d’un autre
  dossier et l’arrêt coopératif d’un export : deux fichiers terminés sont conservés et
  vérifiés, le troisième est annulé et absent. Le master et le run parent restent inchangés.
  **AE9 reste ouvert :** Bibliothèque autonome, couleur professionnelle et qualification
  au-delà du Mac courant. L’arrêt n’interrompt pas immédiatement un encodeur actif.

- **AE9.3.2 intégré et vérifié localement le 6 septembre 2026 :** la Bibliothèque indexe les
  journaux de livraison, distingue leurs dates/identifiants et propose une revérification
  native avant les actions sur les fichiers. L’accès aux preuves cachées reste limité aux
  dossiers accordés par l’utilisateur. Un vrai reçu partiel est retrouvé et réinspecté sans
  inférence. Les trois corrections de finition sont validées en clair et sombre à 960×640.
  Gate final : 734 Python (2 skips, 83,12 %), 53 Rust, 121 Vitest ; 16 E2E existants passants.
  La sélection finale dans le Finder n’a pas été confirmée après une attente de l’automatisation.
  **AE9 reste ouvert :** couleur professionnelle et qualification hors du Mac courant.

- **AE9.4.0 le 6 septembre 2026 :** la lecture de `BitsPerSample` ferme un contournement
  du refus 16 bits : le décodage TIFF RGB/RGBA en mode 8 bits masquait la profondeur native.
  Vingt-quatre régressions couvrent TIFF/BigTIFF, compression, ordre des octets, préflight,
  commandes réelles et conservation du chemin 8 bits. Les variantes BigTIFF big-endian
  non décodées restent explicitement refusées, pas déclarées compatibles.
  Gate complet : 758 Python (2 skips), 53 Rust, 121 Vitest. Quatre refus avant inférence sont
  aussi confirmés dans le runtime du bundle signé ; trois démarrages passent sans réparation.
  **AE9 reste ouvert :** ce garde-fou précède le vrai pipeline haute précision et ne le remplace
  pas. Détails et limites dans [le protocole couleur](color-pipeline.md).

- **AE9.4.1 le 6 septembre 2026 :** socle PNG natif uint16 gris/RGB avec alpha et
  redimensionnement Lanczos float32 par plan, sans intermédiaire couleur 8 bits. Un protocole
  local vérifie 24 transports identité/agrandissement/réduction et ICC, avec tests numériques
  indépendants et traitement alpha prémultiplié. Les formats non gérés et les dépassements de
  taille sont refusés explicitement. Voir [le protocole couleur](color-pipeline.md).
  Gate final : 838 Python (2 skips, 83,41 %), 53 Rust, 121 Vitest. Le smoke RGBA à 3,69 MP
  vérifie les pixels calculés et l'ICC après réécriture ; ce n'est pas une qualification qualité IA.
  **AE9 reste ouvert :** ce calcul expérimental reste en valeurs encodées ; TIFF, lumière
  linéaire, contrats moteurs et activation dans les runs/exports/GUI restent à qualifier.

- **AE9.4.2 le 6 septembre 2026 :** un mode explicite RGB linéarisé décode/réencode les
  TRC ICC autour du filtre float32 et prémultiplie l'alpha dans cet espace. L'admission vérifie
  l'inverse sur les 65 536 codes et refuse profils ambigus, non inversibles ou pipelines LUT.
  Les 18 cas sRGB/P3/Adobe RGB passent, avec références numériques et smoke RGBA à 3,69 MP.
  Le mode encodé reste inchangé par défaut. Voir [le protocole couleur](color-pipeline.md).
  Gate final : 880 Python (2 skips, 83,54 %), 53 Rust et 121 Vitest ; 42 nouvelles régressions.
  **AE9 reste ouvert :** TIFF, gestion couleur complète, qualification moteur et intégration
  aux runs/livraisons/bundle ; ce socle expérimental n'active pas le 16 bits dans l'application.

- **AE9.4.3 le 6 septembre 2026 :** [conversion native16 locale](native16-conversion.md)
  via `export native16`, TIFF/BigTIFF natifs, orientation et alpha associé normalisés, sortie
  PNG/TIFF vérifiée avant publication exclusive. La dépendance tifffile est verrouillée pour
  conserver Python 3.11 ; un smoke macOS natif est ajouté au build local.
  Validation : 957 tests Python, 53 Rust, 121 frontend ; huit conversions et quatre refus
  des parcours ordinaires passent aussi sur le helper du bundle macOS signé.
  **AE9 reste ouvert :** cette commande expérimentale ne crée pas de run IA et ne remplace
  pas l'intégration 16 bits aux moteurs, au formulaire, à la file et aux livraisons depuis un master.

- **AE9.4.4 le 6 septembre 2026 :** [contrat de précision](precision-contract.md) entrée/calcul/
  master/livraison, matrice réelle des chemins et tests négatifs. Le dtype neuronal n'est plus
  utilisable comme preuve native16. Lanczos native16 est contracté pour R2, pas câblé.
  Les recettes v1, runs v6 et livraisons 8 bits restent inchangés. Le garde `input.bit_depth`
  est conservé ; `precision.path` s'y ajoute. Pas de GUI, de moteur nouveau ni de dépendance.
  **AE9 reste ouvert :** le premier run Lanczos native16 (R2) n'est pas activé.

- **AE9.4.5 / R2 le 6 septembre 2026 :** premier run Lanczos native16. Master PNG/TIFF uint16
  relu nativement, `run.json` v7 avec `pixel_precision`, livraisons PNG/TIFF 16 bits en
  schéma v2. JPEG/WebP 16 bits, workers uint16, batch 16 bits et GUI restent refusés.
  `prepare_input` 8 bits refuse toujours le 16 bits. Le dtype neuronal reste distinct de
  la profondeur pixel. Voir [precision-contract.md](precision-contract.md).
  **AE9 reste ouvert :** pas de formulaire 16 bits, pas de moteur neural HP.

- Exposer progressivement les capacités CLI existantes : largeur/hauteur, côté long, MP,
  taille physique/PPI, réparation 1×, qualité et politique de conflit.
- Ajouter nommage par jetons, presets de destination et plusieurs livrables depuis un master.
- Qualifier ensuite TIFF/PNG 16 bits, ICC/wide gamut, EXIF/XMP/alpha/orientation ; RAW/DNG/HEIC
  restent un lot séparé si le besoin et le runtime couleur sont prouvés.
- **Done :** parité GUI/CLI sur les plans et hashes ; aucun écrasement implicite ; roundtrip couleur
  et métadonnées documenté par format.

### AE10 — File d'attente par image

- Multi-sélection et overrides par image : intention, modèle, échelle, format et destination.
- Ajouter dossiers récursifs, arborescence préservée, filtres, tri, renommage et application
  aux éléments sélectionnés.
- Afficher ETA, mémoire/disque et raison d'attente ; conserver pause/reprise après redémarrage,
  relance ciblée et résultats partiels.
- **Done :** lot mixte de 200 images, crash/reprise, collisions et espace disque testés ; une
  image en échec ne perd ni les autres sorties ni leurs preuves.

### AE11 — Release macOS, accessibilité et intégrations

- **AE11.1 le 5 septembre 2026 :** le démarrage à extraction répétée du paquet PyInstaller
  reproduit le besoin de réparation (deux tentatives de dix secondes sans handshake). Le runtime
  passe à un bundle auxiliaire `Contents/Helpers/Raster Runtime.app`, qui sépare code et ressources
  macOS et conserve le protocole console. Le timeout reste inchangé. Le paquet final signé ad hoc
  répond en 0,83 s, 0,39 s et 0,38 s sur trois processus indépendants sans retry ni réparation.
  Le build teste désormais le runtime après intégration/signature avec le propriétaire Rust réel
  et un budget local de cinq secondes. Les paquets incomplets ne retombent pas sur le Python de
  développement. [Mesures et limites](macos-runtime-startup.md) : ni notarisation, ni qualification
  sur un compte neuf ou un autre Mac ne sont acquises. **AE11 reste `in_progress`.**
  Le gate complet passe : 681 tests Python (deux skips autorisés, couverture 82,96 %),
  49 tests Rust et 103 frontend. L’app rend un nouveau JPEG 600 × 450 identique octet pour octet
  au paquet précédent, puis rouvre les deux versions après arrêt et redémarrage sans réparation.

- Unifier les versions core/app, produire une release universelle ou deux architectures
  explicites, signer/notariser et smoke-tester l'installation locale.
- Audit complet clavier, VoiceOver, contraste, taille de texte et reduced motion.
- Ajouter Quick Look, Services Finder et menu Partager avant tout plugin Adobe.
- **Done :** gate local vert depuis une archive propre, installation sur un compte neuf,
  désinstallation documentée, aucune connexion réseau hors acquisition explicite de modèles.

### AE12 — Application Linux locale

- Isoler les abstractions macOS (dialogues, Finder, trousseau, sidecar et cache) derrière des
  contrats de plateforme ; garder le cœur, les recettes et les preuves identiques.
- Qualifier un runtime portable sur au moins CPU et un GPU Linux disponible, sans promettre
  CUDA à toutes les machines.
- Construire et smoke-tester un format de paquet retenu après audit (AppImage, Flatpak ou
  paquet natif), toujours par scripts locaux et sans job GitHub.
- **Done :** upscale Lanczos, moteur produit qualifié, modèles, comparaison, file d'attente,
  reprise et export passent sur une machine Linux réelle ; aucune différence de schéma.

## 6. Horizons de livraison

| Horizon | Lots | Résultat visible |
| --- | --- | --- |
| H0 — Alpha fiable | AE0–AE2 | L'app Mac démarre, se répare et mène toujours à une action claire. |
| H1 — Inspection supérieure | AE3–AE5 | Vrai 1:1, audition ROI et protocole Topaz rejouable. |
| H2 — IA crédible sur Mac | AE6–AE8 | Moteur conservateur qualifié, intentions explicables, garde-fous de fidélité. |
| H3 — Outil professionnel | AE9–AE11 | Batch par image, livraison couleur/métadonnées et release Mac accessible. |
| H4 — Différenciation plateforme | AE12 | Même produit local sur Linux, avec preuves compatibles. |

## 7. Reprise active — Cursor / Grok 4.6

### Ordre recommandé et limite du prochain lot

**Prochaine tâche : ne pas enchaîner R6–R7 ; moteur d’item distinct toujours non exécuté, pas 200 inférences.**
R0–R4 (inventaire + mesures bornées) sont documentés. Le pont
TIFF16 `run_upscale_blocking` est dans `9213335` ; un clic dans l’`.app`
empaquetée n’est toujours pas une preuve UI. Ne pas enchaîner
toute la roadmap dans une modification massive. Les numéros AE9.4.5 et suivants ci-dessous sont des
lots proposés, pas des travaux déjà commencés. Un jalon n'est terminé qu'avec ses preuves.

| Reprise | Rattachement | Résultat attendu | Dépendance réelle | Charge / profondeur |
| --- | --- | --- | --- | --- |
| R0 | remise | état local préservé, base de tests identifiée, publication clarifiée | accès au dossier contenant le diff AE9.4.3 | S / standard |
| R1 | AE9.4.4 | contrat explicite entrée/calcul/master/livraison et capacités moteur | R0 | M / approfondie |
| R2 | AE9.4.5 proposé | premier vrai run Lanczos native16 avec master et livraisons vérifiés | R1 | L / approfondie |
| R3 | AE9.4.6 proposé | parcours macOS mono-image 16 bits compréhensible et vérifié | R2 | L / approfondie |
| R4 | AE6 | bakeoff local borné, décision sur un moteur Mac rapide/conservateur | protocole commun et actifs autorisés ; Topaz requis seulement pour conclusion comparative | XL / approfondie + matériel |
| R5 | AE10 | paramètres explicites par image, reprise sans dérive de recette | contrats R2/R3 ; l'Advisor n'est pas requis pour les overrides manuels | L / approfondie |
| R6 | AE11 | release Mac accessible et testée hors environnement de développement | périmètre publié stabilisé ; signature commerciale avec propriétaire | L + humain |
| R7 | AE12 | même parcours et preuves sur une vraie machine Linux | R6, contrat moteur qualifié et hôte Linux disponible | XL + matériel |

AE5 (challenge Topaz), AE7 (Advisor) et AE8 (garde-fous calibrés) restent des pistes distinctes.
Collecter leurs prérequis quand disponibles, sans inventer les données ni interrompre un lot
local indépendant. « En parallèle » signifie ici indépendance des travaux, pas autorisation
de lancer plusieurs agents, téléchargements ou inférences simultanées.

### R0 — Sécuriser la reprise

- Lire `HANDOFF_GROK.md`, inspecter branche, diff et fichiers non suivis. Le dernier commit
  connu est `c4f3a92` ; AE9.4.3 reste dans le worktree. Un clone distant seul est incomplet.
- Identifier les modifications du propriétaire et conserver les échecs, modèles et preuves
  hors du commit. Ne pas inclure `.venv`, `.app`, images, corpus, poids ou journaux privés.
- Vérifier la baseline locale et les générés via les commandes du handoff. Si les fichiers
  sont inchangés, distinguer la preuve existante d'un nouveau run ; ne pas compter deux fois.
- Résoudre le refus de publication avec le propriétaire et la politique de l'environnement.
  Pas de contournement. Si le push reste indisponible, poursuivre R1 dans ce même dossier,
  mais ne pas déclarer un relais sur une autre machine prêt.
- **Sortie :** inventaire exact, base testée identifiée et état `local / committé / poussé`
  explicite. Le nettoyage destructif du worktree n'est jamais un critère de sortie.
  **Fait le 6 septembre 2026 :** branche `codex/macos-local-workflow`, HEAD `c4f3a92`,
  AE9.4.3 local non committé ; GitHub à jour de HEAD donc **sans** AE9.4.3.
  Publication toujours bloquée ; R1 poursuivi dans ce même dossier.

### R1 — Figer le contrat de précision, sans activation prématurée

- Cartographier `image/io.py`, `adapters/base.py`, `adapters/lanczos.py`,
  `runs/orchestrator.py`, `runs/schema.py`, `batch/delivery.py` et `deliveries/{schema,service}.py`.
- Définir séparément profondeur source, espace couleur de travail, précision de calcul,
  profondeur du master et profondeur de livraison. Ne pas réutiliser le champ de dtype
  neuronal comme preuve de conservation native16 ; ne pas changer silencieusement son sens.
- Établir une matrice de capacités réelle : formats/alpha/profils/tailles admis par chaque
  chemin. Lanczos native16 peut être une voie déterministe explicite ; les workers IA actuels
  restent refusés pour les entrées non qualifiées. Aucun fallback ni conversion 16→8 implicite.
- Décider la compatibilité des anciens runs, des recettes, des caches et des reçus avant
  d'ajouter des champs : schémas stricts/versionnés, migration ou rejet explicite des nouveautés.
- Tests attendus : ancien run 8 bits toujours lisible, combinaison native16/worker non admise
  refusée avant création de sortie, profil non pris en charge refusé, variantes de précision
  ne partageant pas à tort la même recette/cache. Aucun changement de garde globale.
- **Sortie :** contrat documenté, matrice et tests de compatibilité/négatifs passants ; dossier
  R2 précis. Pas de toggle GUI, nouveau moteur, nouvelle dépendance ou grande refonte dans R1.
  **Fait le 6 septembre 2026 :** voir [precision-contract.md](precision-contract.md).
  La garde 8 bits globale est conservée. Pytest 971 verts (2 skips, 83,64 %). R2 n'est pas
  enchaîné ici.

### R2 — Un parcours native16 utile de bout en bout

- Réutiliser `Native16Image`, `resize_native16`, `read/write_png16` et `read/write_tiff16` ;
  ne pas dupliquer les codecs ou traiter `export native16` comme un faux run IA.
- Intégrer une voie Lanczos native16 au cycle normal de run, master, preuve et livraison.
  Étendre les contrats de livraison explicitement : PNG/TIFF admis, JPEG/WebP 16 bits refusés
  tant qu'une politique de quantification volontaire n'est pas spécifiée.
- Réutiliser journaux et publication protégée existants : collision tardive, source modifiée,
  disque insuffisant, échec encodeur, interruption et reprise. Conserver les succès partiels
  sans écraser un fichier étranger ni refaire un calcul déjà vérifié.
- Qualifier séparément 1) l'identité des échantillons au transport ; 2) l'erreur numérique
  du filtre ; 3) les octets ICC ; 4) orientation/alpha ; 5) l'absence de source mutée.
  Relire réellement les sorties natives, pas via le mode RGB 8 bits de Pillow.
- Ajouter au minimum un smoke mégapixel du chemin complet sur le Mac avec temps et pic RSS,
  un cas proche de la limite autorisée selon la mémoire disponible et un refus au-delà.
  Ne pas relever 16,78 MP avant un budget mémoire/disque et une qualification séparée.
- **Sortie :** run puis export PNG/TIFF inspectables, reprise et rétrocompatibilité 8 bits
  passantes ; gate complet, build et test du helper signé. Le succès technique ne qualifie
  toujours pas une amélioration de qualité IA ou un moteur neural haute précision.
  **Fait le 6 septembre 2026 :** Lanczos native16 exécute un run v7, master PNG/TIFF uint16
  relu nativement, livraisons lossless v2, refus JPEG/WebP et workers. La GUI reste 8 bits.

### R3 — Intégrer à l'application, sans tromper sur l'aperçu

- Étendre les commandes typées de `desktop/protocol.py`, le contrôleur et les ponts Tauri
  `upscale.rs` / `deliveries.rs` ; garder les commandes allowlistées, sans shell ni chemin libre.
- Exposer dans Upscale une option progressive dépendant des capacités, avec préflight exact,
  nom/dimensions/profondeur/ICC/mémoire et raison d'indisponibilité. Ne pas inventer un écran
  autonome quand le formulaire et le panneau de livraison existants suffisent.
- Distinguer le master 16 bits de sa prévisualisation : affichage, sonde et différence écran
  ne doivent pas être présentés comme une mesure native16. Aucun aperçu ne remplace le master.
- Bibliothèque : réouverture et revérification depuis le vrai run ; ne pas requalifier les
  reçus expérimentaux `native16-conversion` en résultats IA rétroactivement.
- **Sortie visible :** dépôt d'un TIFF16 → plan explicite → Lanczos → comparaison → livraison
  native16 → fermeture complète → réouverture/revérification, sans terminal ni fichier écrasé.
  Échec/profil refusé/annulation, `Espace + glisser`, clavier/focus, clair/sombre et 960×640
  testés ; E2E, React Doctor et vraie `.app` qualifiés. Pas de promesse HDR/ColorSync globale.
  **Câblé le 6 septembre 2026 :** formulaire Upscale existant, `--bit-depth 16` desktop
  (un fichier, Lanczos, PNG/TIFF), livraisons v2, run.json v7 en Bibliothèque. L’aperçu
  ImageIO reste 8 bits et l’annonce. File multi, workers et `user-batch-v6` JSON restent
  8 bits. Gate local Portly `tmp_16900255` : 983 pytest, 2 skips, 83,63 % de couverture,
  55 tests Rust, `npm run check` vert. E2E navigateur historique 16 passed
  (`tmp_8a3742d7`) plus un cas source 16 bits simulée (`tmp_c6656e80`). React
  Doctor 76/100, 35 avertissements, pas de régression de score. `.app` ad hoc
  reconstruite (`tmp_0eaea873`), sidecar 1,36 / 0,58 / 0,56 s sans réparation.
  Un dépôt TIFF16 réel dans cette UI n’est pas revendiqué.
  **Pont TIFF16 le 6 septembre 2026 (`9213335`) :** un run Lanczos native16
  sans session modèle déclare le runtime Pillow ; `run_upscale_blocking` sur un
  TIFF 8×6 RGB uint16 produit 16×12, `output_bit_depth == 16`. Ce n’est pas un
  parcours cliqué dans le bundle.

### R4–R7 — Décisions et preuves avant extension

- **R4 / AE6 :** commencer par inventorier ce qui est réellement installé et licencié.
  Comparer au plus deux candidats admissibles plus Lanczos sur le même corpus stratifié,
  paramètres figés et tailles comparables. Séparer démarrage/chargement/premier rendu/warm,
  mémoire et coutures ; annoncer répétitions et protocole avant les mesures. Ne pas publier
  un p95 à partir de trois smokes. Qualité, OCR et identité restent des axes distincts.
  Sortie : décision motivée `retenu / non retenu / preuves insuffisantes`, pas ajout automatique
  de tous les candidats. Un slot produit exige ses gates ; un échec peut être un résultat utile.
  **Inventaire puis mesures le 6 septembre 2026 :**
  [r4-bakeoff-inventory.md](r4-bakeoff-inventory.md),
  [r4-bakeoff-protocol.md](r4-bakeoff-protocol.md),
  [r4-bakeoff-results.md](r4-bakeoff-results.md).
  Décision **non retenu** pour un slot conservateur en plus de Lanczos ;
  **preuves insuffisantes** pour un ranking perçu. RealPLKSR Nomos fetché
  (CC-BY-4.0). SeedVR2-3B q8 reste expérimental. p95 non publié. p50 warm
  SeedVR2 non obtenu. Aucun ajout au catalogue.
- **R5 / AE10 :** contrat figé par image avant UI de multi-sélection, ordre stable et annulation
  coopérative. Reprise avec recette et runtime exacts, conflit isolé par item, pause explicite
  après l'image active. Test de 200 éléments légers pour l'ordonnancement et sous-ensemble
  réel pour le coût moteur ; ne pas confondre les deux preuves ni lancer 200 inférences lourdes
  sans budget. L'Advisor peut enrichir plus tard les réglages manuels déjà corrects.
  **Cartographie le 7 septembre 2026 :** [r5-per-image-contract.md](r5-per-image-contract.md).
  File globale déjà là ; v6 figé ; schéma v7 cœur/CLI (héritage vs override
  hashé) ; `--item-param`, `--item-geometry`, `--item-format` et
  `--item-model` hors `plan_hash` ; UI Lanczos sharpening, échelle 2×/4×,
  format et autre moteur par image. Un `model_id` d’item distinct est
  enregistrable mais pas exécuté. La reprise revérifie l’identité source
  et conserve le `plan_hash` d’enveloppe si un overlay a réécrit
  destination ou géométrie dans `batch.json`.
- **R6 / AE11 :** versions cohérentes dans les futurs artefacts, dépendances isolées, installation
  depuis archive propre, compte neuf, dialogue natif, VoiceOver/clavier/reduced motion,
  arrêt/reprise et désinstallation documentés. Séparer gates locaux ad hoc des opérations
  Developer ID/notarisation nécessitant l'autorité du propriétaire. Quick Look/Services/Partager
  viennent après la fiabilité ; aucun plugin Adobe, RAW ou redesign global prioritaire.
- **R7 / AE12 :** audit des frontières macOS puis choix motivé d'un seul paquet Linux.
  La CLI historique ne qualifie pas la GUI Linux. Rejouer imports, Lanczos, moteur disponible,
  preuves, dialogues, comparaison, file/reprise et exports sur Linux réel. Pas de schéma divergent,
  de CUDA présumé ou de validation Linux déduite du build Mac. L'organisation locale des processus
  doit être adaptée à cet hôte, pas installer l'application Portly macOS sur Linux.

### Dépendances humaines et définition de fin de lot

AE5 reste ouvert tant que corpus réel licencié, sorties Topaz authentiques/versionnées et
évaluateurs indépendants manquent. AE7 exige une calibration du domaine et un comportement
prudent hors domaine ; AE8 exige faux positifs mesurés et consentement pour l'identité visage.
Ne pas promouvoir les métriques exploratoires en recommandations produit pour contourner cela.

Chaque livraison de lot contient : périmètre et hors-périmètre, fichiers modifiés, version
de base/diff testé, commandes et résultats exacts, preuves conservées sans images privées
dans Git, risques ouverts et une seule prochaine action. Mettre à jour STATUS et le paragraphe
AE concerné ; ne pas cocher les gates humains ou matériels par inférence. Commit atomique puis
push seulement avec autorisation résolue, sur la branche vérifiée. Pour un lot documentaire,
contrôles de cohérence/liens suffisent : ne pas annoncer un nouveau test de l'application.
