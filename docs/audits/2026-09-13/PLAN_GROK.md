# Plan à transmettre à Grok — Raster Upscale, 13 septembre 2026

## Objectif

Fiabiliser l’application Mac existante, rendre son mode Simple compréhensible, puis améliorer la restauration d’images sur une base mesurée. Ne pas reconstruire l’app. Le [rapport d’audit](AUDIT.md) contient les sources de l’état de l’art, les captures et les preuves.

**Point de départ vérifié :** branche `codex/macos-local-workflow`, HEAD `862e1438f059fc15e7b93b1f681d35f98326813b`. L’arbre était propre avant l’ajout de cette documentation. Le paquet G19 présent dans `app/src-tauri/target/release/bundle/macos/Raster Upscale.app` est plus ancien que le frontend courant ; SHA-256 binaire `553ddb2a9fcc0d025d9020e78d43062e21ef19993cd3ddee7ca4f04801afb262`.

Ce plan actualise les priorités et les constats du handoff du 8 septembre. Les contrats existants et les preuves historiques restent valables dans leur périmètre. Ne pas reprendre automatiquement les anciens lots déjà livrés. La numérotation **R13** évite de réutiliser les identifiants A/G antérieurs.

## Règles de travail

- Commencer par `git status --short`, `git log -1`, `PRODUCT.md`, ce plan et le rapport. Préserver tout changement supplémentaire du propriétaire.
- Un lot cohérent à la fois ; vérifier le déclencheur réel avant de modifier. Les deux scripts de reproduction rouges constituent des preuves, pas des fixes prêts à intégrer tels quels.
- Conserver Tauri/React/Base UI/StyleX/Python, la CLI machine, les schémas historiques, les hashes et les garde-fous. Pas de nouvelle dépendance sans besoin concret.
- Garder les originaux, résultats et preuves ; aucun écrasement implicite. Oublier un raccourci ne supprime pas les fichiers.
- Aucun cloud, upload, achat, téléchargement de poids, acceptation de licence, publication ou nouvelle inférence neurale de grande taille implicite. Les lots recherche restent conditionnels.
- Utiliser Portly pour les serveurs persistants. Une prévisualisation temporaire doit être bornée et arrêtée à la fin. Les tests de navigateur ne prouvent pas le comportement du bundle Tauri.
- Les causes runtime, les nouveaux contrats d’identité/reprise, le pipeline numérique/couleur, les nouveaux moteurs et les protocoles scientifiques restent des travaux spécialisés. Les anciens lots A00–A09 ne deviennent pas automatiquement de petites tâches de UI. Si un correctif borné nécessite de changer ces contrats, remettre une reproduction et une proposition précise avant cette extension.

## Séquence de livraison

**Stabilisation :** R13-01 → R13-02 → R13-03 → R13-04 → R13-05.  
**Expérience :** R13-06 → R13-07 → R13-08 → R13-09 → R13-10 → R13-11.  
**Qualification :** R13-12.  
**Évolution après stabilisation :** R13-13 et R13-14, avec décisions et preuves adaptées.

### R13-01 — Débloquer le contrôle frontend · S

**Problème :** `npm --prefix app run check` s’arrête sur le formatage de `app/src/upscale/BatchQueuePane.tsx`. Les 200 tests et le build passent lorsqu’ils sont lancés séparément.

**Action :** formater uniquement le fichier signalé, vérifier le diff et relancer `npm --prefix app run check`. Ne pas réécrire le composant pour régler du formatage.

**Acceptation :** typegen, lint, formatage, tests et build passent au sein de la même commande. Aucun test additionnel nécessaire pour une modification purement de formatage.

### R13-02 — Une seule réponse machine en cas de préflight refusé · M

**Preuve :** `.venv/bin/python docs/audits/2026-09-13/repro_machine_contract.py` échoue : `exit=1; stdout_envelopes=2`.

**Fichiers :** `src/raster_upscale/cli_support.py`, `src/raster_upscale/cli_commands/batches.py`, tests CLI appropriés.

**Cause à respecter :** `typer.Exit` hérite de `RuntimeError` dans la version installée. Le `except RuntimeError` intercepte la sortie volontaire 2 de `handle_preflight` et écrit une deuxième enveloppe.

**Action :** préserver les sorties contrôlées ; garantir une seule sérialisation finale. Vérifier les autres points d’appel du helper pour identifier le même problème, sans refactor global opportuniste.

**Acceptation :** Lanczos + CUDA est refusé sans exécution ; un seul objet JSON parseable sur stdout ; `error.code=preflight.failed` et exit 2 ; les checks expliquent le device/dtype refusé ; ni sortie image ni preuve de réussite. Succès, dry-run, erreur de configuration ordinaire et interruption conservent leurs contrats. Test en sous-processus requis.

### R13-03 — Lire le statut avant le résultat typé en Rust · M

**Preuve :** `.venv/bin/python docs/audits/2026-09-13/repro_rust_envelope.py` échoue avec `missing field batch_id`. Les structures sont extraites de HEAD.

**Fichiers :** `app/src-tauri/src/upscale.rs` (`MachineEnvelope`, `parse_machine_envelope`, mono-image, file, autres consommateurs concernés), tests Rust du pont.

**Action :** distinguer l’enveloppe commune et les résultats de réussite/échec. Une réponse `failed` peut contenir un plan de préflight, pas un `BatchRunResult`. Garder `batch_id` obligatoire pour une réussite ; garder les contrôles de chemins, formats, hashes et cardinalités.

**Acceptation :** cas `failed` avec plan, avec `result=null`, interruption retryable, `partial`, réussite complète et réussite malformée couverts. L’UI reçoit la cause exploitable au lieu de « JSON invalide ». Un JSON réellement invalide reste refusé. Rejouer un vrai préflight refusé à travers le contrôleur après R13-02.

### R13-04 — Admission source/format avant sondes GPU · S–M

**Preuve :** test Rust native16 rouge dans le bac à sable ; vert hors bac à sable. La source 16 bits est refusée après `probe_mflux_runtime` dans `build_single_upscale_execution`.

**Action :** ordonner les validations déterministes avant les sondes de runtime. Séparer le test de refus SeedVR2 16 bits du test d’exécution Lanczos 16 bits.

**Acceptation :** même refus de capacité avec ou sans GPU et sans chargement de poids ; erreurs de formats 16 bits cohérentes ; un vrai Lanczos uint16 reste couvert séparément. Aucun skip ajouté pour masquer le défaut.

### R13-05 — Paquet cohérent et capacités du helper réellement lancé · L

**Preuve :** `repro_bundle.py` réussit 8/16 bits avec le cœur actuel ; G19 réussit 8 bits mais refuse 16 bits comme encore bloqué par S5.

**Fichiers :** `scripts/macos/runtime.spec`, `build-sidecar.sh`, `build-app.sh`, `inspect-local-bundle.sh`, version/capacités du cœur, pont Rust, reçus de release.

**Action :** isoler pourquoi le helper final ne contient pas le chemin actuel. Enregistrer séparément identité du frontend, identité du helper et capacités effectives dans un manifeste de build immuable. Ne pas déduire sa révision de la branche où le `.app` est lancé. Construire un **nouveau** paquet, conserver G19 comme preuve historique.

**Acceptation :** helper final lancé hors dépôt, sans emprunter `.venv` ; smokes synthétiques 8 bits et PNG/TIFF16 avec dimensions, dtype et source inchangée ; contrôles des refus JPEG/WebP16. Handshake/capacités et diagnostic identifient le même helper. Puis source TIFF 160×120 → 320×240 uint16 réellement créée par clic dans le nouveau `.app`, résultat rouvert après quit complet. La signature ad hoc reste déclarée telle quelle. Aucun lancement de publication.

Si la capacité n’est pas encore disponible, l’UI doit la refuser explicitement avant lancement. Ce refus ne ferme pas l’objectif de livraison native16.

### R13-06 — Audition compréhensible et annulable · M

**Base visuelle :** captures 01/02, étape 3 du rapport. Aucun deadlock n’est prouvé ; commencer par une reproduction contrôlée sur une image synthétique.

**Fichiers :** `app/src/upscale/AuditionDialog.tsx`, `useAudition.ts`, `format.ts`, styles, runner/progress uniquement si les événements manquent.

**Action :** conserver source/ROI pendant l’attente ; montrer le traitement actif, « 1 sur 2 », phase et temps écoulé. Progression inconnue = indicateur indéterminé, pas un pourcentage inventé. Afficher un état d’attente prolongée sans déclarer automatiquement le moteur mort. Réutiliser les événements existants et l’affichage de durée du stage mono-image.

**Acceptation :** test deux traitements Lanczos ; candidats en cache ; échec partiel ; annulation pendant préparation et exécution ; erreur d’annulation récupérable ; retour de focus ; absence d’application d’un résultat tardif à une autre source. Les mesures de latence sont relevées, pas promises sans baseline.

### R13-07 — Résultat Simple centré sur le fichier et l’image · M

**Base visuelle :** capture 08, étape 4. Vérifier la même surface sur le code courant avant retouche.

**Action :** résumé court avec nom, dimensions, format/profondeur, moteur lisible et vérification. Ranger `runtime`, dtype, statuts machine et IDs dans les détails Lab. Replier les réglages désactivés après réussite ; les rouvrir avec « Créer une autre version ». Alléger les aides permanentes du comparateur sans supprimer les raccourcis.

**Acceptation :** résultat compréhensible à 1280×800 et 1024×768 ; accès Finder, nouvelle version et exports existants visible ; Wipe, maintien original, 1:1, pan direct et Espace+glisser conservés ; « Fichier vérifié » explique l’intégrité, sans promettre une qualité ou une fidélité certifiée.

### R13-08 — Unifier les profils sans modifier les recettes · S

**Fichiers :** `presets.ts`, `useAudition.ts`, `FirstRunGuide.tsx`, libellés des résumés et tests concernés.

**Action :** vocabulaire cohérent entre formulaire, audition, résultat et guide. Proposition : « Fidèle », « Netteté douce », « Créatif IA », « Texte / illustration » avec effet expliqué. Faire ressortir que trois choix s’appuient sur Lanczos, et que Texte n’ajoute pas une restauration OCR.

**Acceptation :** anciens identifiants de profil, moteurs, intentions et domaines inchangés ; recettes et historiques se rouvrent ; les libellés affichés ne servent pas d’identité ; le mode créatif est explicite avant lancement ; aucun réglage automatique silencieux.

### R13-09 — File compacte et destination compréhensible · M

**Base visuelle :** capture 05. **Fichiers :** `BatchQueueScreen`, `BatchQueuePane`, `BatchQueueSidebar`, styles et tests de parcours existants.

**Action :** état vide court ; profils plus compacts ; progression du lot et de l’item distinguées ; résumé facteur/format/destination au voisinage de l’action principale. Conserver sélection, ordre, overrides disponibles et rejets individuels.

**Acceptation :** destination et action accessibles dans les fenêtres cibles ; plusieurs formats et facteurs expliqués par item ; ne pas confondre filtre visuel et ordre d’exécution ; test erreur partielle + retry ciblé + pause/reprise sans retraiter un item réussi. Ne pas réimplémenter le moteur par item absent du périmètre.

### R13-10 — Bibliothèque orientée résultats · M–L

**Base visuelle :** capture 06 sur fixtures ; confirmer le parcours natif. **Fichiers :** `app/src/evidence/EvidenceLibraryScreen.tsx`, `libraryView.ts`, composants de détail et réouverture, styles.

**Action :** en Simple, mettre source/résultat, vignette, date, dimensions et réouverture au premier plan. Déplacer Run/Batch/Job, schéma et JSON dans les détails Lab. Réutiliser les lectures validées et les aperçus bornés, sans créer un contrat concurrent d’identité.

**Acceptation :** source et résultat retrouvés sans comprendre les fichiers JSON ; lecture seule sans relance de traitement ; résultats absents/corrompus/relocalisés distincts ; noms longs consultables ; recherche/filtres sans débordement ; pas de chargement pleine résolution de tout le catalogue. Une vue sur fixtures ne ferme pas la validation native.

### R13-11 — Modèles orientés capacités et actions · M

**Base visuelle :** capture 09 native. **Fichiers :** `app/src/models/*`, `screenCopy.ts`, données du catalogue, contrats inchangés sauf décision explicite.

**Action :** « Inclus, aucun téléchargement » pour Lanczos ; distinguer poids présents, poids vérifiés, worker installé et capacité compatible. Mettre téléchargement/taille/manquant devant les métadonnées. Remplacer le « aucun réseau » global contradictoire par une formulation exacte : images locales, téléchargement des modèles sur demande.

**Acceptation :** moteur sans asset, poids absents, poids corrompus, licence non acceptée, worker absent et capacité 16 bits non disponible affichés distinctement ; actions réseau et suppressions gardent leurs confirmations ; aucun moteur déclaré utilisable uniquement parce que ses fichiers existent.

### R13-12 — Qualification native et accessibilité avant diffusion · M–L

**Dépendances :** R13-01 à R13-11 pour les surfaces modifiées. Réutiliser les runbooks G19/G20/G25, sans fermer leurs réserves par un test navigateur.

**Matrice :** PNG RGB, JPEG orienté EXIF, PNG alpha, WebP, TIFF16/PNG16 admis, fichier corrompu, fichier > limites, nom accentué/Unicode, collisions de sortie, destination devenue indisponible, preuve déplacée ou altérée, annulation, reprise après fermeture complète.

**QA :** clavier sans souris, focus entrée/sortie de modales et dialogues natifs, VoiceOver sur états et erreurs, zoom 150–200 %, clair/sombre, fenêtres 1024×768 et 1280×800. Vérifier les raccourcis en contexte de champ texte et dans le comparateur.

**Acceptation :** reçu qui distingue chaque cas « passé », « échoué », « non testé ». Gate local complet vert dans un environnement documenté ; aucune assertion retirée ni liste de skips élargie pour y parvenir. Identité du paquet et preuves de fichiers produites. Installation sur compte neuf, Intel et notarisation restent séparées tant qu’elles ne sont pas réellement testées.

### R13-13 — Admettre un moteur conservateur et mesurer les performances · L, spécialisé

**Après stabilisation.** Réutiliser le protocole R4 et le gate d’admission existants. Candidats de recherche : Real-PLKSR/Spandrel et contrôle Real-ESRGAN ; choisir un candidat sur preuves, pas sur sa popularité. Ne pas installer ou intégrer plusieurs moteurs par défaut.

**Corpus proposé :** textes/chiffres fins, logos/aplats, photos compressées, grain, visages, textures répétées et transparence ; synthétique et réel séparés. Comparer à Lanczos et à la lane créative existante, sans mélanger leurs intentions.

**Acceptation :** code/poids/licences/hashes qualifiés séparément ; rendu à dimensions identiques ; cold/warm, p50/p95, temps par MP, mémoire maximale et échecs ; résultats par domaine et pire cas ; vérification humaine aveugle pour fidélité. L’échantillon et le protocole doivent suffire au claim visé. Une amélioration moyenne ne suffit pas à admettre le mode Texte. Pas d’auto-advisor tant que ses conseils ne sont pas calibrés.

### R13-14 — Inspection fiable des grandes sorties · L, spécialisé

Le code actuel dit déjà « 1 pixel aperçu » lorsque la copie est réduite à 3 072 px : préserver cette honnêteté.

**Action proposée :** ouvrir à la demande un crop du master à pleine résolution, avec zoom/pan synchronisés et cache borné ; expliciter espace couleur, profondeur de l’aperçu et du master. Réutiliser ROI et cache existants avant d’ajouter une nouvelle architecture.

**Acceptation :** un motif haute fréquence connu est réellement inspecté sans réduction à 100 % du master ; coordonnées et extraction exactes ; mémoire bornée ; alpha/couleur cohérents ; différences RVB écran toujours présentées comme un outil visuel, jamais un score de qualité. Valider les contrats numériques avant de coder l’extension.

Après R13-13/R13-14, la spécialisation cils / texte / hybride (intermédiaire
fidèle visible, ROI d’audition, corpus, PiSA, composite recherche, craft local
HY-I) est dans
[`docs/ROADMAP_HYBRID_DETAIL_2026-09-15.md`](../../ROADMAP_HYBRID_DETAIL_2026-09-15.md).
Ce n’est pas la file R13. Ne pas l’exécuter à la place de R13-01.

## Vérifications de départ à ne pas surinterpréter

- 200 tests frontend et build passent séparément ; `check` complet est rouge au formatage.
- 76 tests Python ciblés passent ; aucune couverture globale recalculée pendant l’audit.
- Rust complet : 73 passent / 1 échec dans le bac à sable ; ce test isolé passe hors bac à sable.
- Le helper G19 refuse 16 bits ; le cœur actuel le produit sur la fixture.
- Les défauts des enveloppes CLI et Rust ont chacun une reproduction rouge indépendante.
- Aucun benchmark Topaz/Krea/Magnific, aucune performance GPU et aucun audit VoiceOver réalisés ici.

## Format de remise par lot

```text
Lot : R13-xx
Source : branche, commit et état du diff initial
Comportement : déclencheur avant → comportement après
Fichiers : liste courte
Preuves : commande de reproduction avant/après, tests pertinents, capture si UI
Paquet : identité exacte si un bundle est concerné
Limites : ce qui reste non testé et pourquoi
Contrats : préservés, ou décision d’architecture explicite
Suite : prochain lot réellement prêt
```

## Prompt prêt à coller

```text
Travaille dans /Volumes/Dev/Code/ChatGPT-Upscale_Lab.
Lis docs/audits/2026-09-13/PLAN_GROK.md et AUDIT.md dans le même dossier,
puis PRODUCT.md et les contrats utiles. Vérifie l’état Git réel et préserve
les modifications locales. Ce plan actualise les priorités du 8 septembre ;
ne recommence pas les anciens lots déjà livrés.

L’objectif est de fiabiliser l’app existante et de simplifier son mode Simple.
Commence par R13-01, puis R13-02 et R13-03 : le préflight écrit deux JSON,
et Rust décode des champs de réussite avant de lire le statut d’échec.
Les scripts de reproduction sont dans le dossier de l’audit.
Continue R13-04 et R13-05 : le refus 16 bits dépend de Metal et le helper
du paquet G19 refuse encore une capacité que le cœur actuel sait exécuter.

Un lot cohérent à la fois, avec reproduction et validation du comportement
réel. Préserve les validations strictes des réussites, les preuves, les
originaux, les anciennes recettes, les schémas et les gestes de comparaison.
Ne remplace pas une erreur précise par un succès ni par des champs optionnels.
Un test du dépôt ne prouve pas le contenu d’un .app.

Après stabilisation, suis les lots UI R13-06 à R13-11 puis la qualification
R13-12. R13-13/R13-14 sont des travaux spécialisés conditionnels : n’installe
pas de poids et n’invente pas un nouveau contrat ou un claim de qualité.
Pas de refonte globale, nouvelles dépendances gratuites, upload, cloud,
publication, achat, ni benchmark neural massif implicite.

Remets un bilan par lot : fichiers, preuve avant/après, tests réellement
exécutés, identité du bundle si concerné, limites et prochain lot prêt.
```
