# Roadmap d'exécution Astra / Grok — 8 septembre 2026

> **Historique depuis le 16 octobre 2026.** L'ordre des travaux est fixé uniquement
> par [ROADMAP.md](../ROADMAP.md). Cette page conserve les lots A00–A09 et G00–G28.

## 1. Mandat et statut

Demande du propriétaire : faire le bilan de l'app, détailler la suite, réserver les sujets difficiles à Astra et exploiter le forfait Grok pour les autres travaux.

**Cette page devient la roadmap active.** Elle remplace les affectations et ordres de reprise des anciennes roadmaps, tout en conservant leurs identifiants AE/R/S/U pour la traçabilité. Elle part du commit `16aec84`, et des problèmes B01–B11 du [bilan](BILAN_APP_2026-09-08.md). Les lots ci-dessous sont **à faire** sauf indication explicite. Rédiger ce plan ne signifie pas les avoir implémentés.

La cible immédiate est une version Mac fiable dont les choix, les résultats et les preuves concordent. On conserve l'app existante, son identité visuelle, Base UI/StyleX, son moteur déterministe et ses workers isolés.

**Feuille satellite :** une voie hybride (cils, texte, détails fins) est décrite dans
[`ROADMAP_HYBRID_DETAIL_2026-09-15.md`](ROADMAP_HYBRID_DETAIL_2026-09-15.md). Elle ne
modifie ni les lots ci-dessous, ni leur ordre, ni H0–H4. Les lots HY-01–HY-05
peuvent avancer après R13-06/R13-08 sans A03. HY-23–HY-25 (coutures, trop
restaurer, campagne ×2→×2) viennent après HY-A, toujours sans nouveau réseau
et sans prior Clarity. Le collage spatial et PiSA produit restent conditionnés
à des portes scientifiques.

## 2. Règles de répartition

| Responsable | Travail confié | Profondeur attendue |
| --- | --- | --- |
| Astra | Architecture, contrats multi-langages, migrations, identité/reprise, sessions moteur, précision/couleur, protocole scientifique et choix de plateforme | `high` pour architecture bornée ; `xhigh` pour interactions complexes |
| Grok | Implémentation bornée sur contrat existant ou livré par Astra, UI, intégrations, tests, documentation, préparation des builds et qualification | Analyse du déclencheur, correctif minimal, test significatif, preuve de fin |
| Propriétaire / testeur | Machine neuve, gestes natifs non automatisables, certificats, licences, sorties commerciales authentiques et jugements humains | Résultat observé, contexte et date |

Les mots `high/xhigh` décrivent ici la profondeur attendue ; ils ne prétendent pas configurer Cursor ou Grok. Aucun modèle n'est changé par ce document. Aucun partage de tokens entre fournisseurs n'est supposé.

**Économie du forfait :** le catalogue contient 10 lots Astra et 29 lots Grok. La majorité des lots exécutables est confiée à Grok ; ce décompte ne prédit pas une proportion de tokens ou de durée. On évite les audits répétés du dépôt et les gates complets à chaque changement de texte.

Taille de lot : **S** = une petite session concentrée ; **M** = 1–2 sessions ; **L** = 3–5 ; **XL** = davantage ou qualification matérielle. Estimations de découpage, pas de délai calendaire. Un lot L doit être séparé en commits cohérents avant exécution.

Une tâche passe par `ready → in_progress → implemented → verified → done`. `blocked_contract`, `blocked_hardware` et `blocked_external_evidence` sont des dépendances explicites. Le handoff indique quoi exécuter pendant une attente. Un lot réservé à Astra n'est pas repris par Grok sur la seule base d'un budget restant.

## 3. Périmètre des jalons

| Jalon | Résultat utilisateur | Conditions de sortie | Ce qui peut rester absent |
| --- | --- | --- | --- |
| H0 — Stabilisation | Les options visibles ne déclenchent pas d'échecs prévus ; les erreurs existantes sont comprises | B01–B08 résolus ou fonctions non sûres retirées ; baseline explicite ; aucun succès perdu | Multi-moteur, Advisor, Linux |
| H1 — File fiable | Préparer, ordonner, traiter, comparer et reprendre un lot personnalisé | Plan effectif concordant ; 200 rendus CPU légers ; panne/reprise et formats mixtes prouvés | 200 inférences neurales, batch native16 |
| H2 — Candidate Mac | Installation et premier résultat sans terminal sur le périmètre publié | Gate complet, bundle propre, tests natifs, accessibilité essentielle, matrice/version/reçu de build | Nouveau moteur conservateur, Topaz, Linux ; signature commerciale selon disponibilité |
| H3 — Produit avancé prouvé | Haute précision élargie, moteur pertinent et aide fondée sur des preuves | Gates A04–A07 et qualification des chemins effectivement exposés | Toute fonctionnalité dont la preuve reste insuffisante |
| H4 — Linux | Même contrat et mêmes résultats auditables sur un vrai hôte Linux | A08, paquet local, parcours CPU puis GPU explicitement qualifiés | Parité de performances Mac/CUDA |

**Chemin critique d'une candidate Mac limitée :** `G00 → A00 si nécessaire → A01 → A02 → G05/G06/G07/G08 → G12/G13 → G18/G19/G20 → G25/G26`.

G01–G04 peuvent avancer immédiatement ; G02, G14, G15, G17, G18 et G23 constituent aussi du travail utile indépendant des contrats profonds. L'affichage de chemins avec une dépendance commune ne demande pas de lancer plusieurs agents ou plusieurs inférences.

**Découplage essentiel :** A03 multi-moteur, A04 extension native16 et A05 moteur conservateur ne bloquent pas une candidate explicitement limitée aux capacités déjà qualifiées. Les recommandations automatiques, elles, restent dépendantes de leurs preuves.

## 4. Décisions de cadrage pour les sujets Astra

Ces invariants cadrent les lots sans prétendre que leur implémentation existe :

1. **Identité et ordre sont distincts.** Un déplacement dans la file ne change pas la source visée par un réglage. La canonicalisation appartient à une autorité unique ; une seconde approximation Unicode dans le frontend n'est pas la cible durable.
2. **Le plan montré doit être le plan effectué.** Chaque item doit avoir un modèle, des paramètres, une géométrie et une destination effectifs validés avant tout lancement. L'empreinte historique d'enveloppe ne doit pas être réinterprétée silencieusement.
3. **Les preuves par item priment sur les défauts globaux pour les sorties par item.** Une sortie JPEG explicite dans un lot PNG n'est pas une incohérence ; une sortie qui ne correspond pas au contrat effectif en est une.
4. **Une reprise n'est pas une édition implicite.** Changement de recette, source, runtime ou précision : politique écrite, invalidation ciblée et traces conservées. Les sorties réussies non affectées restent réutilisées.
5. **Une seule inférence lourde à la fois sur le Mac.** Une optimisation de chargement ne doit pas modifier l'ordre choisi ni maintenir sans borne plusieurs modèles en mémoire.
6. **16 bits pixels, dtype neuronal et aperçu écran sont différents.** Pas de promotion artificielle, de quantification cachée ou d'admission d'un worker non qualifié.
7. **Une fonction peut rester indisponible.** Un choix inactif avec une raison visible vaut mieux qu'un choix qui échoue volontairement après traitement.
8. **Les recommandations ont une provenance.** Pas de score universel, de « meilleur que Topaz » ou d'Advisor déduit de trois images synthétiques.

## 5. Lots réservés à Astra

### A00 — Diagnostiquer les échecs du gate et stabiliser son contrat

- **Priorité / charge :** P0, M, `high`. Ancien rattachement AE1/AE11 ; constat B10.
- **Déclencheur :** G00 fournit un échec reproductible qui nécessite de toucher au runtime, à l'ordre d'admission native16 ou à la séparation des tests de performance.
- **Travail :** isoler le test de démarrage (<5 s), noter la contention et les imports ; distinguer budget de release et tests fonctionnels ; identifier pourquoi le refus SeedVR2/native16 ne répond pas au test attendu ; préserver les erreurs utiles.
- **Fichiers :** `app/src-tauri/src/controller.rs`, `upscale.rs`, `src/raster_upscale/desktop/`, `scripts/check-local.sh`, `scripts/macos/build-app.sh` selon diagnostic.
- **Preuves attendues :** test fautif avant/après ; trois processus indépendants ; cas sans runtime neural ; garde native16 avant travail inutile ; suite fonctionnelle avec budget de performance mesuré séparément si le diagnostic l'impose.
- **Done :** cause documentée et correction validée. Aucun `sleep`, hausse arbitraire de timeout, suppression d'assertion ou faux skip pour verdir le gate.
- **Remise à Grok :** contrat d'erreur/validation et matrice d'exécution des tests, utilisables par G18/G20/G26.

### A01 — Autorité d'identité des items et ordre réellement exécuté

- **Priorité / charge :** P0, L, `xhigh`. AE10/R5 ; B01/B05.
- **Entrée :** état R5 v7 actuel ; compatible avec un lot à moteur unique. Ne dépend pas de l'Advisor.
- **Travail :** déterminer l'autorité d'attribution des `item_id` après résolution canonique ; transporter le mapping source/identité au desktop ; stocker l'ordre d'exécution séparément ; définir déduplication, chemins aliasés, Unicode et égalités ; conserver la sémantique historique des reprises.
- **Fichiers :** `batch/inputs.py`, `planning/preflight.py`, `batch/schema.py`, `batch/runner.py`, `desktop/protocol.py`, `upscale.rs`, `batchItemIdentity.ts`.
- **Décision à écrire :** compatibilité v6/v7 ; nouveaux champs/version seulement si nécessaires ; anciennes files relues avec leur ordre figé ; aucune recomposition d'identité depuis le nom d'affichage.
- **Tests :** `ß.png/t.png`, lettres grecques, accents composés/décomposés selon filesystem, espaces, casse, alias de chemins ; ajout/retrait/réordre ; flux React → Rust → Python ; contrôle du hash de la source réellement traitée.
- **Done :** le réglage suit la même source avant/après réordre et après reprise ; l'ordre de traitement observé correspond à la demande. Un test indépendant du helper utilisé par l'implémentation doit échouer sur B01 avant le correctif.
- **Remise :** schéma/mapping, fixtures communes et API stable pour G08/G09/G12. Garder ce lot séparé de l'ordonnancement multi-moteur A03.

### A02 — Plan effectif par image, reprise et contrat de lecture

- **Priorité / charge :** P0, XL, `xhigh`. AE10/AE9 ; B02/B03/B07/B08.
- **Entrée :** décisions d'identité A01 ; conserver la référence de comportement v7.
- **Travail 1 :** résoudre les overlays sur un plan sans effet de bord ; valider paramètres, alpha/format, géométrie, noms et collisions ; retourner le résultat effectif au dry-run ; refuser les combinaisons impossibles avant journal/livraison.
- **Travail 2 :** séparer identité d'enveloppe, identité de traitement et identité de livraison si nécessaire ; décider quand seul un dérivé doit être refait ; préserver `plan_hash` existant et anciennes preuves ; spécifier les contrôles de reprise sans confiance aveugle dans `batch.json`.
- **Travail 3 :** définir la lecture Rust des contrats effectifs d'item et le repli d'héritage historique ; transport borné dimensionné pour 200 images et tous les paramètres exposés. Requête structurée privée ou budget d'arguments calculé : décision justifiée, pas plafond illimité.
- **Fichiers :** `batch/{schema,overrides,runner,naming}.py`, `planning/preflight.py`, `cli_commands/batches.py`, `desktop/protocol.py`, `schemas/`, générateur de schémas/types, lecteurs Rust.
- **Tests :** dry-run ×4/format JPEG ; `sharpening=999` ; alpha→JPEG ; collision entre deux noms et occupation concurrente ; mutation d'une source ; reprise après changement d'un item ; anciens v6/v7 ; nouvelle version inconnue refusée ; 1/100/200 items et dépassement du budget.
- **Done :** le plan annoncé correspond aux fichiers et dimensions réalisés ; toute modification invalidante est détectée ; les succès non concernés sont conservés ; les vieux schémas exportés restent immuables.
- **Remise :** note de contrat, exemples canoniques avant/après, tests Python et interfaces pour G05–G07/G10/G13. Découper A02 en plan, identité/reprise, transport ; pas un commit monolithique.

### A03 — Exécution multi-moteur sans fuite de mémoire ni dérive de reprise

- **Priorité / charge :** P1, XL, `xhigh`. AE10/R5.
- **Dépendances :** A01/A02, H1 moteur unique fiable. Un moteur demandé doit être réellement prêt et admis.
- **Travail :** définir la clé de session complète (moteur, actifs, runtime, device, dtype, paramètres de chargement) ; classifier paramètres de chargement et d'inférence ; session lourde bornée ; libération/rechargement au changement ; annulation et worker empoisonné ; preuve runtime par item.
- **Fichiers :** `runs/session.py`, `runs/runtime.py`, `batch/runner.py`, `workers/persistent.py`, `adapters/external.py`, `batch/schema.py`, protocole desktop.
- **Tests :** moteurs de référence isolés A→B→A, erreur de chargement B, annulation entre sessions, crash worker, reprise à runtime différent, succès A conservés ; compteur de charges/décharges ; zéro modèle neural nécessaire à la suite de contrat.
- **Qualification réelle :** petite séquence autorisée Lanczos/SeedVR2 sur actifs existants ; mémoire du groupe de processus ; état exact des dtype. Aucun benchmark 200 SeedVR2.
- **Done :** deux moteurs différents s'exécutent effectivement avec reçus exacts, ordre respecté et une seule inférence active. Les choix indisponibles restent refusés avant lancement.
- **Remise :** capacité desktop explicite et fixtures à G11. Pas d'activation du contrôle sur simple présence d'un `model_id` dans le schéma.

### A04 — Haute précision de bout en bout et extension maîtrisée

- **Priorité / charge :** P1, XL, `xhigh`. AE9.4/P3 ; ne bloque pas une release explicitement 8 bits.
- **Dépendances :** A00 si le refus natif reste défaillant ; A02 avant extension batch.
- **Travail :** figer la matrice entrée/calcul/master/livraison ; examiner limite 16 777 216 pixels et coût mémoire ; spécifier batch native16 si utile ; identité de précision/cache ; changements d'espace/profil séparés de la conservation ICC ; formats/métadonnées et alpha.
- **Fichiers :** `contracts/precision.py`, `image/{native,png16,tiff16,precision}.py`, `color/linear.py`, `runs/native16_lanczos.py`, `deliveries/`, lecteurs Rust et schémas.
- **Tests :** gradients non réductibles à 8 bits, alpha prémultiplié, huit orientations, ICC sRGB/P3/Adobe RGB admissibles, LUT/CMYK/RAW refusés, limites de taille, interruption, relecture indépendante des échantillons et ICC.
- **Done :** chaque chemin publié a des preuves numériques et une matrice honnête ; workers neuronaux uint16 restent fermés tant que leur chaîne n'est pas qualifiée. Aucun « 16 bits » fondé sur le seul dtype fp16/bf16.
- **Remise :** capacités/raisons d'inadmissibilité pour G16 et fiche de QA pour G20.

### A05 — Qualification d'un moteur conservateur et performance réellement utile

- **Priorité / charge :** P1 stratégique, XL + matériel, `xhigh`. AE6/R4/S10.
- **Dépendances :** protocole et actifs autorisés ; aucun besoin d'attendre Topaz pour une comparaison interne.
- **Travail :** définir corpus représentatif et critères d'admission avant mesure ; échelles et enveloppes mégapixel réalistes ; temps cold/premier/warm séparés, RAM du worker, tuilage et coutures ; choisir au plus un candidat supplémentaire selon preuves et licences.
- **Point de départ :** R4 a refusé l'admission de RealPLKSR Nomos ; le scratch warm est corrigé, le warm p50 SeedVR2 reste à mesurer. Ne pas requalifier les chiffres anciens.
- **Fichiers :** `measurement/`, `benchmark/`, `models/admission.py`, manifests, `docs/r4-*`, scripts de mesure existants.
- **Preuves :** mêmes sources, cas, dimensions et hashes ; répétitions définies avant run ; distribution des temps et échecs ; période de chauffe ; RSS groupe versus mémoire device clairement distinguées ; sorties et bundles vérifiables.
- **Done :** décision « admis », « rejeté » ou « preuves insuffisantes » avec raisons. Un rejet documenté est une clôture valide de l'expérience. Pas de p95 extrapolé d'un smoke minuscule, pas de fusion Mac/RTX.
- **Remise :** manifeste/capacités produit s'il y a admission ; G24 prépare les rapports sur le protocole figé.

### A06 — Fidélité et Advisor explicable soumis aux gates

- **Priorité / charge :** P2 conditionnel, XL, `xhigh`. AE7/AE8/P4/G4/S6/S8/S9.
- **Dépendances :** A05 pour les recommandations moteur ; corpus de développement/holdout séparés et juges réellement qualifiés.
- **Travail :** séparer garde technique et détection de fidélité ; définir ce qu'un signal texte/visage/couture permet de conclure ; mesurer erreurs et incertitude ; produire une recommandation explicable avec possibilité de s'abstenir.
- **Fichiers :** `metrics/`, `hallucination/`, `postprocess/`, contrats de résultat et catalogues d'évaluateurs.
- **Tests :** négatifs connus, cas ambigus, données absentes, panne d'OCR, identités hors domaine ; le conseiller doit pouvoir dire « données insuffisantes » sans résultat de substitution.
- **Done :** protocole nommé, performances d'instrument documentées, explications liées à des preuves ; aucun score unique de « meilleure image ». Préférence et fidélité restent des axes distincts.
- **Remise :** API et microcopies factuelles pour G27 ; pas de seuil inventé par Grok.

### A07 — Comparaison commerciale et étude humaine défendable

- **Priorité / charge :** P2 stratégique, L + collecte externe, `xhigh`. AE5/S11.
- **Dépendances :** sorties commerciales authentiques et corpus dont l'usage est autorisé ; H3 n'est pas entièrement bloqué par cette piste.
- **Travail :** verrouiller corpus/versions/réglages/couleur/géométrie ; préenregistrer critère, exclusions, recrutement, cas manquants et méthode statistique ; distinguer exploratoire et confirmatoire ; contrôler fuite des identités et indépendance.
- **Fichiers :** `evaluation/`, `benchmark/commercial_*`, scripts de métriques, protocole d'étude et runbooks.
- **Preuves :** snapshot commercial vérifié, paquet aveugle sans answer key, votes authentiques, couverture, abstentions, incertitude ; au moins trois évaluateurs indépendants pour le premier rapport exploratoire prévu, sans promettre qu'ils suffiront à toute conclusion.
- **Done :** rapport borné à son corpus et protocole ; hypothèses et limites visibles. En l'absence de données, lot explicitement en attente, jamais rempli de votes synthétiques.
- **Remise :** G24 automatise la production du dossier, G27 affiche uniquement les conclusions admises.

### A08 — Frontières de plateforme et architecture Linux

- **Priorité / charge :** P2, XL + hôte Linux, `xhigh`. AE12/R7.
- **Dépendances :** H2, hôte réel identifié ; moteur neural optionnel tant qu'il n'est pas qualifié sur Linux.
- **Travail :** inventorier ImageIO/sonde, Finder, dialogues, cache, sidecar et contrôle des processus ; définir une interface de plateforme ; choisir le packaging après observation des besoins ; conserver schémas, recettes et intégrité communs.
- **Fichiers :** `app/src-tauri/src/`, configuration Tauri/capabilities, runtime/sidecar, scripts de build.
- **Tests :** contrats partagés, chemin CPU offline, annulation des groupes de processus, chemins sensibles à la casse, permission de destination, reprise de preuves transférées avec chemins relocalisés explicitement.
- **Done :** une architecture prouvée sur l'hôte cible, pas un jeu de `cfg` déclaré compatible sans exécution.
- **Remise :** G28 implémente le paquet et déroule les parcours. Temps/mémoire restent propres à l'hôte.

### A09 — Extraire les responsabilités du pont Rust sans diluer ses validations

- **Priorité / charge :** P2, L, `high`. Dette de maintenabilité.
- **Dépendances :** A01/A02 et régressions corrigées ; aucune refonte structurelle au milieu du diagnostic.
- **Travail :** établir la carte commandes/runtime/modèles/recettes/preuves/comparaison/batch ; définir modules et types publics ; extractions mécaniques par domaine ; éviter la duplication des validations et la généralisation prématurée.
- **Fichiers :** `app/src-tauri/src/upscale.rs`, `lib.rs`, nouveaux modules limités à ces responsabilités.
- **Tests :** signatures IPC, mêmes enveloppes et erreurs, tests de confinement, reprise réelle ; pas de changement de schéma pendant une extraction.
- **Done :** plusieurs extractions petites et vérifiables ; `upscale.rs` n'est plus le lieu unique de toutes les responsabilités. L'objectif n'est pas un nombre de lignes arbitraire.
- **Remise :** plan d'extraction figé et périmètres mécaniques que Grok peut exécuter si Astra les désigne expressément.

## 6. Lots confiés à Grok

### G00 — Établir une baseline reproductible et un dossier d'échecs

- **P0 · S/M · prêt.** Lire le relevé de validation actuel, vérifier HEAD/diff, relancer seulement les échecs encore pertinents.
- **Travail :** capturer commande, environnement utile, code de sortie, premier échec et cause probable ; comparer exécution isolée et gate ; distinguer assertion métier et budget temporel ; ne pas réauditer tous les acquis.
- **Fichiers :** documentation de validation ; tests/scripts uniquement si le correctif de harnais est clairement indépendant du produit.
- **Validation :** l'échec est localisé et rejouable ; résultat vert ou anomalie complète adressée à A00. Un test non lancé n'est pas « passé ».
- **Done :** tableau exact Python/TS/Rust/E2E/bundle et commande de reprise. Continuer G01–G04 si A00 reste en attente.

### G01 — Neutraliser le changement de moteur par image non exécuté

- **P0 produit · S · prêt.** B04 ; aucune modification de schéma.
- **Travail :** retirer la case active du parcours normal ou la désactiver avec une explication persistante ; ne plus émettre `itemModelOverlays` à partir du parcours normal ; garder la lecture des preuves et erreurs déjà enregistrées.
- **Fichiers :** `BatchQueuePane.tsx`, `BatchQueueScreen.tsx`, `useBatchRunRequest.ts`, tests concernés.
- **Tests :** lot Lanczos/SeedVR2 global inchangé ; contrôle indisponible accessible au clavier s'il reste visible ; aucun flag de moteur alternatif envoyé ; autres overlays conservés.
- **Done :** l'utilisateur ne peut plus sélectionner une action dont l'échec est prévu. Réactivation exclusivement après A03/G11.

### G02 — Réconcilier les consignes de reprise sans réécrire l'histoire

- **P1 · S · prêt.** Le présent bilan a déjà actualisé les principaux pointeurs ; vérifier le diff avant de refaire ce travail.
- **Travail :** corriger les règles obsolètes « pas de Tauri » / « CUDA avant Mac » dans les instructions Grok, préserver règles de preuve/licence/local ; distinguer historique et actif ; index de documentation orienté utilisateur puis développeur.
- **Fichiers :** `.grok/skills/upscale-lab-protocol/SKILL.md`, README, documents de reprise ; utiliser le workflow de maintenance de skill disponible dans l'environnement.
- **Tests :** recherche des formulations obsolètes dans les documents actifs ; `generate_roadmap_state.py --check` ; liens valides ; ne pas éditer à la main le bloc généré de STATUS.
- **Done :** une entrée de reprise autoritative, ancienne histoire conservée, aucune instruction incompatible avec le desktop existant.

### G03 — Calculer la projection depuis la géométrie de chaque item

- **P1 · S/M · prêt sur l'API actuelle.** B06.
- **Travail :** accepter les échelles effectives dans la projection ; calculer total/pic ; afficher « mixte » ou un ratio agrégé expliqué ; réagir à l'ajout/retrait et au changement du facteur global.
- **Fichiers :** `batchProjection.ts`, `BatchQueueScreen.tsx`, `BatchQueueSidebar.tsx`, tests projection/ressources.
- **Tests :** une source 1 MP ×4 compte 16 MP ; deux sources ×2/×4 ; la plus grande source n'est pas toujours la plus grande sortie ; dimensions inconnues ; retour à l'héritage.
- **Done :** lignes et résumé concordent. Le plancher mémoire continue d'exclure modèles/caches et ne devient pas une garantie anti-OOM. Adapter à A02 ensuite sans nouvelle logique de géométrie concurrente.

### G04 — Afficher les dimensions et l'échelle effectives du résultat comparé

- **P1 · S · prêt.** B08, présentation uniquement.
- **Travail :** dériver le libellé du résultat sélectionné et de ses dimensions connues ; ne pas lui appliquer l'échelle globale de la file ; prévoir la géométrie non uniforme sans arrondi trompeur.
- **Fichiers :** `BatchComparisonDialog.tsx`, `BatchQueuePane.tsx`, types/petits helpers de présentation.
- **Tests :** lot global ×2 avec item ×4 ; dimensions inconnues ; source portrait ; conservation du zoom/pan et du focus après fermeture.
- **Done :** titre, dimensions et facteur affichés décrivent la même sortie. Le nommage de fichier est traité séparément en G06.

### G05 — Lire et restaurer les livraisons mixtes sur le contrat Astra

- **P0 · M · bloqué par A02.** B02.
- **Travail :** ajouter les champs effectifs d'item au lecteur Rust et à la réponse desktop ; vérifier format/profondeur/dimensions avec le contrat d'item ; héritage explicite pour v6/v7 selon la décision A02 ; rendre la provenance accessible.
- **Fichiers :** lecteurs de batch Rust, `upscale/types.ts`, affichage des résultats, fixtures de contrats.
- **Tests :** vrai lot global PNG avec second item JPEG, retour initial puis relecture après redémarrage ; TIFF/WebP ; faux format, faux chemin et sortie modifiée refusés ; anciennes files homogènes toujours lisibles.
- **Done :** les fichiers réellement créés restent visibles et comparables. Ne pas supprimer la vérification pour faire passer B02.

### G06 — Prévisualiser les noms et destinations réels

- **P1 · M · A02.** B03/B08.
- **Travail :** afficher les noms et formats issus du plan effectif ; nommage par dimensions/facteur selon contrat ; expliquer renommage/collision ; détecter qu'un plan est devenu périmé après un réglage.
- **Fichiers :** préparation/plan de file, composants de résumé, helpers de nommage déjà existants.
- **Tests :** ×2→×4, PNG→JPEG, conflit après preview, nom Unicode, deux noms concurrents, ancienne sortie conservée.
- **Done :** le nom affiché avant le lancement est le nom livré, ou une nouvelle validation explique le changement. Pas de renommage silencieux des fichiers existants.

### G07 — Intégrer le transport de plans de 200 items

- **P1 · M · A02.** B07.
- **Travail :** utiliser le transport borné choisi par Astra, sérialiser toutes les options exposées, montrer un refus de capacité exploitable avant lancement ; conserver fichiers temporaires privés et nettoyage limité à l'opération.
- **Fichiers :** `useBatchRunRequest.ts`, `upscale/io.ts`, pont Rust, fixtures de protocole.
- **Tests :** 1/100/200 items avec tous les overlays ; limites d'octets et un item hors borne ; erreurs corrélées ; aucune troncature silencieuse.
- **Done :** 200 items configurables transitent réellement par le validateur de production. Les tests ne se limitent pas à un tableau React.

### G08 — Brancher l'ordre utilisateur au scheduler

- **P1 · M · A01.** B05.
- **Travail :** transporter l'ordre séparé des identités ; annoncer ce que « Monter/Descendre » change ; restaurer l'ordre sauvegardé ; verrouiller les mutations interdites pendant exécution.
- **Fichiers :** `batchOrder.ts`, file et requête desktop ; API A01.
- **Tests :** b avant a réellement exécuté ; pause après b puis reprise a ; override toujours sur b ; ordre et focus stables après retrait d'un voisin.
- **Done :** la séquence des événements et le journal prouvent l'ordre affiché, sans réattribution des identités.

### G09 — Multi-sélection et application explicite des réglages

- **P1 · M/L · A01/A02/G08.** Extension AE10.
- **Travail :** sélection individuelle, plage, tout/désélectionner ; barre d'actions limitée à la sélection ; état « plusieurs valeurs » ; appliquer facteur/format/paramètres admis ; revenir à l'héritage.
- **Fichiers :** file, composants de sélection dédiés, helpers d'état ; réutiliser Base UI/StyleX.
- **Tests :** une action ne modifie que les sélectionnés ; suppression et réordre ; clavier ; sélection partiellement visible ; changement des défauts globaux.
- **Done :** le résumé annonce nombre d'images visées et paramètres modifiés ; aucune propagation implicite aux autres items. Pas d'Advisor ni de nouveau moteur dans ce lot.

### G10 — Préflight lisible et erreurs isolées par item

- **P1 · M · A02/G06.** B03.
- **Travail :** présenter erreurs bloquantes et actions correctives par source ; distinguer avertissement et impossibilité ; afficher plan périmé ; rendre explicite l'exclusion d'items invalides si le contrat autorise de poursuivre.
- **Fichiers :** file, composants de préflight existants, table de messages issue des codes du cœur.
- **Tests :** alpha→JPEG, paramètres hors limites, modèle absent, destination invalide ; plusieurs erreurs ; conservation du brouillon et des images valides.
- **Done :** le lancement ne découvre pas une erreur déjà détectable dans le plan ; un item invalide ne fait pas disparaître les autres images préparées.

### G11 — Activer le choix de moteur après sa vraie exécution

- **P1 · M · A03 et G05/G10.** Suite de G01.
- **Travail :** présenter uniquement les moteurs admis/disponibles et leur intention ; valeur héritée/override ; montrer les changements de chargement sans promettre une durée ; restaurer les métadonnées runtime par item.
- **Fichiers :** file, catalogue/capacités, types de résultat et résumé.
- **Tests :** deux moteurs de fixture réellement exécutés, moteur indisponible, échec partiel, reprise sans fallback ; petit smoke neural uniquement sur actifs autorisés existants.
- **Done :** le contrôle repose sur une capacité exécutée et testée, pas sur une option de schéma. Aucune acceptation de licence ou installation implicite.

### G12 — Prouver la capacité batch avec des tests utiles

- **P1 · M · A01/A02/G07/G08.** B09.
- **Travail :** conserver le test 198 skips + 2 rendus sous son nom exact ; ajouter 200 rendus Lanczos minuscules, transport complet et vérification des identités ; séparer tests de charge fonctionnelle et timings.
- **Fichiers :** `test_batch_scheduling.py`, `test_batch_item_execution.py`, tests desktop/Rust, fixtures de requêtes.
- **Tests :** 200 succès vérifiés ; 200 avec trois familles d'overlays ; série avec collision/erreur contrôlée ; hashes source et résultat ; nombre réel d'inférences ; une seule lane.
- **Done :** les chiffres publiés disent exactement combien d'items ont été planifiés, ignorés, exécutés et validés. Pas de métrique de qualité neurale déduite de ce test.

### G13 — Matrice de panne, reprise et retry ciblé

- **P1 · M/L · A02/G05/G12 ; A03 pour multi-moteur.**
- **Travail :** injecter panne avant inférence, après master, pendant dérivé, avant reçu final et après publication ; reprendre ; comparer hashes et compteurs ; tester source/destination changées et espace insuffisant.
- **Fichiers :** tests batch/journal/livraison/controller ; petits points d'injection uniquement si nécessaires et réservés aux tests.
- **Tests :** succès non affectés non recalculés ; erreur isolée ; zéro écrasement concurrent ; pause à frontière et annulation durant item distinguées ; pas de résidu déclaré réussi sans preuve.
- **Done :** tableau état initial → action → état final → fichier/journal attendu, avec preuve pour chaque fenêtre de panne. Les tests simulés ne sont pas appelés « qualification grande image ».

### G14 — Reprise visible après déplacement ou erreur de lecture

- **P1 · M · prêt pour le parcours existant ; intégrer G05 pour formats mixtes.** B11.
- **Travail :** conserver une notice quand le dernier batch est indisponible ; proposer relocaliser/réessayer/oublier ; reprendre le pattern des variantes déjà présent ; conserver le contexte tant qu'il est récupérable.
- **Fichiers :** `BatchQueueScreen.tsx`, hooks de restauration, Bibliothèque et composants de notice existants.
- **Tests :** dossier déplacé, permission refusée, JSON invalide, fichier altéré, annulation du sélecteur ; aucune exécution automatique ; oublier ne supprime que le raccourci.
- **Done :** l'utilisateur comprend pourquoi sa file n'est pas réouverte et garde une action utile. Pas de refonte du stockage.

### G15 — Import de dossiers et tri/filtres à partir du cœur existant

- **P2 · M/L · A01/G08.** `resolve_batch_inputs` sait déjà parcourir dossiers/globs ; ne pas le réimplémenter en React.
- **Travail :** exposer sélection de dossier, sous-dossiers explicites et arborescence préservée ; expliquer collisions et limite de capacité ; filtres et tri de consultation distincts de l'ordre d'exécution.
- **Fichiers :** dialogues et préparation batch, service d'inventaire borné, affichage des rejets.
- **Tests :** dossier imbriqué, doublon, noms égaux, lien symbolique refusé, dossier vide, >200 images, préparation partielle.
- **Done :** l'UI reçoit un inventaire borné du cœur et conserve les motifs de rejet. Aucun scan récursif illimité déclenché sans choix de dossier.

### G16 — Formulaire et livraisons haute précision selon capacités

- **P1/P2 · M · A04 et G20 pour le chemin existant.**
- **Travail :** annoncer profondeur source/calcul/master/livraison avec vocabulaire produit ; formats autorisés ; avertissement d'aperçu 8 bits ; messages de refus précis ; exposer uniquement les nouvelles capacités réellement admises.
- **Fichiers :** réglages mono-image, livraisons, types/capacités, contrôles de sortie.
- **Tests :** TIFF16/PNG16 admissibles, JPEG/WebP/SeedVR2 refusés si hors contrat, source 8 bits non promue ; reçus v1/v2 ; master réutilisé sans inférence.
- **Done :** chaque choix UI correspond à une capacité qualifiée. Pas de nouveau convertisseur, profil ICC ou code numérique inventé dans l'interface.

### G17 — Accessibilité et lisibilité des états de travail

- **P1 · M · prêt sur écrans existants ; reprise ciblée après modifications batch.**
- **Travail :** parcours clavier, ordre et retour de focus, labels des contrôles par image, annonces progression/erreurs, contraste clair/sombre, taille du texte et reduced motion ; préserver pan direct et Espace+glisser.
- **Fichiers :** composants réellement affectés, tokens existants si mesure de contraste le justifie, tests de navigation.
- **Preuves :** capture actuelle et contrôle du focus ; test VoiceOver natif avec résultat documenté ; zoom de texte ; aucune promesse de conformité complète fondée sur le lint seul.
- **Done :** import, réglage, lancement, arrêt, comparaison et retour sont réalisables au clavier sans piège de focus. Si l'outil visuel reste indisponible, enregistrer les étapes bloquées et terminer les contrôles indépendants.

### G18 — Matrice de release et versions cohérentes

- **P1 · M · prêt pour la préparation ; H0 avant figer une version.**
- **Travail :** proposer une politique explicite app/core ; synchroniser les versions requises et reçus ; distinguer architecture Mac arm64/Intel, chemins 8/16 bits et worker neural externe ; notes de version centrées sur comportements et limites.
- **Fichiers :** `pyproject.toml`, `app/package.json`, Cargo/Tauri et lockfiles après décision de version ; scripts/release et docs.
- **Tests :** commande version, métadonnées du bundle et du helper, versions intégrées aux diagnostics ; cohérence depuis une archive source propre.
- **Done :** une matrice dit ce qui est livré et qualifié. Une seule version logicielle n'est pas une preuve de compatibilité entre tous les runtimes.

### G19 — Build Mac reproductible depuis un état propre

- **P1 · M/L · H0 et G18.**
- **Travail :** exécuter scripts existants depuis une source identifiée ; vérifier ressources réellement embarquées, helper et absence de dépendance au `.venv` de développement ; archiver hash, architecture, commande et environnement utile.
- **Fichiers :** `scripts/macos/`, `scripts/release-local.sh`, configuration bundle ; uniquement correctifs de packaging justifiés.
- **Tests :** trois démarrages indépendants, premier Lanczos, inventaire modèles sans PyTorch embarqué, diagnostic, arrêt du groupe worker, fichier de sortie relu ; aucun mécanisme de réparation nécessaire au premier lancement.
- **Done :** paquet local identifié et vérifié, avec sa signature ad hoc ou commerciale exactement décrite. Ne pas ajouter de GitHub Actions ni publier dans ce lot.

### G20 — QA native du paquet réellement distribué

- **P1 · M + gestes natifs · G19.** Termine la preuve manquante R3, pas une nouvelle implémentation native16.
- **Travail :** ouvrir le bundle final ; dépôt mono-image 8 bits puis TIFF16 admissible ; préparer/rendre/comparer/livrer ; vérifier relecture, images modifiées et erreurs ; enregistrer les captures actuelles.
- **Preuves :** hash du bundle, source synthétique identifiable, clics et états, dimension/profondeur/hash du résultat, historique après fermeture ; aperçu 8 bits explicitement affiché pour native16.
- **Done :** le geste natif produit effectivement le fichier et la preuve attendus. Un test navigateur avec Tauri simulé ou un appel Rust seul ne ferme pas ce lot.
- **Dépendance externe :** disponibilité de l'app et de la capture ; si absentes, conserver un runbook exact pour le propriétaire sans inventer une validation.

### G21 — Intégrations Finder ciblées

- **P2 · M · H2 et besoin produit confirmé.**
- **Travail :** choisir une intégration utile en premier (ouvrir une image avec l'app, révéler un résultat, Service Finder) ; gérer app froide/chaude, un ou plusieurs fichiers, noms Unicode et arguments invalides.
- **Fichiers :** configuration Tauri, événements natifs et chemin d'import existant ; pas de plugin Adobe.
- **Tests :** permission et annulation, ouverture sans traitement implicite, fichier non pris en charge, conservation de la destination explicite.
- **Done :** un raccourci natif réduit les étapes et rejoint le parcours existant. Quick Look/Partage restent des sous-lots séparés selon besoin.

### G22 — Réduire la dette frontend après mesure

- **P2 · M/L · H1 stable.**
- **Travail :** mesurer ouverture/navigation et taille des chunks ; charger paresseusement les vues Lab si le bénéfice est observable ; extraire responsabilités de `App.tsx`/`UpscaleScreen.tsx` avec tests de comportement ; découper l'E2E par parcours sans dupliquer fixtures.
- **Fichiers :** App, navigation, vues lourdes, fichiers E2E et configuration bundler seulement si nécessaire.
- **Tests :** chargement différé en échec, navigation clavier, état conservé, comparaison/restauration ; build avant/après ; aucun changement de design automatique.
- **Done :** complexité ou mesure améliorée avec preuve ; pas de refonte globale pour un score React Doctor, pas de hausse du seuil Vite pour masquer l'avertissement.

### G23 — Guide utilisateur, dépannage et limites utiles

- **P1 · S/M · prêt ; finalisation après H2.**
- **Travail :** guide du premier résultat sans terminal, profils et risques, formats et 16 bits, reprendre après erreur, déplacer ses preuves, libérer un cache, installer/supprimer un modèle explicitement ; FAQ concise liée aux erreurs réelles.
- **Fichiers :** README/app README, docs produit, microcopies ; garder référence CLI générée séparée.
- **Validation :** dérouler chaque instruction sur un comportement existant ; liens valides ; aucun conseil de supprimer `.raster-upscale-evidence` pour résoudre un incident ; pas de promesse commerciale non établie.
- **Done :** un utilisateur comprend la différence entre résultats, preuves, aperçus et poids, et sait reprendre son travail.

### G24 — Outiller les campagnes et rapports après protocole Astra

- **P2 · M/L · A05 ou A07 selon campagne.**
- **Travail :** scripts d'inventaire et de vérification, génération de tableaux/cas exclus, reprise des campagnes existantes, dossier de preuve transférable sans poids ; remplir uniquement les mesures réellement présentes.
- **Fichiers :** scripts de métriques/mesure, manifests de campagne, templates de rapports.
- **Tests :** succès partiels, cas absent, hash différent, session incompatible, confusion temps d'import/inférence ; fichiers sources immuables.
- **Done :** rapport rejouable dont chaque chiffre remonte à une preuve ; données manquantes affichées comme telles. Aucun vote, benchmark ou licence simulé.

### G25 — Préparer installation, désinstallation et signature

- **P1 · M + propriétaire · G18/G19.**
- **Travail :** préparer scripts et procédure de signature/notarisation avec identités déjà disponibles ; documenter emplacement des données/cache/preuves ; désinstallation qui préserve les livrables ; dossier test sur compte neuf/autre Mac.
- **Tests :** installation sans environnement de développement, premier résultat offline, mise à jour depuis la version retenue, reprise et modèles ; fichiers utilisateur conservés ; permissions standard.
- **Done :** preuve par architecture/hôte réellement testé. Si certificats ou hôte manquent, paquet local et dossier de validation sont prêts, distribution commerciale reste en attente.
- **Limite :** pas d'achat, acceptation de licence, publication ou accès de compte implicite. Le propriétaire réalise les décisions externes nécessaires.

### G26 — Fermer H2 avec un dossier de qualification unique

- **P1 · M · G12/G13/G17/G18/G19/G20 et périmètre G25 connu.**
- **Travail :** gate final depuis source identifiée ; E2E pertinent ; bundle et parcours natif ; classer les limites restantes ; calculer les hashes du livrable ; release notes exactes ; commande de reproduction.
- **Livrable :** une fiche comprenant source, artefact, plateformes, tests, échecs ouverts, limitations et décision de distribution.
- **Done :** aucun P0 ouvert sur une fonction exposée ; tous les échecs restants sont compatibles avec un périmètre explicitement retiré ou non publié ; aucun « prêt » basé uniquement sur les tests TS.
- **Limite :** la préparation du paquet ne publie rien. Publication ultérieure suivant autorisation du propriétaire.

### G27 — Afficher garde-fous et recommandations admis

- **P2 · M · A06 ; A07 si conclusion commerciale.**
- **Travail :** afficher signal, cause, limites, niveau de preuve et action de comparaison ; permettre de refuser une recommandation ; conserver fidélité/détail/artefacts séparés et le moteur exact visible.
- **Fichiers :** panneaux Lab/inspection/profils et types selon contrat livré.
- **Tests :** données absentes, signal contradictoire, métrique exploratoire, modèle non installé ; aucune recommandation présentée comme certitude.
- **Done :** chaque message provient d'une sortie typée admise ; ni seuil improvisé ni inférence relancée lors de la simple consultation.

### G28 — Implémenter le paquet et les parcours Linux

- **P2 · XL + hôte · A08.**
- **Travail :** appliquer les interfaces de plateforme, construire le format de paquet retenu, préparer instructions CPU puis accélérateur qualifié ; réutiliser les contrats de modèle/preuve.
- **Tests :** premier Lanczos, modèles, dialogues, import, comparaison, file, pause/reprise, preuves, formats ; lancement depuis un environnement propre ; cas de permission et chemins sensibles à la casse.
- **Done :** les parcours passent sur une vraie machine Linux identifiée ; toute absence GPU est annoncée. Pas de compatibilité Linux déduite d'une compilation macOS.

## 7. File immédiate pour consommer utilement le forfait Grok

1. **G00**, en réutilisant ce bilan et ses logs. Isoler les deux échecs Rust ; soumettre à A00 uniquement ce qui exige le runtime/contrat.
2. **G01**, qui retire une option d'échec prévu sans dépendre d'Astra.
3. **G03**, puis **G04**, pour rétablir des informations de sortie cohérentes.
4. **G02**, pour empêcher les vieilles consignes de redémarrer une phase déjà livrée.
5. **G14**, **G17** sur les surfaces accessibles, **G23** et préparation documentaire de **G18**.
6. À réception d'**A01/A02** : **G05 → G06 → G07 → G08 → G10 → G12 → G13** ; G09 ensuite pour la multi-sélection.
7. Après H1 : finaliser **G18 → G19 → G20 → G25 → G26**. **G11** ne s'ouvre qu'après A03.

Si Grok termine tout le travail disponible avant Astra, il produit un handoff de résultats et s'arrête aux contrats en attente. Il ne remplit pas le forfait avec une refonte, un nouvel algorithme, un changement de framework ou un nouveau moteur.

## 8. Contrat de remise Astra → Grok

Pour chaque lot A qui débloque un G, Astra remet :

| Élément obligatoire | Contenu |
| --- | --- |
| Décision | problème, comportement retenu, alternative écartée seulement si utile au raisonnement |
| Surface stable | API/schéma/champs, validations et codes d'erreur |
| Compatibilité | versions lues/écrites, migrations, refus des versions futures |
| Invariants | source, chemins, hashes, précision, reprise, confidentialité et ressources |
| Fixtures | exemple minimal valide, cas historique, exemple invalide par frontière |
| Tests | commandes et assertions de comportement attendues, sans miroir trivial du code |
| Périmètre Grok | fichiers ouverts, décisions laissées libres, exclusions précises |
| Preuve | commit ou diff identifié et résultats vérifiés ; aucune mention « figé » sans contrat effectivement livré |

Grok remet en retour : lot, fichiers, comportement avant/après, vérifications réellement exécutées, non exécutées et pourquoi, effets sur les preuves/migrations, erreurs ouvertes et prochain lot **ready**.

## 9. Matrice minimale de validation transverse

| Axe | Cas requis | À quel niveau |
| --- | --- | --- |
| Identité | ASCII/Unicode/casse/normalisation/alias, ajout/retrait/réordre | fonctions indépendantes + vraie intégration Python/Rust |
| Géométrie | ×2/×4 mixtes, dimensions exactes/ratio, inconnues, limite | plan, rendu, projection, comparateur |
| Livraison | PNG/JPEG/WebP/TIFF, alpha, conflit, metadata | fichier natif relu + reçu + lecteur desktop |
| Precision | uint8 et native16 admis/refusé, source/master/aperçu | numérique indépendante + vrai geste natif |
| Reprise | pause/crash/retry ciblé, source modifiée, destination occupée | journal + compteurs d'inférence + hashes |
| Capacité | 1/100/200 entrées, tous overlays, requête hors borne | validateur production + 200 calculs CPU légers |
| Session | moteur identique puis différent, charge/décharge, panne | workers de référence ; petit smoke réel distinct |
| Interface | Simple/Lab, clavier, focus, fenêtre min. 960×640, clair/sombre | capture actuelle + E2E + VoiceOver natif |
| Installation | sans `.venv`, compte neuf/autre Mac, lancement froid | bundle exact ; signature décrite honnêtement |

## 10. Discipline d'exécution et définition commune de done

- Un lot = un résultat observable ; commits petits et cohérents si le workflow local autorise les commits. Pas de reset/clean/pull aveugle ni de restauration de fichiers du propriétaire.
- Pas de nouvelles dépendances, poids ou outils externes sans nécessité établie. Respecter l'acquisition explicite de modèles et leurs licences ; ne pas mutualiser les environnements PiSA/MFLUX/cœur.
- Un test pertinent échoue avant un correctif de bug et réussit après lorsque cette reproduction est raisonnablement automatisable. Pas de test redondant pour une simple correction documentaire.
- Tests ciblés pendant l'implémentation ; gate complet à la fin d'un ensemble cohérent qui touche l'exécution ; E2E pour les parcours changés ; bundle réel pour les changements natifs/packaging. Ne pas répéter les contrôles sans nouvelle raison.
- Le gate du dépôt exige lint/types/générés, frontend, Rust et Python. Les checks de schéma et la référence CLI doivent rester reproductibles. Le fait que mypy porte sur une tranche de fichiers ne devient pas une couverture de tout Python.
- Les tests du contrôleur/cœur n'attestent ni VoiceOver ni un clic dans le paquet. Les données simulées ne deviennent jamais une mesure matérielle.
- Le statut historique du YAML n'est pas la liste exhaustive des lots de cette page. Ajouter les états nouveaux de façon explicite, sans éditer le bloc généré de STATUS à la main.
- Aucun job GitHub, cloud de calcul, télémétrie ou upload implicite. Pas de claim Topaz sans étude. Les publications restent distinctes de la préparation locale.

**Fin de la roadmap :** une app Mac fiable et qualifiée, un travail scientifique borné par ses preuves, puis Linux sur un hôte réel. Le nombre de fonctionnalités et le volume de tokens consommés ne sont pas des critères de réussite.
