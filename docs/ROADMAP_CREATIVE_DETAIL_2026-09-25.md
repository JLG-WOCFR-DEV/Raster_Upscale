# Roadmap — détails créatifs, cils et peau — 25 septembre 2026

> **Historique depuis le 16 octobre 2026.** L'ordre des travaux est fixé uniquement
> par [ROADMAP.md](../ROADMAP.md). Cette page conserve le protocole et les lots CD.

**Objectif :** améliorer l'apparence des vrais portraits en permettant d'inventer des détails plausibles : cils mieux dessinés, texture de peau naturelle, cheveux plus lisibles. La fidélité reste un axe d'évaluation ; elle n'est pas l'unique définition de la qualité.

**Statut : pilote initial analysé partiellement, recette réorientée.** Les 28 sorties ont réussi ; les [dix fiches humaines](cd/CD-08-partial-pilot.md) orientent vers SeedVR2 comme base. La lecture de 32 paires a été arrêtée pour charge excessive. Le propriétaire accepte un [nouvel essai de finition à taille constante](preregistrations/2026-09-25-seedvr2-finish.md), avec seulement quatre paires à lire. Aucune nouvelle compatibilité Windows ni admission produit. [État des reprises](cd/EXECUTION.md). M18 conserve la priorité de stabilisation produit ; le Lab avance indépendamment.

## 1. Décision et raccordement aux plans existants

- [M18](ROADMAP_APP_2026-09-18.md) reste le plan produit. Les lots CD complètent sa tranche « qualité mesurée » ; ils ne rouvrent pas les corrections déjà vérifiées.
- [HY](ROADMAP_HYBRID_DETAIL_2026-09-15.md) conserve ses identifiants. CD réutilise les variantes, les zones nommées et l'inspection à 1:1 de HY-A/HY-B. CD ne dépend pas d'un futur collage spatial HY-F, ni de l'admission d'un CNN A05.
- Le [bilan latent du 20 septembre](benchmarks/2026-09-20-latent-x2.md) mesure trois images synthétiques, dont un portrait dessiné. Il ne permet pas de conclure sur des cils ou des pores réels. Son constat de fidélité reste valable sur ces cas ; l'intérêt créatif reste à évaluer.
- Cette décision précise la restriction historique « pas de second générateur » : une finition générative locale, conditionnée par la photo et choisie explicitement, entre désormais dans le périmètre de recherche. Aucun nouveau générateur de scènes autonome n'est nécessaire.

Résultat produit visé : une variante créative que l'utilisateur peut comparer au résultat actuel, avec une intensité mesurée. Les détails peuvent être inventés ; l'interface doit le dire simplement. L'identité, l'expression et la cohérence de l'éclairage restent des critères de qualité. Le texte et les documents gardent leur parcours dédié.

## 2. Modèles de développement et effort

Ces modèles **réalisent les lots de développement** ; ils ne traitent pas les photos. Les moteurs d'image sont décrits à la section suivante.

| Agent | Modèle / réglage prévu | Travail confié |
| --- | --- | --- |
| Grok | `grok-4.7`, `low` pour documents/exécution ; `medium` pour scripts/UI sur contrat | Documentation, inventaires, assemblage de manifestes, scripts et UI sur contrat fixé, exécution de campagnes et QA suivant un runbook |
| Sol | `gpt-6-sol`, `high` pour les deux lots runtime ; `medium` pour un correctif borné sans nouvelle décision de contrat | Worker isolé, intégration des capacités, erreurs et cycle de vie |
| Astra | `gpt-6-astra`, `high` ; `xhigh` uniquement pour CD-03 | Protocole, architecture latente, contrôle des facteurs expérimentaux et décisions d'admission |

La répartition Astra/Sol suit leurs rôles dans la [documentation officielle OpenAI](https://developers.openai.com/api/docs/guides/model-selection). Les identifiants et efforts retenus sont exposés par l'environnement Codex de cette session. Ce sont des choix de planification, pas un changement automatique de configuration.

**Grok est prioritaire pour la faible complexité**, conformément à la demande du propriétaire. CLI Grok 1.0.41 connecté via grok.com ; modèles disponibles vérifiés. Les premiers lots CD-02/04 ont effectivement utilisé `grok-4.7-build-fast` avec effort fournisseur non fixé. Pour les prochains lots, choisir **`grok-4.7 --reasoning-effort low`**, et `medium` pour CD-06/12 (scripts et UI). La [documentation xAI](https://docs.x.ai/developers/grok-4-7) confirme low/medium/high/xhigh et précise que Fast est le même modèle sur infrastructure accélérée, au double du tarif token : « Fast » n'est donc pas le choix économique par défaut. Utiliser uniquement l'accès Grok existant autorisé, sans achat, activation de dépassement ni API payante. Consigner le modèle/effort réellement accepté au lancement ; une option rejetée doit être rapportée, pas remplacée silencieusement par high. Autorisation de transmettre documents, code et métadonnées nécessaires reçue ; images et secrets exclus.

Un lot Grok qui révèle une décision d'architecture retourne à Astra avec un exemple minimal et le contrat manquant. Un problème runtime sur contrat stable passe à Sol. Pas de montée à `max`/`ultra` par défaut, ni de revue Astra systématique des retouches de prose. Les choix visuels finaux reposent sur une lecture humaine ; l'agent prépare les preuves.

## 3. Moteurs d'image à comparer

| Moteur / chaîne | Rôle | État et limites |
| --- | --- | --- |
| SeedVR2 actuel | Référence applicative à battre sur le rendu créatif | Réutiliser les recettes et empreintes existantes, sans supposer qu'une restauration conserve chaque détail réel |
| `stabilityai/sd-x2-latent-upscaler` | Témoin génératif déjà disponible dans le Lab | Prototype MPS exécuté ; révision `416b1f2c11d0abe15a73e2f30c697c408dfdb2a9`. Windows à tester. Ce n'est pas le petit interpolateur latent H3 |
| SDXL + SesquiLSR SDXL + finition par diffusion | Candidat principal pour éprouver l'idée d'agrandissement latent appris | À assembler et qualifier. Point de départ : `stabilityai/stable-diffusion-xl-base-1.0`, VAE compatible et poids Sesqui SDXL, révisions à figer en CD-03/04. La « finition » désigne une passe img2img du modèle choisi, pas l'ajout automatique du checkpoint SDXL Refiner |

SesquiLSR fournit des poids spécifiques au VAE, un adaptateur SDXL et un agrandissement jusqu'à ×2. Son API Python permet une intégration isolée sans embarquer ComfyUI. Cela motive le candidat ; cela ne démontre pas un gain sur nos portraits. [Dépôt et formats SesquiLSR](https://github.com/LoganBooker/SesquiLSR).

Le nœud amont sélectionne CUDA ou CPU ; la voie MPS reste un travail de port et de mesure. [Code de sélection du périphérique](https://github.com/LoganBooker/SesquiLSR/blob/main/nodes.py). CD-03 doit notamment vérifier canaux, normalisation, dimensions, dtype et opérations MPS. Une sortie CPU réussie ne vaut pas validation GPU Mac.

**Pas de raccord latent direct SeedVR2 → Sesqui SDXL.** Une chaîne combinée passe par l'image décodée, puis par le VAE SDXL. Son coût et sa perte de reconstruction doivent être mesurés. Aucun entraînement d'un nouvel upscaler SeedVR2 n'entre dans cette première tranche.

Cibles initiales : Apple Silicon/MPS puis Windows 11/NVIDIA sur la RTX 4080 locale. Mac Intel et Windows AMD/Intel restent hors qualification initiale. Un port MLX éventuel vient après un gain visuel établi ; il ne doit pas retarder la première comparaison. Aucun service payant ni GPU loué n'est nécessaire.

## 4. Protocole : mesurer aussi ce qui est inventé

### Corpus et lecture humaine

Préparer 12 portraits réels utilisables dans le projet : 4 de mise au point et 8 de validation réservés, sans identité partagée entre les deux groupes. Prévoir deux strates : 6 références haute résolution dégradées de manière enregistrée et 6 vraies sources basse résolution sans référence. Répartition par strate : 2 pilotes + 4 réservés. Documenter les droits, la provenance, les hashes et les dimensions ; conserver les images localement selon leurs conditions d'usage.

Inclure des cils visibles, des textures de peau variées, plusieurs carnations et âges adultes, lunettes/maquillage, lumière douce et contrastée. Ne pas inventer une diversité que les fichiers disponibles n'offrent pas : les cases manquantes sont des limites du corpus. CD-02 peut commencer par l'inventaire existant ; un manque de photos ne bloque pas les tests techniques du worker.

Chaque comparaison montre l'image entière, puis les mêmes zones yeux/cils et peau à 1:1, extraites **après** inférence plein cadre. Utiliser les zones nommées du comparateur. Ordre A/B masqué et contrebalancé ; autoriser égalité et « impossible à juger ». Consigner séparément :

| Axe | Questions à trancher |
| --- | --- |
| Qualité perçue | Le résultat est-il préférable dans son ensemble ? Les détails ajoutés sont-ils naturels ? |
| Cils | Sont-ils mieux définis sans doubles rangées, traits collés ou changement de forme de l'œil ? |
| Peau | La texture est-elle plausible sans aspect cireux, bruit répétitif ou pores disproportionnés ? |
| Cohérence | Identité, expression, âge apparent, carnation et lumière restent-ils cohérents ? |
| Fidélité | Sur les seuls cas avec référence : que changent PSNR/SSIM/LPIPS et l'inspection de la référence ? |
| Coût | Durée, mémoire, chargement, dimensions et échecs rendent-ils le gain utilisable ? |

Une baisse de PSNR/SSIM ne rejette pas automatiquement la variante créative. Un score sans référence ou un proxy facial ne prouve ni beauté ni identité préservée. Ne pas fusionner ces axes en un score unique. Présenter les deux strates et les cas individuels, y compris les échecs.

### Comparaisons et attribution du gain

CD-03 fixe une géométrie finale commune, initialement ×2, et les transformations exactes avant toute campagne. Comparer d'abord les chaînes partant de la **même source** :

| Bras | Chaîne | Ce qu'il permet de tester |
| --- | --- | --- |
| A | Source → SeedVR2 → taille finale | Référence actuelle |
| B | Source → SD latent ×2 → taille finale | Témoin génératif déjà implémenté |
| C | Source → VAE SDXL → Sesqui ×2 → finition SDXL → décodage | Candidat principal |
| D | Même chaîne que C, interpolation latente bicubique à la place de Sesqui | Contribution du redimensionnement appris, à finition et seed identiques |
| E, pilote seulement | Même chaîne que C, sans finition | Contribution de la passe générative |

Une variante **SeedVR2 puis finition** est un essai conditionnel après ce pilote : source → SeedVR2 à la taille intermédiaire déclarée → décodage → VAE SDXL → Sesqui → finition → décodage. Comparer à un bras de même géométrie sans cette restauration initiale. Elle demande un amendement préenregistré ; ne pas multiplier implicitement les tailles ou les passes, ni la substituer à C après lecture de la validation.

**Orientation acceptée après lecture partielle, 25 septembre :** le [nouveau contrat](preregistrations/2026-09-25-seedvr2-finish.md) teste une variante plus limitée : les sorties SeedVR2 existantes restent à leur taille finale, puis VAE SDXL → finition 0,10 → décodage à taille constante. Aucun Sesqui ni second agrandissement dans cet essai. Quatre sorties candidates et quatre témoins VAE sans diffusion ; seulement quatre paires candidat/SeedVR2 présentées au lecteur. Les huit réservés restent intacts. Le protocole initial et ses résultats ne sont pas réécrits en faveur du nouveau candidat.

Au pilote, limiter la finition à deux intensités définies à l'avance et une seed fixe par cas. CD-08 choisit une configuration globale sur les quatre pilotes et la fige avant ouverture des huit cas réservés. Aucun réglage par visage, sélection du meilleur seed ou effacement d'un échec. Conserver les essais techniques ratés. Une seed commune n'implique pas des pixels identiques entre plateformes.

### Critère de passage proposé

CD-01 préenregistre les règles ; CD-08 fige les paramètres sans consulter les sorties réservées. Pour ouvrir une intégration **expérimentale** : variante préférée globalement sur au moins 6 des 8 portraits réservés, égalités comptées comme non-victoires ; amélioration majoritaire sur les zones cils **et** peau jugeables ; aucun changement majeur d'identité/expression relevé. Publier tous les dénominateurs, les désaccords et le coût. Deux lecteurs indépendants sont visés, dont le propriétaire ; une seule lecture reste un signal pilote et demande une seconde lecture avant admission.

Ce seuil est une règle de décision du projet sur petit échantillon, pas une preuve statistique de supériorité générale. S'il échoue, documenter les conditions prometteuses et préparer, si pertinent, un nouveau protocole ciblé. L'échec d'un checkpoint ou d'un réglage ne réfute pas toute l'approche générative. Les plafonds pratiques de mémoire/durée et les tailles cibles sont fixés en CD-08 avec les mesures pilotes, puis évalués sans changement en validation.

## 5. Lots exécutables, modèle et sortie attendue

S = tâche bornée ; M = plusieurs fichiers ou vérifications ; L = contrat/runtime ou étude. Ce sont des charges relatives, distinctes de l'effort de raisonnement. Le tableau décrit les affectations et dépendances ; [l'état d'exécution](cd/EXECUTION.md) distingue les livraisons réelles et les attentes. CD-01 à CD-05 sont livrés techniquement ; CD-06/07 préparent la lecture des pilotes.

| Lot | Livrable et critère de fin | Agent / effort | Taille | Dépendances |
| --- | --- | --- | --- | --- |
| CD-01 | Préenregistrement : corpus, axes, bulletin humain, règles de passage, procédure de masquage et traitement des données manquantes ; aucun veto créatif fondé sur le seul SSIM | Astra `high` | M | Aucune |
| CD-02 | Inventaire puis manifeste des 12 portraits, droits/hashes, partition pilote/réservé, zones fixes. Inventaire des manques si corpus incomplet ; ne pas marquer le corpus livré sans images | Grok `low` | S–M | Inventaire prêt ; finalisation après CD-01 et disponibilité des images |
| CD-03 | Contrat SDXL/Sesqui : poids/VAE retenus, formats latents, bruit/scheduler, bras A–E et tailles, dtype/device, limites mémoire, erreurs. Faisabilité MPS vérifiée par un smoke minimal avant worker complet | Astra `xhigh` | L | CD-01 |
| CD-04 | Manifeste externe et environnement isolé sur la liste figée, révisions/hashes et licences code/base/VAE/poids séparées ; vérification offline, runbook Mac/Windows | Grok `low` | S | CD-03 |
| CD-05 | Worker persistant Lab conforme au contrat : chargement local, périphérique effectif, géométrie, paramètres/provenance, annulation et erreurs ; tests négatifs de formats/poids et smoke MPS | Sol `high` | L | CD-03, CD-04 |
| CD-06 | Configuration de campagne, export des bras, bulletins A/B et import des votes en réutilisant le Lab ; essais sans GPU, géométrie et masquage vérifiés | Grok `medium` | M | CD-01, CD-03 |
| CD-07 | Exécution des quatre pilotes et témoins, toutes sorties conservées, mémoire/durée et échecs ; rapport factuel sans choisir lui-même le réglage gagnant | Grok `low` | S | CD-02, CD-05, CD-06 |
| CD-08 | Lecture du pilote, choix global des paramètres, plafonds pratiques, bras retenus et amendement daté avant validation ; poursuivre ou arrêter ce candidat avec motifs | Astra `high` | M | CD-07, lecture humaine pilote |
| CD-09 | Campagne réservée puis comparaison humaine masquée ; résultats complets par cas/strate, bundle vérifié et votes séparés des métriques | Grok `low` | M | CD-08 favorable, deux lecteurs disponibles |
| CD-10 | Décision étayée : expérimental, nouvelle étude ciblée ou arrêt du candidat ; cas d'usage admis, limites et contrat des réglages remis à l'intégration | Astra `high` | M | CD-09, lectures humaines |
| CD-11 | Adapter le candidat admis aux capacités/recettes de l'app : configuration sérialisée, disponibilité réelle, reprise, source préservée, erreurs et sortie vérifiée ; tests de contrat | Sol `high` | L | CD-10 favorable, base M18 cohérente |
| CD-12 | Variante « Détails créatifs » dans les surfaces existantes, intensité issue du contrat, comparaison avant/après et ROI ; texte clair « Peut créer des détails absents de l'original » ; tests d'interaction ciblés | Grok `medium` | M | CD-11, contrat CD-10 |
| CD-13 | Qualification Windows RTX 4080 selon runbook : installation, GPU effectif, mêmes cas et réglages, qualité relue, mémoire/durée, annulation et reprise ; preuve distincte du Mac | Grok `low` | M | CD-11, matériel local disponible |
| CD-14 | QA native Mac et Windows des chemins exposés, aide utilisateur, reçus de build et matrice de capacités exacte ; verdict plateforme par plateforme | Grok `low` | M | CD-12, CD-13 pour Windows, qualification M18 pour Mac |

**Répartition : 8 lots Grok, 2 Sol, 4 Astra.** Ce décompte ne prédit pas la part de temps ou de tokens. CD-13 confie à Grok l'exécution d'une qualification bornée ; les corrections GPU complexes reviennent à Sol, les changements de contrat à Astra. Une preuve Windows manquante ne doit pas être présentée comme acquise ; elle peut laisser une expérimentation Mac disponible avec sa portée explicite.

## 6. Remises et intégration progressive

Chaque remise indique : lot, modèle et effort réellement utilisés, fichiers modifiés, état des dépendances, commandes exécutées, preuves, limites et prochain lot prêt. Les contrats Astra fournissent à Grok les champs, valeurs autorisées, erreurs attendues et commandes de vérification ; Grok n'a pas à redécouvrir l'architecture.

Réutiliser [le prototype latent](latent-x2-lab.md), les sessions du Lab, les manifestes externes, le comparateur et les bundles de preuves. Rester hors catalogue produit jusqu'à CD-10. Garder les environnements lourds isolés du cœur ; épingler les assets avant les campagnes. Une seule inférence lourde à la fois sur le Mac.

CD-11/12 réutilisent l'interface actuelle : aucune valeur d'intensité arbitraire, aucun téléchargement implicite, aucun repli silencieux de moteur ou de périphérique. Les métadonnées du résultat enregistrent la recette effective et son intention créative. Le premier périmètre est le RGB 8 bits ; alpha, HDR et 16 bits doivent être refusés ou explicitement qualifiés avant exposition. Pas de conversion silencieuse pour faire réussir un cas.

Validation proportionnée : liens et cohérence pour les docs ; tests ciblés pour scripts/UI ; contrats et smokes locaux pour le worker ; gate complet avant remise de code intégrée et build, sans répéter une campagne lourde pour une retouche de texte. Ne pas modifier le bloc généré de `STATUS.md` pour déclarer ces nouveaux lots terminés.

**Décision du 26 septembre : les quatre votes humains sont importés ; SeedVR2 seul gagne 4/4 sur ensemble, cils et peau.** La finition SDXL 0,10 est arrêtée : aucun calcul réservé, aucune intégration de ce candidat, aucun questionnaire supplémentaire requis. [Décision et dénominateurs](cd/CD-08-finish-decision.md). La finalisation de l’app Lanczos + SeedVR2 existante reprend la priorité. Grok 4.7 `low` a rédigé la fiche sur contrat fixé ; le parent a réalisé le contrat, le worker et ses contrôles. [Résultats techniques, QA et gate complet](cd/CD-08-finish-results.md), [fiche Grok](cd/CD-08-finish-brief.md), [reçu du modèle effectif](cd/evidence/CD-08-finish-grok.json). Les affectations Sol/Astra du tableau ne sont pas des attestations du modèle effectif de la tâche principale. Aucun entraînement ni nouvelle admission app.
