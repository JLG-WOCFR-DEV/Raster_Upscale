# Roadmap produit — Raster Upscale — 18 septembre 2026

> **Historique depuis le 16 octobre 2026.** L'ordre des travaux est fixé uniquement
> par [ROADMAP.md](../ROADMAP.md). Cette page conserve les contrats M18.

**Actualisation du 26 septembre :** [nouveau paquet Mac et vérification native](releases/2026-09-26/RELEASE.md).
Cette livraison remplace le paquet du 18 septembre pour l’usage local. Le détail
ci-dessous conserve le plan historique ; lire le reçu courant avant de reprendre
un lot. La finition SDXL évaluée ensuite est arrêtée après quatre préférences pour
SeedVR2 seul et ne bloque pas la livraison.

## Objectif et ordre

**Passer d'une alpha riche à une candidate Mac fiable, compréhensible et vérifiable, puis améliorer la qualité d'image sur preuves.** Le [bilan du 18 septembre](BILAN_APP_2026-09-18.md) fonde les priorités. Cette page actualise l'ordre de reprise ; elle ne déclare aucun lot livré du seul fait de sa rédaction.

Exécution guidée : [handoff Grok M18](HANDOFF_GROK_M18_2026-09-18.md), avec procédures techniques, tests et prompt de reprise.

**Complément du 25 septembre :** la [roadmap détails créatifs](ROADMAP_CREATIVE_DETAIL_2026-09-25.md)
ajoute les lots CD-01 à CD-14 à la tranche qualité : cils/peau plausibles, protocole
sur vrais portraits, SDXL/Sesqui en recherche et qualification Mac/Windows séparée.
Elle attribue les tâches simples à Grok, le runtime à Sol et les décisions complexes
à Astra, avec leurs efforts. Le travail Lab peut avancer indépendamment ; son
intégration produit reste conditionnée aux preuves et à une base M18 cohérente.

Ordre : **validation → paquet cohérent → parcours et fiabilité → qualification native → qualité mesurée**. La recherche ne bloque pas la sortie d'une bonne application Lanczos + Créatif IA expérimental.

Tailles relatives : S = changement borné ; M = plusieurs composants ou parcours ; L = plusieurs couches et qualification ; XL = dépendances matérielles ou étude. Ce ne sont pas des dates promises. Responsable indiqué par compétence, sans lancer ni déléguer automatiquement de travail.

## État réconcilié avec les anciens plans

| Ancien lot | Situation au 18 septembre | Suite |
| --- | --- | --- |
| R13-01 | Ancien problème dépassé ; nouveaux échecs lint/format | M18-01 |
| R13-02/03/04 | Corrections vérifiées dans le code : CLI, parseur Rust, admission avant GPU | Ne pas recoder ; embarquer et qualifier via M18-02/08 |
| R13-05 | Scripts de build renforcés, paquet installé toujours G19 | M18-02 |
| R13-06 | Feedback d'audition encore incomplet à la lecture | M18-04 |
| R13-07 | Résumé Simple partiellement corrigé dans HEAD | M18-05, QA avant nouvelle retouche |
| R13-08 | Libellés clarifiés dans le code | Vérifier migration/affichage dans M18-05 |
| R13-09/10/11 | File, bibliothèque, modèles à simplifier | M18-06/07 |
| R13-12 | Qualification native incomplète | M18-08 |
| R13-14 / HY-06 | Crop master déjà implémenté | Durcir M18-03, qualifier M18-08 ; ne pas recréer |
| HY-A / HY-23/24 | Plusieurs surfaces et diagnostics déjà présents | Vérifier dans le paquet, sans en faire des scores de qualité |
| A05 / HY-10 / R13-13 | Décision « preuves insuffisantes », aucun CNN admis | M18-10 conditionnel |
| HY-14 / HY-25 | Travail local / préenregistrement, expériences neurales non exécutées | M18-11 conditionnel |

## Jalon 0 — Rétablir une base livrable

### M18-01 · P1 · S — Validation reproductible

**Résultat attendu :** une seule commande de validation passe sur l'arbre destiné au build.

- Traiter Ruff B905 dans `planning/preflight.py` selon le contrat d'alignement des listes ; ne pas choisir `strict=False` pour faire taire la règle sans justification.
- Corriger le cycle d'état de `useMasterCrops` conjointement avec M18-03 si nécessaire ; aucun changement global de règle lint.
- Formater seulement les deux fichiers signalés, puis inspecter le diff.
- Rejouer `npm --prefix app run check`, puis `bash scripts/check-local.sh` ; conserver code de sortie, environnement, nombre de tests, couverture et skips. Les échecs suivants éventuels deviennent des tâches concrètes, pas des exclusions automatiques.

**Acceptation :** gate complet vert, aucune assertion supprimée, aucun skip ajouté pour masquer une régression ; modifications locales HY préservées. Responsable : maintenance frontend/Python.

**Statut 18 sept. 2026 :** livré. Preuve : [M18-01](m18/M18-01.md). `check-local.sh` exit 0 ; 244 tests frontend ; 97 Rust ; 1120 pytest / 2 skips allow-list ; couverture 83,97 %.

### M18-02 · P1 · L — Produire une candidate cohérente

**Dépendance :** M18-01. **Résultat :** le `.app` ouvert contient réellement les capacités validées.

- Exécuter les scripts existants `build-sidecar.sh` / `build-app.sh`, conserver G19 et enregistrer l'état exact des sources ; préférer un état versionné reproductible, sinon joindre diff et inventaire des fichiers non suivis nécessaires.
- Vérifier manifestes frontend/helper, hashes des exécutables finaux signés et capacités réellement annoncées. Ne pas déduire la révision du paquet de son répertoire de lancement.
- Rejouer hors dépôt les smokes 8 bits, PNG16/TIFF16 et refus JPEG/WebP16 ; prouver l'absence d'emprunt au `.venv` de développement.
- Faire un premier aller-retour natif : source synthétique → traitement → fichier relu → fermeture complète → résultat rouvert.

**Acceptation :** reçu unique qui identifie le paquet, les sources et le helper ; dimensions/dtype/hashes/source inchangée vérifiés. Signature ad hoc explicitement distinguée d'une distribution notarialisée. Responsable : runtime/release macOS. Une capacité indisponible est refusée avant lancement, sans être déclarée livrée.

**Statut 18 sept. 2026 :** partiel. Preuve : [M18-02](m18/M18-02.md). Helper 8/16 bits et refus hors dépôt OK ; hash frontend distinct après dernière signature ; clic UI 160×120 non testé.

## Jalon 1 — Fiabiliser l'inspection et rendre le parcours évident

### M18-03 · P1 à vérifier · M — Aucun crop périmé affiché

**Dépendance :** aucune pour la reproduction ; à coordonner avec M18-01. Partir du risque B18-03, pas d'un bug natif prétendument observé.

- Reproduire avec promesse retardée : A commence, variantes changent ou retour à l'aperçu, A termine ; couvrir aussi A/B résolues dans l'ordre inverse et fermeture.
- Si le défaut est confirmé, rendre obsolètes les anciennes requêtes et vérifier l'identité de la vue avant publication d'un succès ou d'une erreur.
- Conserver centre de ROI, dimensions et distinction crop master/aperçu écran ; tester un motif haute fréquence connu.

**Acceptation :** la dernière intention de l'utilisateur gagne ; aucune ancienne erreur ou image n'écrase la vue courante ; contrôles géométriques Rust existants conservés ; test du cycle asynchrone. Responsable : frontend avec appui pont image si nécessaire.

### M18-04 · P2 · M — Audition compréhensible pendant toute l'attente

**Résultat :** l'utilisateur voit la zone, le candidat actif, l'étape et le temps écoulé.

- Garder la source/ROI visible ; annoncer « traitement 1 sur 2 », le nom et la phase disponibles.
- Afficher une progression indéterminée quand le total est inconnu ; aucune ETA inventée ni arrêt arbitraire d'une inférence saine.
- Annulation explicite, échec partiel intelligible, reprise ciblée et retour de focus.

**Acceptation :** deux candidats Lanczos, cache, erreur partielle, annulation en préparation/exécution et réponse tardive testés ; changement de source sûr ; capture dans la candidate. Responsable : frontend/événements existants.

### M18-05 · P2 · M — Résultat Simple centré sur l'image et le fichier

**Dépendance :** M18-02 pour comparer au paquet courant. Conserver les améliorations de `UpscaleSettings` et `presets` déjà présentes.

- Vérifier les nouveaux libellés partout, sans changer identifiants de recettes ni historiques.
- Résumé court : nom, dimensions, format/profondeur, traitement lisible, intégrité du fichier ; détails de preuve en Lab.
- Replier les réglages inactifs après réussite, accessibles via « Créer une autre version » ; garder Finder, exports, variantes et inspection à portée.

**Acceptation :** tâche complète à 1024×768 et 1280×800 ; anciennes recettes rouvertes ; pan direct/Espace, wipe, 1:1 et raccourcis conservés. Une preuve ne promet jamais une fidélité certifiée. Responsable : frontend/UX.

### M18-06 · P2 · M — File compacte et reprise sûre

**Résultat :** destination, nombre d'images et paramètres effectifs se comprennent avant le lancement.

- Compacter les profils ; afficher le résumé près du CTA ; distinguer progression du lot et de l'image.
- Garder ordre canonique, sélection multiple, overrides et formats mixtes ; exposer clairement les exceptions par item.
- Tester un échec isolé, retry ciblé, pause/reprise après fermeture et conflit de destination.

**Acceptation :** aucun item déjà réussi retraité pendant une reprise ciblée ; nom/format/facteur annoncés conformes au fichier final ; test natif d'un lot représentatif. Une limite de 200 images n'est pas un objectif de performance sans mesure. Responsable : frontend/file, contrats inchangés.

### M18-07 · P2 · M–L — Retrouver les résultats et comprendre les modèles

Deux sous-lots livrables séparément :

- **Bibliothèque :** entrée « dossier de résultats », destinations connues dans les permissions accordées, vignette bornée, source/date/dimensions, action réouvrir ; détails Run/Batch/JSON en Lab. États absent, déplacé, corrompu et non vérifié distincts. Aucun traitement déclenché par consultation.
- **Modèles :** utilité et capacités d'abord ; Lanczos « Inclus, aucun téléchargement » ; distinguer poids présents/vérifiés, worker prêt et compatibilité avec l'image. Harmoniser la formulation réseau avec les téléchargements explicites existants.

**Acceptation :** parcours natifs sur vrais dossiers ; catalogue volumineux sans chargement intégral des masters ; aucun téléchargement/licence/suppression implicite ; moteur incompatible jamais annoncé prêt pour l'opération. Responsable : frontend, services de lecture existants.

## Jalon 2 — Qualifier la candidate Mac

### M18-08 · P1 avant diffusion · L — Une matrice native fermée

**Dépendances :** M18-02 à M18-07 pour les surfaces retenues. Les corrections produisent un nouveau paquet identifié ; ne pas tester G19 pour fermer la candidate.

| Axe | Cas minimaux |
| --- | --- |
| Entrées/sorties | PNG RGB, JPEG EXIF, PNG alpha, WebP, PNG16/TIFF16 admis, refus formats/profondeurs incompatibles |
| Résilience | Fichier corrompu, limites dépassées, destination indisponible, collision, Unicode, source/preuve modifiée ou déplacée |
| Parcours | Mono-image, audition, crop master, exports multiples, lot mixte, annulation, reprise après quit complet |
| Interface | Clavier sans souris, focus de modales/dialogues, annonces VoiceOver, clair/sombre, zoom 150–200 %, deux tailles de fenêtre |
| Installation | Compte neuf sans environnement de développement ; données conservées lors du retrait/remplacement de l'app |

**Acceptation :** chaque cas = passé/échoué/non testé avec preuve ; zéro défaut bloquant sur le périmètre annoncé ; chaque réserve restante exclue explicitement des claims. Mesurer mémoire/latence sur des tailles réalistes. Arm64, Intel et notarisation restent trois qualifications distinctes. Responsable : QA macOS ; VoiceOver et compte neuf nécessitent une session réelle adaptée.

**Statut 18 sept. 2026 :** partiel. Preuve : [M18-08](m18/M18-08.md), [natif](m18/M18-08-native.md). Natif : 8/16 bits, audition, crop, file, pause/reprise, retry d’échec, zoom 200 %, thème, deux tailles. VoiceOver, compte neuf, Intel, notarisation : non validés.

### M18-09 · P3 · M — Réduire la dette à partir des mesures

**Dépendance :** base stable. Extraire progressivement de `upscale.rs` les responsabilités image/crop, enveloppes et exécution derrière les mêmes contrats. Garder les tests du pont réels. Profiler démarrage, navigation, catalogue et comparaison avant de décider d'un découpage JS supplémentaire.

**Acceptation :** comportement inchangé, diff borné, tests contractuels verts ; éventuelle optimisation accompagnée d'une mesure avant/après. Le seuil de chunk ne doit pas simplement être relevé pour cacher l'avertissement. Responsable : architecture Rust/frontend.

## Jalon 3 — Améliorer la restauration sur des preuves

### M18-10 · P2 stratégique · XL — Décider sur un moteur conservateur

**Dépendance :** candidate stabilisée ; disponibilité réelle du matériel, des juges, des poids et licences requises. Réutiliser A05/R13-13/HY-09–10 ; ne pas créer une nouvelle campagne concurrente.

- Un candidat et un contrôle selon le préenregistrement ; comparaison à Lanczos, domaines séparés (photos, textes/chiffres, cils, logos, textures).
- Qualité par cellule et pire cas, revue humaine de fidélité ; cold/warm, p50/p95, mémoire et taux d'échec sur hôte déclaré.
- Résultat admissible : admission bornée, rejet étayé ou preuves insuffisantes. Aucun objectif de « gagner » imposé aux mesures.

**Acceptation :** décision archivée, licences et hashes séparés, capacités exactes ; nouveau slot seulement après admission. Mac et CUDA gardent leurs performances séparées. Responsable : moteur/protocole scientifique ; participation du propriétaire pour matériel ou revues nécessaires.

### M18-11 · P3 conditionnel · XL — Fermer les questions glyphes et deux passes

Réutiliser HY-14 et HY-25 : études figées, seeds, cellules et axes séparés, sans best-of-n. Les tests des scripts prouvent l'instrumentation, pas les résultats SeedVR2. Exécuter seulement quand les conditions matérielles et le périmètre d'expérience sont réunis.

**Acceptation :** mesures et revue nommée, décision « sans écart utile / pire / à revoir » pour ×2→×2 ; S6 fermé uniquement selon son protocole. Pas de collage spatial, slider 8×/16× ou Advisor automatique déduit d'une moyenne favorable. Une comparaison commerciale utilise l'import existant, avec sorties authentiques et corpus identique.

## Indicateurs de réussite à relever

Ce sont des cibles proposées pour piloter le travail, pas des valeurs déjà mesurées :

- **Technique :** gate complet vert sur la révision construite ; mêmes identités/capacités entre reçu, paquet et helper.
- **Fiabilité :** 100 % des cas obligatoires de la matrice native passés avant d'annoncer leur support ; aucun résultat réussi perdu/recalculé involontairement dans les scénarios de reprise.
- **Compréhension :** sur cinq sessions d'essai, au moins quatre utilisateurs terminent import → choix du profil → sortie → réouverture sans aide ; relever erreurs et temps avant de fixer un objectif de vitesse. Petit test formatif, pas une étude statistique de marché.
- **Performance :** temps froid/chaud, mémoire et échecs par taille/moteur/hôte ; objectifs définis après baseline.
- **Qualité :** décisions d'admission par domaine et garde-fous respectés ; aucune promesse globale fondée sur un seul score.

## Prochain travail concret

**Commencer par M18-01 et la reproduction M18-03, puis fabriquer la candidate M18-02.** Reprendre ensuite l'audition et la qualification des changements déjà codés. Ne pas lancer simultanément une refonte, un nouveau moteur et une hybridation.

Hors prochaine livraison : cloud, vidéo, nouvel éditeur à nœuds, multiplication des moteurs, port Linux complet, mélange génératif automatique. Les plans historiques conservent leurs contrats et leurs preuves ; cette page détermine désormais l'ordre produit proposé.
