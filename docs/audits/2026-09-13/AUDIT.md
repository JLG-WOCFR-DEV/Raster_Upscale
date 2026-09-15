# Raster Upscale — état de l’art et revue du 13 septembre 2026

**Verdict :** le produit possède une base solide de laboratoire local et un parcours d’agrandissement déjà utilisable. La priorité est la fiabilité du paquet livré et des messages d’erreur, puis la simplification du mode Simple. Ajouter beaucoup de modèles ou refaire le design maintenant disperserait l’effort.

Le plan directement transmissible est [PLAN_GROK.md](PLAN_GROK.md). Aucun correctif applicatif n’a été réalisé pendant cette revue.

## Périmètre et niveau de preuve

| Surface | État réellement examiné |
| --- | --- |
| Code | `codex/macos-local-workflow`, HEAD `862e1438f059fc15e7b93b1f681d35f98326813b` ; arbre initial propre |
| Versions déclarées | Python 0.5.0 ; npm/Cargo/Tauri 0.1.0 ; cette séparation est intentionnelle |
| Interface du code actuel | Vite dans le navigateur intégré, 1280×720 environ ; Bibliothèque alimentée par les fixtures prévues par l’app, sans accès Tauri |
| Interface native | Paquet G19 du 9 septembre, antérieur au drop plein cadre de `232ac2d` ; captures de la fenêtre macOS pendant cette revue |
| Binaire natif | SHA-256 `553ddb2a9fcc0d025d9020e78d43062e21ef19993cd3ddee7ca4f04801afb262` |
| Traitement testé | Petites images synthétiques 8/16 bits, via cœur du dépôt et helper du paquet ; réouverture native d’un résultat 8 bits existant |
| Recherche externe | Documentations et dépôts officiels consultés le 13 septembre 2026 ; fonctionnalités annoncées, sans benchmark concurrent exécuté |

Les captures sont nouvelles, enregistrées puis rouvertes pour contrôle. La session d’audition native a été observée alors que sa configuration changeait en parallèle ; son lancement et son issue n’ont pas été entièrement contrôlés par cet audit. Son attente à 0 % est un constat d’interface, **pas une preuve de deadlock**.

Les anciens bilans ont servi à orienter les vérifications. Ils ne constituent pas la preuve des défauts actuels. Les chiffres ci-dessous ne valent ni gate complet vert, ni qualification native de toutes les fonctions.

## 1. État de l’art : produits comparables

| Produit | Référence utile aujourd’hui | Conséquence pour Raster Upscale |
| --- | --- | --- |
| **Topaz Gigapixel** | Modèles spécialisés, sélection automatique, comparaison, réglages par image et traitement par lots ; rendu local proposé. [Produit](https://www.topazlabs.com/topaz-gigapixel), [batch](https://docs.topazlabs.com/topaz-gigapixel/functions/batch-processing), [Auto](https://docs.topazlabs.com/gigapixel-ai/functions/auto-mode) | Le standard est un résultat facile à obtenir puis à contrôler. Prioriser prévisualisation, erreurs récupérables et réglages cohérents. Aucune supériorité qualitative mesurée ici. |
| **Upscayl Desktop** | Application libre d’upscaling disponible sur Linux, macOS et Windows. Son dépôt distingue le desktop local et le service cloud. [Dépôt officiel](https://github.com/upscayl/upscayl) | La simplicité et le traitement local sont déjà des attentes de base. Les preuves vérifiables et l’inspection de fidélité peuvent différencier Raster. |
| **Adobe Camera Raw / Lightroom** | Super Resolution double largeur et hauteur, avec prévisualisation et intégration au flux photo ; Camera Raw documente notamment JPEG/TIFF en plus des sources RAW prises en charge. [Documentation Adobe](https://helpx.adobe.com/camera-raw/desktop/edit-and-enhance-images/sharpening-and-noise/enhance.html) | La gestion des dimensions, de la couleur et du fichier final compte autant que le modèle. Conserver l’effort sur exports fiables et précision. |
| **Krea Enhancer** | Choix de modèles, intensité et ressemblance, versions successives, comparaison avant/après. La documentation explique que les détails reconstruits ne prouvent pas ce qui existait dans l’original. [Documentation Krea](https://www.krea.ai/docs/user-guide/features/enhancer) | Rendre explicite l’effet du traitement et comparer plusieurs essais. Un beau détail généré ne doit pas être présenté comme une information retrouvée. |
| **Magnific** | Séparation visible entre modes Creative et Precision, modèles et presets adaptés ; contrôle de créativité, ressemblance et netteté selon le mode. [Documentation Magnific](https://www.magnific.com/ai/docs/image-upscaler) | Séparer clairement l’intention de fidélité de l’intention créative. « Photo » seul décrit un contenu, pas le risque de modification. |
| **chaiNNer** | Pipelines de traitement à nœuds, modèles communautaires et plusieurs moteurs d’exécution. [Site officiel](https://chainner.app/), [dépôt](https://github.com/chaiNNer-org/chainner) | Bon repère pour recettes et modularité du Lab. Une interface à nœuds n’est pas nécessaire au parcours Simple existant. |

Le marché propose donc trois expériences complémentaires : **agrandir rapidement**, **restaurer une photo**, **réinterpréter avec l’IA**. Raster couvre bien la première avec Lanczos et expérimente la troisième avec SeedVR2. Son principal manque fonctionnel est un chemin de restauration neuronale rapide, conservateur et suffisamment validé pour un usage courant.

### Ce que la recherche change dans le plan

- **Fidélité et réalisme perceptuel sont des objectifs distincts.** Le compromis perception/distorsion justifie des évaluations séparées, sans « meilleur modèle » universel. [Blau et Michaeli](https://arxiv.org/abs/1711.06077)
- **Les compétitions récentes distinguent encore les objectifs.** NTIRE 2026 SR ×4 présente des pistes de restauration et de qualité perceptuelle ; un classement de concours ne prouve pas une supériorité sur les images personnelles de l’utilisateur. [NTIRE 2026](https://ntire-sr.github.io/2026/)
- **La famille rapide mérite une admission ciblée.** Real-ESRGAN est un socle pratique de restauration ; PLKSR explore des CNN efficaces. Ils sont des candidats à mesurer sur les hôtes cibles, pas des gagnants déjà établis. [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN), [PLKSR](https://github.com/dslisleedh/PLKSR)
- **La famille générative progresse, mais a un coût d’intégration.** Le dépôt SeedVR publie SeedVR2 et ses configurations de restauration. Son existence ne valide ni les performances de la conversion MLX utilisée ici, ni les textes/logos, ni le 16 bits du produit. [SeedVR](https://github.com/ByteDance-Seed/SeedVR)

Positionnement proposé : **un atelier local pour agrandir, comparer et conserver des résultats dont le traitement est vérifiable**. La preuve atteste les fichiers et l’exécution ; elle ne garantit pas à elle seule la fidélité visuelle. Le scénario documents/logos/archives est une différenciation plausible à confirmer avec des utilisateurs et un corpus adapté.

## 2. Bugs et défauts techniques

Priorités : P1 = traitement ou diagnostic important cassé ; P2 = comportement dégradé ou validation fragile ; P3 = maintenance. Aucun P0 de perte de données n’a été démontré dans le périmètre examiné.

### B13-01 — P1 — Un précontrôle refusé émet deux JSON et le mauvais code de sortie

**Confirmé sur HEAD et sur le helper G19.** Un `batch run` Lanczos avec un device CUDA non déclaré doit être refusé avant inférence. Sur HEAD, stdout contient successivement `preflight.failed` puis `batch.execution` avec le message `2`. Le processus sort avec 1 au lieu de conserver le refus de configuration 2.

Reproduction : `.venv/bin/python docs/audits/2026-09-13/repro_machine_contract.py` → test rouge, `exit=1; stdout_envelopes=2`.

Cause localisée : `src/raster_upscale/cli_support.py:275` lève `typer.Exit(2)` après avoir écrit la réponse. `src/raster_upscale/cli_commands/batches.py:524` intercepte aussi `RuntimeError`. Dans l’environnement installé, `typer.Exit` hérite de `RuntimeError`. Le refus normal est donc réinterprété comme une nouvelle panne d’exécution.

Correction attendue : laisser remonter la sortie contrôlée, une seule enveloppe machine, cause structurée conservée, aucune inférence ni écriture de résultat. Tester au niveau du processus CLI, pas uniquement les helpers. Inventorier les autres commandes qui utilisent le même motif avant d’étendre la correction.

### B13-02 — P1 — Rust exige les champs de réussite dans une réponse d’échec

**Confirmé sur les structures extraites du code actuel.** Même avec une seule enveloppe JSON valide, un échec de préflight peut contenir `result={dry_run,plan}`. Rust tente d’abord de désérialiser `MachineEnvelope<BatchRunResult>`, qui exige `batch_id`, avant de regarder `status`.

Reproduction : `.venv/bin/python docs/audits/2026-09-13/repro_rust_envelope.py` → `missing field batch_id`. Ce harnais extrait les structures de production dans un petit crate temporaire ; il vérifie la désérialisation, pas tout le transport natif.

Fichiers : `app/src-tauri/src/upscale.rs:1070`, `:1151`, `:1436`, `:5222`, `:6103`.

Correction attendue : lire et valider l’enveloppe et son statut avant de désérialiser le payload approprié. Préserver la validation stricte de toutes les réussites ; ne pas rendre arbitrairement `batch_id` optionnel pour faire disparaître le symptôme. Couvrir aussi échec sans résultat, interruption, résultat partiel et JSON réellement invalide.

**B13-01 et B13-02 sont indépendants : corriger uniquement Python laisse le parseur Rust incorrect pour un préflight refusé.**

### B13-03 — P1 — Le helper du paquet ne possède pas le chemin 16 bits du dépôt

**Confirmé par traitement synthétique comparatif.** [Reproduction](repro_bundle.py) : source TIFF 8×6 RGB uint16 → Lanczos ×2 TIFF.

| Environnement | 8 bits | 16 bits |
| --- | --- | --- |
| Cœur du dépôt | Réussite | Réussite, sortie `(12,16,3)` en `uint16` relue |
| Helper G19 | Réussite | Refus `batch.configuration`: `Only verified 8-bit delivery is available; 16-bit delivery remains gated by S5` |

Sans demande explicite `--bit-depth 16`, le helper refuse également les pixels source 16 bits au préflight et déclenche les deux enveloppes de B13-01. Les originaux synthétiques sont restés inchangés.

Le paquet existe et son 8 bits fonctionne ; la qualification 16 bits ne peut pas être déduite de pytest ni de son numéro de version. Le défaut exact de fabrication du helper reste à isoler. Refaire un build sans vérifier son contenu ne suffit pas comme correction.

À traiter dans `scripts/macos/runtime.spec`, `scripts/macos/build-sidecar.sh`, `scripts/macos/build-app.sh`, `app/src-tauri/src/upscale.rs` et les reçus de release : identité de build immuable, capacités du helper effectivement lancé, smoke 8/16 bits du helper final, puis geste natif dans un nouveau paquet.

### B13-04 — P2 — Le refus 16 bits dépend d’abord de Metal

**Confirmé, dépendant de l’environnement.** `build_single_upscale_execution` sonde MFLUX à `upscale.rs:5078` avant de refuser la source 16 bits à `:5095`.

La suite Rust dans le bac à sable donne 73 réussites et 1 échec : elle reçoit « No Metal device available » au lieu de « SeedVR2 refuse les sources 16 bits ». Le même test rejoué hors bac à sable passe en 4,79 s, incluant son petit rendu Lanczos. Cela ne prouve pas que Lanczos est cassé ; cela prouve que l’admission et le test dépendent inutilement de l’accès GPU.

Correction attendue : vérifier la capacité source/moteur/format avant les sondes coûteuses ; test de refus indépendant de Metal, test de rendu Lanczos séparé. Ne pas masquer l’échec par un skip supplémentaire.

### B13-05 — P3 — Le gate frontend s’arrête au formatage

**Confirmé.** `npm --prefix app run check` s’arrête sur `app/src/upscale/BatchQueuePane.tsx`. Les étapes typegen et lint ont été franchies ; tests et build ne sont pas exécutés par cette commande après l’arrêt.

Lancements séparés : 200 tests Vitest passent, build TypeScript/Vite passe. Correction bornée : formater le fichier, relancer `check`, sans réécriture fonctionnelle ni nouvelles dépendances.

### Constats à ne pas transformer en bugs confirmés

- Audition native affichée à 0 % sur plusieurs observations : durée totale, moteur effectivement lancé et issue non maîtrisés. Le manque de feedback est confirmé ; sa cause d’exécution reste à reproduire.
- Les aperçus de comparaison sont limités à 3 072 px ; le code actuel annonce bien `1 pixel aperçu` pour le 1:1 optimisé (`VariantComparisonDialog.tsx:258`). Ce n’est pas un mensonge du contrôle actuel. L’inspection du master à pleine résolution reste une amélioration utile.
- Les formats mixtes, l’ordre, les identités canoniques et le transport des 200 overlays ont reçu des correctifs depuis le 8 septembre ; leurs tests actuels pertinents passent. Ne pas recopier B01–B09 de l’ancien rapport comme une liste encore ouverte.
- La limite native16, l’absence de lane multi-moteur par item et l’absence de qualification Linux complète sont des périmètres à respecter, pas des fonctions à déclarer terminées.

## 3. Revue de l’interface, par étape

### Étape 1 — Guide de démarrage : sain, à alléger

![Guide actuel](screenshots/03-guide-code-actuel.png)

Trois étapes, un CTA clair, possibilité de passer et focus visible : bonne base. Le guide parle déjà de preuve et d’aperçu avant le premier résultat. Garder la confidentialité et l’original préservé ; expliquer le détail des preuves au moment du résultat. Ajouter « Restauration » au guide ou unifier la présentation des profils : le code courant en propose quatre.

### Étape 2 — Accueil : sain

![Accueil actuel](screenshots/04-accueil-code-actuel.png)

L’image occupe le centre du parcours, la navigation Simple tient en quatre destinations et l’action est immédiatement compréhensible. Conserver cette direction. Amélioration légère : exemples de cas d’usage et accès « Ouvrir récent » quand un résultat vérifié existe. Ne pas recréer une landing page dans l’app.

### Étape 3 — Tester une zone : bonne idée, feedback insuffisant

![Configuration native d’audition](screenshots/01-audition-configuration.png)

La sélection directe et les traitements décrits sont pertinents. Les intitulés « Fidèle / Net / Photo IA » diffèrent de « Fidèle / Restauration / Photo / Texte ». Conserver les identifiants internes, harmoniser les mots. Le ROI très petit à l’échelle de l’image pourrait gagner un zoom local et une loupe ; vérifier d’abord les gestes existants.

![Attente native](screenshots/02-audition-etat.png)

Le traitement remplace presque tout l’espace par un panneau vide. Le compteur ne dit ni « candidat 1 sur 2 », ni quel traitement avance, ni le temps écoulé. `AuditionDialog.tsx:686` n’affiche pas les durées disponibles dans les événements, contrairement au stage d’upscale. Conserver la source et la zone visibles ; distinguer chargement, traitement, vérification, temps écoulé et progression inconnue. Tester l’annulation et son retour de focus. Aucun délai arbitraire ne doit tuer une inférence saine.

### Étape 4 — Résultat / comparateur : fonctionnel, Simple trop technique

![Résultat natif rouvert](screenshots/08-comparateur-natif.png)

Résultat réellement rouvert depuis une preuve existante : wipe, dimensions, nom de sortie, Finder et autre version sont présents. Les raccourcis, le zoom et le mini-navigateur constituent une base riche.

Le haut de l’image est chargé en outils ; de petits textes monospaces concurrencent le visuel. À droite, `faithful`, `pillow-lanczos`, `qualified · verified` et les anciens réglages désactivés restent affichés en Simple. Proposition : résumé résultat en quelques lignes, « Fichier vérifié » avec explication exacte, puis détails techniques repliables. Replier les réglages tant qu’on ne crée pas une nouvelle version. Préserver le moteur identifié et la distinction résultat/preuve.

La petite source 160×120 examinée n’est pas un benchmark de qualité visuelle ; sa capture sert à évaluer l’interface.

### Étape 5 — File d’attente : architecture utile, réglages trop longs

![File actuelle](screenshots/05-file-code-actuel.png)

L’import multi-image et le panneau de réglages sont identifiables. À 1280×720, les quatre cartes de profil prennent assez de place pour repousser facteur, format et destination sous le premier écran. Le texte d’état vide explique une « session de moteur » et les dossiers au lieu de guider une première action courte.

Proposition : avant import, expliquer « Ajoute des images ou un dossier ». Après import, afficher sélection, ordre d’exécution, cible et destination ; rendre le profil plus compact. Conserver l’action principale visible, les rejets par fichier et les contrôles de reprise. Le runtime absent et les contrôles désactivés de cette capture sont une limite normale du navigateur, pas une panne native.

### Étape 6 — Bibliothèque : lisible pour le Lab, mal adaptée à Simple

![Bibliothèque actuelle sur fixtures](screenshots/06-bibliotheque-code-actuel.png)

Recherche, filtres et panneau de détail sont présents. En mode Simple, le vocabulaire reste `Session / Run / Batch / Job`, « Schéma », « Mesures brutes » et « record ». Le filtre Comparaison passe sur une deuxième ligne ; les noms de preuves sont tronqués et il n’y a pas de vignette de résultat dans cette liste.

Proposition : une entrée par résultat/source, vignette bornée, date, dimensions, moteur lisible et action de réouverture. Garder la topologie de preuves et le JSON en Lab. Distinguer « non renseigné », « fichier absent » et « vérification échouée ». La capture utilise les fixtures intégrées : elle valide la composition, pas la découverte des vrais dossiers ni leur déplacement.

### Étape 7 — Modèles : disponible nativement, informations mal hiérarchisées

![Modèles du paquet natif](screenshots/09-modeles-natif.png)

Deux moteurs annoncés prêts, taille du cache et espace libre visibles ; séparation app/Lab utile. Mais Lanczos sans poids occupe une grande carte d’intégrité avec bouton désactivé et jargon `assets`, `in-process`, `none`, `implementation-code`.

En Simple, prioriser « À quoi sert ce moteur », « Disponible pour cette image », « Taille à télécharger », « Ce qui manque ». Pour Lanczos : « Inclus, aucun téléchargement ». Afficher une capacité précise avant « Prêt » lorsque le format ou la profondeur la limite. Ne pas confondre téléchargement des poids et disponibilité d’un worker d’exécution.

### Accessibilité : points observés et limites

Les arbres accessibles exposent des libellés pour la navigation, le zoom, les profils, le séparateur et l’annulation. Le guide affiche un focus net et le retour à son bouton a été observé. Les petits textes de métadonnées, les nombreux états désactivés et la densité des outils méritent une vérification à zoom accru.

Ce n’est pas un audit WCAG exhaustif : VoiceOver, lecture des changements en cours de traitement, parcours clavier complet, couleurs avec mesure calculée et mode sombre n’ont pas été qualifiés dans cette session. Les contrôles désactivés ne permettent pas de conclure à une violation de contraste. Critères de prochaine QA : navigation sans souris, focus restauré après modale/dialogue natif, annonce des erreurs, fenêtres 1024×768 et 1280×800, agrandissement 150–200 %.

## 4. Améliorations proposées et ordre

| Ordre | Amélioration | Impact | Taille indicative |
| --- | --- | --- | --- |
| 1 | Corriger les enveloppes CLI et Rust | Pannes compréhensibles ; reprise fiable | M |
| 2 | Réconcilier helper, capacités et build final ; qualifier 16 bits dans le paquet | Confiance dans le fichier réellement livré | L |
| 3 | Rendre le refus 16 bits indépendant de Metal et réparer le gate de formatage | Validation prévisible | S–M |
| 4 | Feedback d’audition : candidat, étapes, durée, annulation | Évite l’impression d’app bloquée | M |
| 5 | Résultat Simple centré sur l’image ; détails repliables | Compréhension immédiate | M |
| 6 | Unifier profils et afficher l’effet créatif sans ambiguïté | Meilleur choix de traitement | S |
| 7 | Compacter les réglages de file, destination visible | Moins de défilement et d’erreurs | M |
| 8 | Bibliothèque de résultats en Simple, preuves techniques en Lab | Retrouver et réutiliser une image | M–L |
| 9 | Modèles orientés capacités et actions utiles | Installation et diagnostic intelligibles | M |
| 10 | QA native de la chaîne complète et accessibilité | Robustesse avant diffusion | M–L |
| 11 | Un moteur neural rapide conservateur admis sur corpus | Comble le principal écart fonctionnel | L, recherche |
| 12 | Inspection de ROI du master à pleine résolution, cache borné | Contrôle des détails des grandes sorties | L, architecture |
| 13 | Benchmark réel froid/chaud, mémoire, temps par mégapixel | Progrès mesurables et ETA crédibles | M–L |
| 14 | Évaluation aveugle du texte, logos, visages et textures | Différenciation fondée sur des preuves | L, protocole |

S/M/L expriment la complexité relative, pas un engagement de durée. Réutiliser les exports, recettes, presets, annulations, cache et comparateurs existants. Reporter vidéo, cloud, éditeur à nœuds, nouveaux formats exotiques et auto-advisor non calibré.

## 5. Validation de cette revue

| Commande / contrôle | Résultat |
| --- | --- |
| `npm --prefix app run check` | Rouge au formatage de `BatchQueuePane.tsx` |
| `npm --prefix app test` | 36 fichiers, 200 tests passent |
| `npm --prefix app run build` | Passe ; entrée JS 482,42 kB, gzip 142,16 kB ; ce poids n’est pas une mesure de latence |
| Rust complet dans le bac à sable | 73 passent, 1 échoue sur l’ordre d’admission native16/Metal |
| Même test Rust natif16 hors bac à sable | 1 passe, 73 filtrés ; ne remplace pas un gate complet |
| Python ciblé : items, scheduling, géométrie, contrôleur desktop, versions, native16 | 76 passent, 14 avertissements, 120,69 s |
| Reproduction CLI | Rouge : deux enveloppes et exit 1 |
| Reproduction des structures Rust | Rouge : `missing field batch_id` |
| Comparaison cœur/helper | 8 bits OK des deux côtés ; 16 bits OK cœur, refus helper |
| Visuel | 8 captures acceptées pour les 7 étapes ci-dessus ; 1 capture supplémentaire du blocage normal Modèles dans le navigateur |

Les logs sont conservés dans [validation/](validation/). Les scripts d’audit n’ajoutent aucun test au gate existant. Les images de test sont synthétiques ; aucun poids n’a été téléchargé et aucune inférence neurale n’a été lancée par les scripts de cette revue.

Restent non vérifiés : gate Python complet et couverture actuelle, suite E2E navigateur complète, rendu TIFF16 par clic dans un nouveau bundle, gros lot natif, benchmark concurrent, performance neurale, VoiceOver et notarisation. Une commande réussie dans le dépôt ne prouve pas le contenu du paquet distribué.
