# Roadmap IA / effort — macOS puis Linux

État de départ : 4 septembre 2026, branche `codex/macos-local-workflow`, commit source
`8345ad1`, après livraison de U1–U6. Ce document est le plan d'exécution actif pour faire
évoluer l'application desktop.
Il complète la roadmap normative [`ROADMAP_TERRA_LUNA.md`](ROADMAP_TERRA_LUNA.md) sans
réinterpréter les preuves historiques Windows/RTX ni fermer les gates scientifiques ouverts.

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

Chemin critique produit : `AE0 → AE1 → AE2 → AE3 → AE4 → AE6 → AE7 → AE10 → AE11 → AE12`.
AE5 démarre après AE0 en parallèle du travail UI ; il bloque les recommandations, pas les
correctifs d'expérience. AE8 et AE9 peuvent avancer en parallèle après stabilisation des contrats.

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

## 7. Premier enchaînement exécutable

1. ~~AE0 : réconciliation documentaire et baseline propre.~~ **done**
2. ~~AE1 : contrat des états runtime par SOL, puis implémentation et tests par LUNA.~~ **done**
3. ~~AE2 : simplification du parcours macOS sur le contrat stabilisé.~~ **done**
4. ~~AE3 : vrai 1:1 avant toute nouvelle fonction IA visible.~~ **done**
5. ~~AE4 : audition ROI, aveugle, vues d’inspection et préparation explicite.~~ **done**
6. AE5 : importer et rejouer le challenge Topaz ; AE6 attend ce corpus commun.

Après chaque lot : gate local, mise à jour honnête de `STATUS.md`, commit atomique et push sur
la branche courante. Aucun lot ne ferme un gate matériel, humain ou commercial par inférence.
