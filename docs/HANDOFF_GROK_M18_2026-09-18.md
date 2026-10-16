# Handoff Grok — exécution guidée de M18

> **Historique depuis le 16 octobre 2026.** L'ordre des travaux est fixé uniquement
> par [ROADMAP.md](../ROADMAP.md). Les procédures techniques M18 restent valables.

**Complément du 25 septembre :** la recherche sur les détails créatifs suit la
[roadmap CD](ROADMAP_CREATIVE_DETAIL_2026-09-25.md), avec répartition Grok/Sol/Astra
et efforts explicites. CD-02 (inventaire) est prêt pour Grok ; les autres lots Grok
attendent leurs contrats. M18 garde l'ordre produit ci-dessous. Les résultats
synthétiques du premier prototype latent ne ferment pas la piste cils/peau réels.

Date : 18 septembre 2026. Mandat : améliorer l'application Mac existante selon la [roadmap M18](ROADMAP_APP_2026-09-18.md), en commençant par sa fiabilité et sa livraison. Le [bilan](BILAN_APP_2026-09-18.md) sépare les faits vérifiés des risques à reproduire.

**Ce document est le plan d'exécution courant.** Les anciens prompts G00/G01 et R13 conservés dans `HANDOFF_GROK.md` sont historiques. Ne pas les exécuter à la place de M18. Tu dois implémenter et vérifier les lots disponibles, pas seulement reformuler cette feuille. Un lot bloqué laisse la place à un lot indépendant ; il ne devient jamais artificiellement « terminé ».

## 1. Résultat attendu et limites du mandat

Livrer une candidate macOS locale dont le frontend, le helper Python et les capacités correspondent aux sources testées ; simplifier les parcours existants et conserver une preuve précise des vérifications.

Tu peux corriger les défauts bornés, ajouter les tests de comportement nécessaires, exécuter les contrôles locaux, construire le paquet avec les scripts existants et réaliser sa QA. Tu ne dois pas réécrire l'architecture, modifier un contrat scientifique, ajouter un moteur ou un nouveau protocole de fichiers pour débloquer une retouche UI.

Conserver Tauri/React/Base UI/StyleX/Python, les originaux, les livrables, les preuves, les licences et les hashes. Aucun écrasement implicite. Aucun cloud, publication, achat, téléchargement de poids, acceptation de licence, nouvelle campagne neurale ou création de CI GitHub dans ce mandat. La signature ad hoc du build local n'est pas une notarisation.

Pas de nouveau framework, migration de state manager, modification des schémas historiques, élargissement des skips ou suppression de vérifications. Un cas difficile doit produire une reproduction exploitable et une limite explicite, pas un fallback silencieux.

## 2. Lire peu, mais dans le bon ordre

1. Ce document et l'état Git réel.
2. `PRODUCT.md`, puis le bilan M18 et la table de rapprochement R13/HY de la roadmap.
3. Les fichiers du lot en cours, ses tests et son contrat seulement.
4. `app/README.md` et les scripts macOS avant le build.

Le code et les preuves datées déterminent les faits. M18 détermine les priorités. Les anciens plans conservent les contraintes et les décisions historiques. Ne pas éditer à la main le bloc généré de `STATUS.md` ; ne pas forcer M18 dans l'ancien générateur de statuts Terra/Luna.

## 3. État de départ à ne pas réinventer

| Élément | Relevé du 18 septembre |
| --- | --- |
| Dépôt | `/Volumes/Dev/Code/ChatGPT-Upscale_Lab` |
| Branche | `codex/macos-local-workflow` |
| HEAD | `574b2a05c4601eb1d9cb8b0e0dcb57a27f280203` |
| Arbre | Non propre avant la revue : recherche HY-14/HY-25 et documentation ; nouveaux fichiers M18 ensuite |
| Tests isolés | 229 frontend, 97 Rust, 96 Python ciblés passent |
| Gate global | Ruff B905 dans `planning/preflight.py` ; arrêt avant les étapes suivantes |
| Gate frontend | Lint `react(set-state-in-effect)` dans `useMasterCrops.ts` |
| Format frontend | `useNamedComparisonRois.ts` et `tests/master-crop.test.ts` signalés |
| Build frontend | Passe ; chunk d'entrée 508,11 kB, avertissement à mesurer |
| Paquet présent | G19, exécutable SHA-256 `553ddb2a9fcc0d025d9020e78d43062e21ef19993cd3ddee7ca4f04801afb262` |
| Test cœur/helper | 8 bits passe des deux côtés ; uint16 passe dans le cœur, refusé par G19 |

Ces chiffres sont une baseline datée, pas un résultat que tu peux recopier comme celui de ton intervention. Si HEAD a changé, comparer le diff pertinent avant de modifier.

Déjà corrigés dans le code testé : double JSON Python, parseur Rust exigeant `batch_id` sur un échec, admission 16 bits dépendant du GPU, identité/ordre des items, formats mixtes et transport des overlays. Déjà construits : nouveaux libellés, intermédiaire fidèle, détails Lab, crop master. **Ne pas les recréer à partir des captures de G19.**

### Préserver l'arbre local

Commencer par :

```sh
git status --short
git log -1 --format='%H %s'
git diff --stat
```

Conserver dans le dossier de remise un état initial des fichiers modifiés/non suivis. Les travaux locaux à protéger incluent `campaigns/hy25-seedvr2-2x2-vs-4x-v1.yaml`, `campaign/hy14_s6.py`, `campaign/hy25_seedvr2.py`, leurs tests, `hallucination/chart.py`, `campaign/runner.py`, le script d'évaluation des glyphes et les documents HY associés. Les chemins sous `campaign/` sont dans `src/raster_upscale/`.

Pas de `git reset`, `git clean`, stash global, `git add .` ni mise à jour de dépendances opportuniste. `node_modules/` non suivi n'est pas une invitation à le supprimer. Travailler dans cet arbre conserve les travaux requis ; une copie isolée doit inclure explicitement les changements locaux utiles. Un clone de HEAD seul ne représente pas cette baseline.

## 4. Ordre de réalisation

| Étape | Lot | Sortie nécessaire avant la suite |
| --- | --- | --- |
| 1 | M18-01a | Ruff et formatage corrigés, diff borné |
| 2 | M18-03 + M18-01b | Cycle de crop protégé, comportement testé, lint frontend vert |
| 3 | Fermeture M18-01 | Gate complet réellement terminé avec succès |
| 4 | M18-02 | Candidate construite, identifiée et premier aller-retour natif 8/16 bits |
| 5 | M18-04 | Audition compréhensible et réponses tardives maîtrisées |
| 6 | M18-05, puis M18-06 | Résultat et file simplifiés sans régression |
| 7 | M18-07a, puis M18-07b | Bibliothèque et modèles, deux remises distinctes |
| 8 | M18-08 | Nouveau build intégrant ces modifications et matrice de QA |

M18-09 (extractions architecturales) n'est pas un raccourci pour réaliser les lots UI. M18-10/11 sont conditionnels et exclus de la file immédiatement exécutable : aucune expérience neurale à lancer pour remplir un temps d'attente.

## 5. M18-01a — Corrections simples, décisions explicites

### Ruff : `zip(..., strict=True)` est la correction attendue sur le code observé

Fichier : `src/raster_upscale/planning/preflight.py`, fonction qui construit `planned_items` puis appelle `_gain_map_check`.

Pourquoi : la boucle parcourt chaque élément de `inputs`, ajoute exactement un plan par entrée et lève une erreur si la construction échoue. Il n'y a pas de filtrage volontaire à ce stade. Les deux séquences ont donc même longueur et même ordre. Une discordance est une erreur interne à révéler, pas une raison de tronquer la vérification de gain map.

Relire cette boucle à la reprise ; si elle est inchangée, ajouter `strict=True`. Ne pas renommer les items, retrier les listes ou modifier les empreintes. Si un nouveau filtrage existe, arrêter ce correctif précis et documenter l'association attendue avant de choisir une autre solution.

Tests ciblés : `tests/test_preflight.py`, `tests/test_delivery_gainmap.py` et les tests batch concernés. Un nouveau test qui vérifie seulement la présence textuelle de `strict=True` n'est pas utile.

### Formatage : limiter le diff

```sh
app/node_modules/.bin/oxfmt --write app/src/upscale/useNamedComparisonRois.ts app/tests/master-crop.test.ts
```

Ne pas lancer `npm run format` sur tout le dépôt. Une fois le hook modifié, formater aussi les seuls fichiers touchés par ce lot. Ne pas désactiver une règle pour conserver l'ancien code.

## 6. M18-03 — La partie délicate : cycle de vie du crop

### 6.1 Ce que fait réellement le code

Lire ensemble :

- `app/src/upscale/useMasterCrops.ts` : état et requête asynchrone ;
- `masterCrop.ts` : géométrie, association source/crop, conversion des variantes ;
- `MasterCropControl.tsx` : bouton désactivé pendant l'extraction ;
- `VariantComparisonDialog.tsx` : décide entre variantes originales et crops, puis force le zoom 1:1 ;
- `io.ts` : `prepareMasterCrops` appelle `prepare_master_crops` ;
- `app/src-tauri/src/upscale.rs` : bornes, cache et extraction du master.

Le hook actuel remet l'état à `idle` dans un effet sur les chemins, mais une promesse déjà lancée conserve ses anciennes variantes et publie ensuite `ready` ou `failed` sans contrôle de validité. Le reset d'état ne révoque pas la promesse. `applyMasterCrops` vérifie les sources de la requête capturée ; il ne sait pas si cette requête correspond encore à la vue active.

**C'est un risque de lecture à reproduire, pas un bug natif déjà démontré.** Le bouton de retour à l'aperçu est désactivé pendant `preparing` dans l'UI actuelle. Tester `restore()` pendant une promesse est un test du contrat du hook ; ne pas prétendre avoir reproduit ce clic dans l'app. Déterminer séparément quels changements de variantes/fermetures sont accessibles.

### 6.2 Scénario de référence

```text
t0 : vue A, lancement de la requête 1
t1 : changement de contexte vers B, ou invalidation explicite
t2 : requête 1 se termine avec succès ou erreur
attendu : aucun résultat de 1 ne modifie B

t0 : requête 1, puis requête 2 autorisée par le contrôleur
t1 : 2 termine ; afficher 2
t2 : 1 termine ; conserver 2
```

Un simple `isMounted` ne suffit pas : A et B peuvent appartenir au même composant monté. Comparer seulement les chemins ne suffit pas non plus pour A → B → A, ni pour deux crops du même master à des centres différents.

### 6.3 Invariants obligatoires avant de choisir l'implémentation

1. **Contexte :** l'état appartient à une session de comparaison identifiée et à des masters identifiés. Utiliser les champs déjà disponibles (ordre, run, chemin, hash lorsqu'il existe) ; ne pas créer un hash fictif. La génération de l'URL d'aperçu ne doit pas à elle seule faire changer le master.
2. **Requête :** chaque `inspect` reçoit un identifiant monotone ou unique. La dernière requête autorisée est la seule qui peut publier.
3. **Invalidation :** retour à l'aperçu, changement de contexte et fermeture révoquent les publications en cours. Revenir ensuite au contexte A ne réactive pas les anciennes requêtes de A.
4. **Succès et erreurs :** appliquer le même contrôle avant `ready`, `failed` et tout nettoyage final. Un ancien `finally` ne doit pas remettre à zéro le traitement nouveau.
5. **Rendu :** dès que le contexte change, aucun état `ready` de l'ancien contexte ne peut être utilisé par `viewingVariants`, même pendant l'intervalle avant un effet de nettoyage.
6. **Transport :** ignorer une réponse obsolète n'est pas annuler l'extraction Rust. Ne pas annoncer une annulation backend et ne pas inventer un `AbortSignal` que `invoke` ne consomme pas.
7. **Intégrité :** garder `applyMasterCrops` et les contrôles Rust. Le crop reste un aperçu écran dérivé du master ; ne jamais le réenregistrer comme nouvelle preuve de traitement.

### 6.4 Stratégie d'implémentation conseillée

Écrire d'abord une petite gestion de requêtes testable, utilisée réellement par le hook : identité de contexte, génération active, invalidation et droit de publier. Elle ne connaît ni React, ni les pixels, ni le système de fichiers. Éviter une nouvelle abstraction partagée avec toute l'app.

Pseudo-code de comportement, **pas du code à copier tel quel** :

```text
inspect(requête, contexte courant):
    invalider la requête précédente
    capturer un ticket nouveau et un snapshot des variantes
    publier preparing pour ce contexte
    attendre prepareMasterCrops(snapshot)
    si ticket obsolète : ignorer
    valider et assembler les crops avec le snapshot
    si ticket toujours courant : publier ready
    en cas d'erreur, publier failed seulement si ticket courant

restore / contexte quitté / fermeture:
    invalider le ticket avant toute mise à jour visible
    afficher idle pour le contexte courant
```

Pour le branchement React, choisir **une** frontière de session explicite. Une petite frontière montée avec une clé stable de contexte peut réinitialiser le hook et ses requêtes ; sinon, conserver l'identité du contexte avec l'état et filtrer le rendu incompatible. Dans cette seconde option, le changement de contexte doit aussi révoquer les tickets : filtrer l'affichage sans invalider ne règle pas A → B → A. Écrire le choix retenu en quelques lignes avant le diff.

Ne pas ajouter une clé à toute l'application. Si une clé est utilisée autour du comparateur, vérifier la préservation des ROI nommées, le retour de focus, les portails et le zoom au sein d'une même session. Ne pas modifier les refs pendant le rendu pour bricoler le contrôle : les changements de cycle de vie et événements doivent rester explicites. Un cleanup doit tolérer setup/cleanup/setup en StrictMode.

Le but est de retirer le reset d'état synchrone non nécessaire dans l'effet, **et** de gérer le cycle correctement. Décaler ce reset dans `setTimeout`/`queueMicrotask`, ajouter un commentaire d'exemption lint ou supprimer uniquement l'effet ne résout pas le problème.

### 6.5 Tests précis

Les tests Vitest actuels utilisent `environment: node` et incluent `tests/**/*.test.ts`. Il n'y a pas de renderer de hooks déclaré : ne pas écrire un test `renderHook` inexécutable, ni simuler les fonctions internes de React.

Tester avec des promesses contrôlées et le gestionnaire réellement importé par le code de production. Injecter uniquement le transport et l'observation des publications si nécessaire. Ne pas créer une copie de l'algorithme exclusivement pour les tests.

| Cas | Publication attendue |
| --- | --- |
| Succès courant | `preparing` puis `ready`, crops correspondant aux sources |
| Erreur courante | `preparing` puis `failed`, erreur exploitable |
| A en attente, contexte B | A résolu/rejeté ne publie rien dans B |
| A → B → A | Le premier A reste révoqué |
| 1 puis 2, 2 termine avant 1 | L'état final reste celui de 2 |
| Invalidation explicite avant résolution | Reste sur l'aperçu, pas de retour tardif au crop |
| Fermeture/réouverture | Ancienne requête sans effet sur la nouvelle session |
| Même master, simple rerender | Pas de reset ni nouvelle extraction intempestive |
| Source manquante/dupliquée dans le retour | Refus existant conservé |

Compléter par un test du branchement React dans le navigateur avec transport Tauri simulé retardé, ou un renderer déjà disponible et correctement configuré. Si les outils navigateur restent indisponibles, consigner la réserve ; les seuls tests du gestionnaire ne ferment pas le cycle React. La qualification finale exige le parcours dans le paquet réel.

Ne modifier Rust que si la reproduction montre un défaut distinct dans l'extraction. Les bornes de crop actuelles sont 32–1024 pixels, réduites si le master est plus petit ; ne pas les augmenter pour faciliter un test.

## 7. Fermer M18-01 — validation complète

Après les contrôles ciblés utiles :

```sh
npm --prefix app run check
bash scripts/check-local.sh
git diff --check
```

Lancer les étapes séquentiellement, consigner chaque code de sortie et ne pas annoncer « tout passe » après l'arrêt d'une commande. `check-local.sh` inclut le typage Python, les générateurs, le frontend, Rust, les tests Python et le seuil de couverture : les réussites isolées de la baseline ne le remplacent pas.

En cas d'erreur suivante, distinguer : vraie régression, environnement manquant, outil refusé. Corriger un défaut borné dans le mandat ; conserver une reproduction lorsqu'il touche identité, précision numérique, protocole IPC ou sécurité de fichiers. Ne pas faire tourner toute la suite à chaque correction de libellé ; la rejouer à la fin d'un ensemble cohérent.

Les serveurs persistants passent par Portly. Commencer par `portly status`, lire son aide pour les commandes disponibles, réutiliser les projets pertinents. Les tests E2E existants démarrent Vite via `webServer` : leur exécution doit respecter ce workflow, sans serveur oublié en arrière-plan. Portly était en erreur `kLSNoExecutableErr` pendant la revue ; réévaluer l'état, ne pas considérer cette panne comme permanente. Si indisponible, poursuivre les contrôles bornés autorisés et conserver le blocage des parcours qui en dépendent.

## 8. M18-02 — La partie délicate : le paquet réellement livré

### 8.1 Trois objets, trois preuves

| Objet | Ce qu'une réussite prouve | Ce qu'elle ne prouve pas |
| --- | --- | --- |
| Sources + `.venv` | Le cœur courant passe les tests sur cette machine | Le helper embarqué contient ce cœur |
| Helper PyInstaller | Le runtime gelé réalise les cas testés | Le frontend Tauri le lance correctement |
| `.app` final | Le parcours natif marche avec son helper identifié | Installation neuve, autre architecture ou notarisation |

Un numéro `0.5.0` commun n'identifie pas une révision. Un build frontend réussi ne reconstruit pas le helper. Un lancement depuis le dépôt ne prouve pas l'autonomie.

### 8.2 Préparation et build

Lire `scripts/macos/build-app.sh`, `build-sidecar.sh`, `runtime.spec`, `smoke-helper-delivery.py` et `app/src-tauri/tauri.sidecar.conf.json` avant de changer quoi que ce soit.

1. Vérifier le gate et l'absence de traitement utilisateur actif dans l'app à remplacer. Préserver G19 : le script dispose déjà d'une sauvegarde conditionnelle à son hash. Vérifier qu'elle existe effectivement après le build.
2. Identifier architecture, Python de build, PyInstaller et dépendances verrouillées. Le script attend PyInstaller 6.22.2 à cette révision ; ne pas remplacer par « latest ».
3. Capturer HEAD, état dirty, diff et inventaire/hashes des sources non suivies utiles. Ne pas committer les travaux du propriétaire en bloc pour obtenir artificiellement un arbre propre.
4. Exécuter **une seule entrée de build** : `npm --prefix app run tauri:build`. Elle appelle déjà `build-sidecar.sh` ; ne pas lancer deux builds simultanés ni reconstruire le helper deux fois sans raison.
5. Conserver les logs et les reçus nécessaires hors des répertoires temporaires nettoyés par les scripts. Ne pas modifier le paquet final après signature pour y déposer tes notes.

Si le build échoue, localiser la première phase en erreur : dépendance/version, gel PyInstaller, smoke helper, empaquetage Tauri, signature, handshake. Ne pas augmenter le timeout du handshake ni autoriser un fallback vers le Python du dépôt pour verdir le résultat.

### 8.3 Piège des hashes et de la signature finale

**Point de vigilance identifié par lecture lors de ce handoff, non reproduit par un nouveau build.** Le script courant calcule `APP_SHA`, écrit `raster-bundle-identity.json`, puis signe encore l'app. Une signature peut modifier l'exécutable et ses ressources scellées. Il faut donc recalculer les hashes après la toute dernière signature et vérifier ce que les champs du manifeste prétendent identifier.

Ne pas résoudre un écart en réécrivant indéfiniment le hash final de l'exécutable à l'intérieur du bundle puis en resignant : la signature couvre les ressources et peut créer une référence circulaire.

Si l'écart est observé, correction bornée attendue :

- Les identités internes décrivent les sources, versions et capacités ; les hashes calculés avant signature portent une sémantique explicite. Le champ existant `helper_sha256_before_app_sign` est déjà nommé dans ce sens.
- Après la dernière signature et sa vérification, écrire **un reçu externe au `.app`** avec les hashes finaux du frontend et du helper, les identités internes lues et les résultats de validation.
- Ne plus modifier le paquet après cette mesure. Vérifier les consommateurs avant de changer la signification ou le nom d'un champ existant ; si un contrat externe en dépend, remettre une proposition plutôt que le casser silencieusement.

Le reçu externe final fait foi pour les octets qualifiés. Ne pas appeler « hash final » un hash antérieur à une nouvelle signature.

### 8.4 Autonomie : qui a le droit d'utiliser `.venv` ?

Le harnais de test peut utiliser Python/Pillow/NumPy du dépôt pour produire une mire et relire les pixels. **Le processus helper testé** doit être lancé par son chemin absolu, avec son propre runtime, depuis un répertoire hors dépôt, sans `PYTHONPATH`/`PYTHONHOME`/`VIRTUAL_ENV` hérités utiles ni résolution d'un Python de développement.

Le script de smoke existant nettoie l'environnement et déplace le helper ; réutiliser ce mécanisme. Ne pas renommer ou supprimer le `.venv` réel de l'utilisateur. Conserver les preuves du helper final testé, pas uniquement d'une copie intermédiaire avant signature.

### 8.5 Matrice minimale de fabrication

| Cas | Attendu |
| --- | --- |
| RGB 8 bits, Lanczos ×2 | Succès, nom/dimensions et preuve conformes |
| PNG16 et TIFF16 admissibles, Lanczos mono-image | Sortie réellement `uint16`, dimensions exactes, original inchangé |
| JPEG/WebP demandés en 16 bits | Refus structuré avant création de faux livrable |
| SeedVR2 avec source native16 non admise | Refus de capacité avant sonde GPU/chargement des poids |
| Démarrage du helper par Rust | Handshake conforme, sans réparation ni retry masquant un échec |
| Quit/relaunch du `.app` | Résultat précédent rouvert et vérifié |

Ne pas étendre le support à un batch multi-image native16 : le préflight observé admet une seule image Lanczos PNG/TIFF provenant d'une source 16 bits. `dtype=uint8` dans le chemin de commande historique ne suffit pas à conclure sur la profondeur du master ; vérifier le décodage réel et le contrat de précision, sans changer ce flag au hasard.

Puis produire une source synthétique 160×120 TIFF16, la charger **par l'interface du nouveau paquet**, lancer ×2 et relire le 320×240 uint16. Quitter complètement, relancer et rouvrir. Un test Rust qui produit ce fichier ne remplace pas cette étape native.

## 9. M18-04 — Audition : progression et concurrence

Lire `useAudition.ts`, `AuditionDialog.tsx`, `types.ts`, `io.ts`, `src/raster_upscale/audition/runner.py`, `progress.py` et la traduction Rust des événements.

Les événements frontend possèdent déjà `operationId`, `phase`, `current/total`, `unit`, `elapsedSeconds`, `phaseElapsedSeconds`, `etaSeconds`. Le runner ouvre une phase `audition-candidates`, puis met à jour le compteur après chaque candidat ; les étapes internes du moteur peuvent avoir d'autres unités. **Ne pas interpréter toute progression comme un index de candidat.**

Découper :

1. Afficher la durée déjà fournie, conserver source et ROI pendant l'attente, progression indéterminée si total inconnu. Si une horloge UI complète une durée entre événements, elle doit être monotone, nettoyée et étiquetée comme durée écoulée ; aucune ETA déduite arbitrairement.
2. Maintenir distincts « candidats terminés » et « progression de la phase du candidat ». Lire les signaux disponibles avant d'afficher « 1 sur 2 » ou un nom. S'il manque un événement de début du candidat, ajouter un signal dans le contrat existant seulement si ses champs le permettent, avec tests Python → Rust → TS. Ne pas parser librement un message humain pour fabriquer une identité.
3. Protéger les résultats terminaux. Dans le hook observé, les événements intermédiaires vérifient `operationId`, mais les branches terminales `ready`/`failed` ne font pas le même contrôle. Reproduire les courses de fermeture/changement de contexte ; ne pas supposer que le garde sur les progrès protège le résultat final.
4. Distinguer annulation demandée, refusée et confirmée. `cancelUpscale` accepté n'est pas nécessairement la fin du travail. Un succès tardif après annulation doit suivre une politique explicite ; ne pas afficher successivement « annulé » puis appliquer automatiquement la version.

Tests : deux profils Lanczos, cache, candidat en échec parmi deux, refus/erreur d'annulation, fermeture, retour de focus, vieux progrès et vieux résultat. Réutiliser `tests/test_audition_runner.py`, `test_audition_cli.py`, les tests TS d'audition et le vrai bridge Rust. Ne pas charger SeedVR2 pour tester la structure du feedback.

## 10. M18-05/06/07 — Lots UI bornés

Conserver le design existant et ses tokens. Capturer l'état de la candidate avant retouche. Les captures G19 du bilan montrent un paquet historique ; elles ne justifient pas de supprimer une correction récente.

| Lot | Fichiers d'entrée | Travail et vérification |
| --- | --- | --- |
| M18-05 résultat | `UpscaleSettings.tsx`, `presets.ts`, `UpscaleScreen.tsx` | Runtime/preuve sont déjà sous `lab`. Replier réglages inactifs ; garder nom, dimensions, profondeur, moteur lisible et actions. Anciens IDs/alias conservés ; test réouverture/« autre version » |
| M18-06 file | `BatchQueueScreen.tsx`, `BatchQueuePane.tsx`, `BatchQueueSidebar.tsx` | Compacter sans perdre sélection/ordre/overrides. Résumé destination au lancement ; tests `queue-selection`, `queue-restore`, `queue-keyboard`, formats mixtes et retry |
| M18-07a bibliothèque | `EvidenceLibraryScreen.tsx`, `libraryView.ts`, `historyReplay.ts`, `libraryDeliveries.ts` | Résultats/source d'abord. Réutiliser racines autorisées et lecteurs vérifiés. Pas de scan du disque ni index concurrent. Absence ≠ corruption ≠ non vérifié ; accès aux preuves Lab conservé |
| M18-07b modèles | `models/ModelManagerScreen.tsx`, `catalog.ts`, `screenCopy.ts` | Lanczos inclus ; poids, worker et capacité distingués ; réseau décrit exactement. Aucun téléchargement automatique ni « Prêt » déduit du seul fichier présent |

Les fichiers UI du tableau sont sous `app/src/upscale/`, sauf bibliothèque sous `app/src/evidence/`, modèles sous `app/src/` et `screenCopy.ts` à cette même racine.

À chaque lot : vérifier 1024×768 et 1280×800, focus visible, noms longs, état vide, état en cours, erreur et succès utiles. Clavier/pan direct/Espace restent fonctionnels. Ne pas créer une nouvelle couche de persistance pour afficher des informations déjà disponibles.

## 11. M18-08 — Fermeture honnête de la QA

Après les changements UI, le premier build M18-02 est périmé : construire une nouvelle candidate et lui attribuer un reçu propre. Toutes les captures finales et tous les fichiers de sortie doivent identifier cette candidate.

Reprendre la matrice de la roadmap : formats/profondeurs, EXIF/alpha, Unicode, collisions, erreurs partielles, reprise après quit, fichiers déplacés/altérés, exports multiples, crop master, clavier, VoiceOver, clair/sombre, zoom et installation sur compte neuf.

Pour chaque cas, enregistrer :

```text
Cas et paquet (hash final) :
Source synthétique et hash avant :
Actions réellement faites :
Résultat attendu :
Résultat observé :
Fichier produit (dimensions, dtype, hash) :
Source inchangée : oui / non / non vérifié
Statut : passé / échoué / non testé
Preuves et réserves :
```

« Non testé » est un état normal tant qu'il est explicite. Ne pas compter un scénario navigateur simulé comme succès natif, un compte courant comme compte neuf, arm64 comme Intel ou signature ad hoc comme notarisation. Ne pas supprimer les résultats/preuves pour simplifier un scénario de reprise ; utiliser des fixtures dédiées.

## 12. Quand continuer, quand isoler le blocage

| Situation | Action |
| --- | --- |
| Lint/format local, texte ou layout sur contrat existant | Corriger, vérifier, continuer |
| Réponse asynchrone tardive reproductible | Corriger le cycle borné, tests avant/après |
| Outil UI ou Portly indisponible | Garder la réserve et poursuivre les tâches indépendantes ; pas de faux reçu natif |
| Build échoue dans une phase connue | Reproduire cette phase, corriger localement si le contrat reste inchangé |
| Hash final incohérent | Vérifier l'ordre des signatures ; reçu final externe, pas de boucle de resignature |
| Changement requis de plan_hash, identité canonique, schéma historique, dtype/couleur ou permission filesystem | Préparer reproduction + proposition + impact de compatibilité ; passer à un autre lot borné plutôt qu'improviser |
| Nouveaux poids, licence, CUDA, étude humaine nécessaires | Laisser M18-10/11 conditionnels ; ne pas les débloquer par un substitut |

Ne pas demander confirmation à chaque modification réversible déjà dans le mandat. Un blocage doit préciser le fichier, la commande, l'erreur, ce qui manque et le lot indépendant disponible.

## 13. Remise après chaque lot

Créer un reçu court dans `docs/m18/` avec les logs utiles et les captures natives acceptées. Ne pas recopier les logs historiques comme preuve actuelle.

```text
Lot : M18-xx — titre
Sources : HEAD, état initial/final du diff, changements locaux préservés
Avant → après : comportement concret
Décision technique : quelques phrases, invariants conservés
Fichiers modifiés : liste courte
Validation : commandes exactes, code de sortie, résultats
Paquet : non reconstruit OU chemin + hashes finaux + reçu
Non vérifié / blocages : explicites
Statut : livré / partiel / bloqué
Prochain lot exécutable : M18-yy
```

Mettre à jour les statuts de la roadmap uniquement avec une preuve. Un test nouveau portant le total à 230 n'est pas une performance produit ; un screenshot n'est pas un test d'intégrité. Aucun commit, push ou publication ne doit absorber des travaux sans rapport avec le lot.

## 14. Prompt prêt à transmettre

```text
Travaille dans /Volumes/Dev/Code/ChatGPT-Upscale_Lab.

Lis d'abord HANDOFF_GROK.md puis docs/HANDOFF_GROK_M18_2026-09-18.md.
Ce dernier est le plan courant ; les prompts G00/G01 et R13 sont historiques.
L'objectif est de fiabiliser et qualifier l'app Mac existante, puis simplifier
ses parcours. Implémente les lots disponibles : ne t'arrête pas à un plan.

Préserve l'arbre local HY-14/HY-25 et la documentation non committée.
Commence par M18-01a, puis M18-03/M18-01b ; ferme le gate complet avant M18-02.
Le handoff détaille les invariants et tests des crops asynchrones, la chaîne
frontend/helper, les hashes après signature, l'autonomie et la QA native.
Ne supprime aucune vérification pour faire passer les tests.

Après le premier paquet cohérent, continue M18-04 à M18-07, puis reconstruis
et qualifie M18-08. Un lot cohérent à la fois, avec preuve avant/après.
N'ajoute aucun moteur, poids, cloud, nouvelle campagne neurale ni refonte.
M18-09/10/11 ne font pas partie de la file immédiatement exécutable.

Si un contrat profond doit changer, remets une reproduction et une proposition
précise, puis avance sur un lot indépendant. Ne transforme ni une réussite
dans le dépôt en QA du paquet, ni un scénario simulé en geste natif validé.
Documente chaque lot et termine avec ce qui est livré, partiel et non testé.
```
