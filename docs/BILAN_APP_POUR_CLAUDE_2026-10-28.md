# Bilan de Raster Upscale pour Claude au 28 octobre 2026

Raster Upscale est une **alpha Mac fonctionnelle pour l’agrandissement local et la comparaison traçable**. Le code actuel passe les contrôles rejoués. Le principal travail produit reste la qualification de la candidate d’octobre, notamment son installation SeedVR2 sur un compte vierge et son accessibilité. Un défaut de compatibilité BigTIFF est reproduit ci-dessous. Plusieurs bugs des anciens bilans sont déjà corrigés et ne doivent pas être rouverts.

Ce bilan aide Claude à reprendre la revue. **[ROADMAP.md](../ROADMAP.md) reste l’unique ordre des travaux.** Les niveaux de priorité ci-dessous expriment l’impact ; ils ne créent aucun lot. Aucun code applicatif n’a été modifié pendant cette revue.

## État exact des sources et des applications

Branche `codex/macos-local-workflow`, HEAD `17e782afd5bb67e8fa45d7dc4ba505bcf410c6d0`, daté du 17 octobre. Arbre propre au début du bilan. Les répertoires suivis `app/`, `src/`, `scripts/` et `tests/` sont identiques à ceux de `86b1193`, révision de la candidate qualifiée partiellement le 17 octobre.

| Objet | État établi |
| --- | --- |
| Dernière livraison utilisateur documentée | [26 septembre](releases/2026-09-26/RELEASE.md), Apple Silicon, signature ad hoc. Lanczos et un traitement SeedVR2 ont réellement réussi dans ce paquet. |
| Candidate plus récente | [17 octobre](releases/2026-10-17-candidate/RELEASE.md), source `86b1193`. Elle contient les corrections R16-02/03/06, mais ne remplace pas la livraison de septembre. |
| Paquets présents le 28 octobre | Les deux copies locales existent et les SHA-256 de leurs exécutables correspondent aux reçus : septembre `517b30ad…`, octobre `27efb2c4…`. |
| Identification visible | Les deux paquets déclarent `0.1.0`. La version seule ne permet donc pas de les distinguer ; utiliser date, chemin et empreinte. Le cœur Python déclare séparément `0.5.0`. |

Les copies se trouvent dans `output/app-final-2026-09-26/Raster Upscale.app` et `output/r16-05/candidate-86b1193-ready/Raster Upscale.app`. `/Applications/Raster Upscale.app` n’existe pas lors du contrôle. Cela ne permet pas de déterminer quel paquet le propriétaire ouvre habituellement.

## Capacités et limites du produit

L’architecture existante est à conserver : interface React, pont Rust/Tauri, cœur Python et workers isolés. La CLI et l’app partagent les contrats de traitement et de preuves.

- **Traitement local :** Lanczos, dimensions de sortie, destination choisie, gestion des collisions et exports PNG/JPEG/WebP/TIFF selon la profondeur admise.
- **Comparaison :** avant/après, zoom et déplacement, deux à quatre versions, zones nommées, audition sur une zone et lecture d’un extrait du master.
- **Persistance :** réouverture après redémarrage, intégrité des preuves, bibliothèque, file reprenable et export local de diagnostic support.
- **Modèles :** poids, compatibilité de l’hôte et runtime distingués ; téléchargement demandé explicitement, licences, empreintes, annulation/reprise et retrait séparé du runtime et des poids.
- **Précision :** traitement Lanczos RGB/RGBA 16 bits vers PNG/TIFF, sans conversion silencieuse en 8 bits. Le chemin native16 est borné à 16 777 216 pixels et 256 Mio par fichier ; les files multi-images 16 bits et les entrées 16 bits dans un moteur IA restent hors contrat.

Les quatre profils ne représentent pas quatre moteurs : **Fidèle**, **Netteté douce** et **Texte / illustration** utilisent Lanczos ; **Créatif IA** utilise SeedVR2 expérimental. Netteté douce n’est pas une restauration neurale, Texte n’est pas une restauration OCR. Une empreinte valide prouve l’intégrité du fichier, pas sa fidélité visuelle.

Sources : [profils](../app/src/upscale/presets.ts), [guide utilisateur](GUIDE_UTILISATEUR.md), [contrat de précision](precision-contract.md), [parcours Modèles](r16/R16-03c.md). Les observations natives sont rattachées à leur paquet dans les reçus de livraison et la [matrice R16-05](r16/R16-05-matrice.md).

## Bugs confirmés et statut des corrections

### B28-01 BigTIFF big-endian 16 bits refusé

**P2, présent dans le code actuel, reproduit le 28 octobre.** Un fichier BigTIFF RGBA uint16 valide peut être lu par `read_tiff16`, mais `inspect_image` échoue avec `UnidentifiedImageError: cannot identify image file`. Le préflight appelle cette inspection Pillow avant d’accéder au chemin native16 : le traitement reste donc inaccessible pour ce fichier.

La reproduction utilise quatre fichiers synthétiques de 8 × 6 pixels, aux mêmes valeurs RGBA, écrits par `write_tiff16`, avec compression Deflate :

| Conteneur | Ordre des octets | Lecture native exacte | Inspection et préflight Lanczos |
| --- | --- | --- | --- |
| TIFF classique | little-endian | Oui | Réussite, 16 bits reconnus, exécution admise |
| TIFF classique | big-endian | Oui | Réussite, 16 bits reconnus, exécution admise |
| BigTIFF | little-endian | Oui | Réussite, 16 bits reconnus, exécution admise |
| BigTIFF | big-endian | Oui | Échec Pillow avant plan exécutable |

Les quatre sources sont inchangées ; aucun dossier de run n’est créé. Il s’agit d’un refus de compatibilité, sans corruption ni quantification silencieuse observée. Le 17 octobre, la candidate native affichait l’aperçu de ce type de fichier, puis refusait sa création avec `batch.configuration` : l’aperçu n’atteste donc pas la capacité de traitement.

**Localisation :** [inspection Python](../src/raster_upscale/image/io.py), fonction `inspect_image`, ligne 72 ; [préflight](../src/raster_upscale/planning/preflight.py), ligne 105 ; [décodeur native16](../src/raster_upscale/image/tiff16.py). Le test `test_big_endian_bigtiff_cannot_silently_enter_eight_bit_execution` dans [test_image_precision.py](../tests/test_image_precision.py) protège le refus d’une conversion silencieuse ; il ne prouve pas qu’un run BigTIFF réussit.

**À décider dans la roadmap :** soit prendre en charge cette variante dans la chaîne complète de métadonnées/préflight/native16, soit annoncer son incompatibilité avant lancement avec une erreur compréhensible. Toute correction doit préserver profondeur, alpha, profil et orientation, puis être rejouée dans un paquet identifié. [Reproduction et empreintes](audits/2026-10-28/bigtiff-reproduction.json).

### B28-02 Durée différente après réouverture dans la livraison de septembre

**P2 pour ce paquet, corrigé dans les sources et la candidate.** Le même résultat SeedVR2 affichait 171 s à la création et 149 s après réouverture : deux périmètres temporels étaient utilisés. R16-02a fait lire la durée persistée du record dans les deux cas et affiche « non enregistrée » pour un ancien run sans mesure.

La candidate du 17 octobre conserve notamment 113 ms pour le résultat PNG16 à la création, à la réouverture et après redémarrage. **Ne pas réimplémenter ce correctif.** Si le propriétaire voit toujours le problème, identifier d’abord son paquet. [Correction](r16/R16-02a.md), [validation native](r16/R16-05-matrice.md).

### B28-03 SeedVR2 dépendant du dépôt dans la livraison de septembre

**P1 pour la portabilité de ce paquet, corrigé dans les sources et la candidate ; qualification utilisateur incomplète.** L’ancien pont cherchait l’environnement MLX dans le chemin du dépôt figé à la compilation. Un succès sur le Mac de développement ne démontrait pas une installation autonome.

R16-03 ajoute Python autonome, installation gérée et résolution explicite : variable d’environnement valide, puis runtime géré ; le repli vers le dépôt est réservé au développement. La sélection `managed` et Metal ont été vérifiés en release hors dépôt. L’interface d’installation est implémentée, mais le parcours compte vierge → licences → installation → première image SeedVR2 reste à qualifier. [Backend et preuves](r16/R16-03b.md), [interface](r16/R16-03c.md).

## Anciens problèmes à ne pas rouvrir

| Ancien constat | État actuel et preuve |
| --- | --- |
| Crop obsolète publié après changement de contexte ou réponse tardive | Gestionnaire de tickets, invalidation et tests asynchrones dans [M18-03](m18/M18-03.md). |
| Lint/formatage rouges dans le bilan du 18 septembre | Contrôle frontend complet vert le 28 octobre. |
| Bundle d’entrée au-dessus de 500 kB | Chargement différé en [R16-02b](r16/R16-02b.md) ; **490,65 kB** au build du 28 octobre, seuil inchangé. |
| SeedVR2 reste affiché indisponible après modification dans Modèles | Invalidation de la sonde et test de navigation rouge puis vert en [R16-03c](r16/R16-03c.md). |
| Double vérification runtime dépassant le délai natif | Résultat d’intégrité réutilisé en [R16-03b](r16/R16-03b.md), sans relever le délai. |
| Monolithe Rust sans séparation | Trois extractions réalisées en [R16-06](r16/R16-06d.md). `upscale.rs` reste volumineux : 9 306 lignes, contre 12 143 au départ R16 ; dette de maintenance, pas panne démontrée. |

## Validations encore manquantes

**Qualification de la candidate, enjeu de livraison P1.** R16-05b/c restent partiels : clavier seul de bout en bout, VoiceOver, compte macOS vierge, installation puis premier rendu SeedVR2 et étude formative avec cinq personnes. Trois sorties CPU natives et les dialogues différés ont été vérifiés sur la candidate. Les essais de file, pause/reprise et exports sur d’anciens paquets ne qualifient pas automatiquement chaque nouvelle candidate. Intel reste non qualifié ; notarisation et distribution publique sont hors périmètre actuel.

**Performance SeedVR2 insuffisamment établie.** La campagne R16-04 s’arrête sur la pression mémoire globale du Mac avant le premier retour SeedVR2 512 → 1024. Aucune erreur OOM du worker n’est observée, aucune causalité propre à SeedVR2 n’est établie. Les sorties 2K/4K ne sont pas testées après cet arrêt. Les quelque 149 s de septembre concernent un autre essai et ne constituent pas une baseline garantie de la candidate.

Lanczos termine les trois tailles, avec p50 descriptifs de 0,082 s, 0,536 s et 1,176 s pour les sorties carrées 1024, 2048 et 4096, seulement trois mesures par taille sur cet hôte partagé. Aucun p95 n’est estimé. [Mesures et conditions](benchmarks/R16-04-performances-locales-2026-10-17.md).

**Recherche encore ouverte, distincte d’un bug applicatif.** Nomos est vérifié techniquement sur MPS, sans admission produit. R16-07c attend notamment le contrôle Real-ESRGAN, la résolution de sa licence de poids, la validation des cellules OCR et les lecteurs. HY-14/S6 n’a aucune seed SeedVR2 complète ; HY-25 a douze étapes non exécutées après l’arrêt mémoire. La finition SDXL a été arrêtée après quatre préférences sur quatre pour SeedVR2 seul. Aucun de ces constats ne justifie l’ajout d’un moteur ou une promesse de supériorité commerciale. [R16-07c](r16/R16-07c.md), [R16-08d](r16/R16-08d.md), [décision SDXL](cd/CD-08-finish-decision.md).

**Outillage et maintenance.** Le build natif du 17 octobre avait nécessité `RUSTFLAGS='-C strip=none'` face à une erreur Mach-O de la chaîne Rust/LLVM ; aucun rebuild n’est effectué ici. Le 28 octobre, Portly ne démarre pas (`kLSNoExecutableErr`, code -10827) : incident d’outillage séparé de Raster Upscale. Les tests Python émettent des avertissements de dépréciation tifffile/NumPy, sans échec. Les versions identiques `0.1.0` des deux apps compliquent leur identification par un utilisateur.

## Contrôles et portée du bilan

Contrôles exécutés le **28 octobre 2026**, sur HEAD sans modification du code :

| Contrôle | Résultat |
| --- | --- |
| `npm --prefix app run check` | Vert : types générés, lint, formatage, **295 tests dans 50 fichiers**, compilation et build. |
| `cargo test --locked --manifest-path app/src-tauri/Cargo.toml` | **110 réussis**, zéro échec, zéro ignoré ; 107,90 s pour les tests. |
| Python ciblé | **97 réussis**, aucun skip : contrôleur desktop, versions, runtime SeedVR2, Lanczos native16, conversion native16, préflight et matrice de pannes batch. |
| Reproduction BigTIFF | Quatre variantes inspectées ; refus big-endian confirmé, sources intactes. |
| Exécutables des deux paquets locaux | Empreintes conformes aux reçus historiques. |

[Commandes exactes, résultats et empreintes des logs](audits/2026-10-28/validation.json). Journaux bruts et fixtures conservés localement sous `output/bilan-app-2026-10-28/`.

Le **dernier gate complet archivé** reste celui du **17 octobre sur `86b1193`** : 1 246 tests Python, deux skips préexistants, 295 frontend, 110 Rust, couverture 82,64 % ; 38 tests UI séparés avec IPC simulé. [Reçu intégré](r16/R16-04b-integrated-checks.json).

Le gate complet, la suite UI Chromium, une nouvelle session native et un build macOS ne sont pas rejoués pour ce bilan. Aucun modèle n’est chargé, aucune licence acceptée, aucun runtime installé. Les succès ciblés d’aujourd’hui ne ferment pas la qualification native et ne constituent pas une recherche exhaustive de bugs.

## Reprise proposée à Claude

Commencer par identifier le paquet réellement utilisé, puis reprendre les conditions humaines de **R16-05b/c**, première priorité ouverte dans la roadmap. Le refus BigTIFF est à rattacher explicitement à un lot de correction avant implémentation. Les travaux R16-07/08 gardent leurs prérequis de licence, de matériel et de revue humaine ; aucune relance lourde automatique.

Message prêt à transmettre :

> Tu reprends Raster Upscale, dépôt `/Volumes/Dev/Code/ChatGPT-Upscale_Lab`. Lis `AGENTS.md`, `ROADMAP.md`, `.grok/skills/upscale-lab-protocol/SKILL.md`, `docs/HANDOFF_CODEX_R16_2026-10-16.md`, puis ce bilan. Réponds en français. Le code applicatif de HEAD `17e782a` est identique à celui de la candidate `86b1193` ; la dernière livraison utilisateur documentée reste celle du 26 septembre. Vérifie quel paquet est utilisé avant de diagnostiquer les bugs de durée ou de runtime déjà corrigés. Le défaut BigTIFF big-endian est reproduit avec une preuve JSON. Propose son rattachement à la roadmap et les critères de correction, sans réordonner les lots. Poursuis la qualification R16-05 dans son périmètre, en laissant les gestes humains au propriétaire. Ne présente ni les tests simulés comme des essais natifs, ni les arrêts mémoire comme un OOM établi du moteur. Aucune dépense, CI hébergée, messagerie, publication ou `git push` ; aucun reset/clean/stash global. Ne relève aucun seuil et n’ajoute aucun skip. Ne modifie pas à la main le bloc généré de `STATUS.md`. Ne relance pas SeedVR2 ou une campagne lourde au seul motif de compléter un tableau.
