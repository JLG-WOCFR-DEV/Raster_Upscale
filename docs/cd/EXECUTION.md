# Détails créatifs — état d'exécution

Actualisé : 26 septembre 2026. [Roadmap](../ROADMAP_CREATIVE_DETAIL_2026-09-25.md).

| Lot | État constaté | Preuve / prochaine action |
| --- | --- | --- |
| CD-01 | Livré : protocole, pas campagne | [Préenregistrement](../preregistrations/2026-09-25-creative-detail.md), 4 pilotes/8 réservés, votes et seuils |
| CD-02 | Corpus public livré et vérifié | [Corpus et droits](CD-02-public-corpus.md), [reçu](evidence/CD-02-corpus-validation.json). Douze portraits, quatre pilotes/huit réservés, pixels et intégrité vérifiés ; aucune inférence |
| CD-03 | Contrat et smoke d'opérateurs livrés | [Contrat](CD-03-sdxl-sesqui-contract.md), MPS réel fp32 sans fallback. Ne vaut pas chaîne complète |
| CD-04 | Manifeste et runbook Grok livrés, schéma vérifié | [Assets](CD-04-assets.md), [reçu](evidence/CD-04-manifest-validation.json). 26 assets, 13 891 219 197 octets acquis et hashés localement ; environnement dédié installé, `pip check` réussi. [Reçu local](evidence/CD-04-assets-local.json) |
| CD-05 | Worker livré, smokes MPS réussis | [Contrat effectif et mesures](CD-05-worker.md), sorties synthétiques jusqu’à 1024², C/D/E, reuse et annulation ; hors app |
| CD-06 | Plan, runner et deux lecteurs locaux livrés | [Campagne](CD-06-campaign.md), 28 lignes pilotes. Grok `grok-4.7-build`, effort demandé `medium` pour le plan et le lecteur, contrôles parent, puis corrections parent |
| CD-07 | 28/28 sorties pilotes réussies | [Reçu par cas](evidence/CD-07-pilots.json), [bilan](CD-07-pilots.md). Deux lecteurs locaux de 32 paires |
| CD-08 | Bilan partiel ; admission de la recette suspendue | [Dix fiches humaines sur quatre pilotes](CD-08-partial-pilot.md), arrêt pour charge de lecture. SeedVR2 préféré dans les cinq comparaisons directes observées, sur trois portraits. Aucune intensité définitivement retenue |
| CD-08, nouvel essai | Lecture terminée : candidat arrêté | [Décision du 26 septembre](CD-08-finish-decision.md). SeedVR2 seul préféré 4/4 sur ensemble, cils et peau ; votes verrouillés importés. Pas d'intégration de la finition SDXL |
| CD-09 à CD-14 | Non ouverts pour les recettes arrêtées | Leur condition d’admission favorable n’est pas satisfaite. Toute nouvelle recette exige une nouvelle décision ; aucune lecture ni qualification Windows de ces candidats rejetés à lancer. |

## Modèles réellement exécutés

CLI Grok 1.0.41, authentification grok.com. CD-02 inventaire et CD-04 ont terminé avec `stopReason=end_turn`, modèle `grok-4.7-build-fast` : [reçu CD-02](evidence/CD-02-grok-execution.json), [reçu CD-04](evidence/CD-04-grok-execution.json). Effort fournisseur par défaut, non explicitement fixé. Le préparateur du corpus a aussi terminé avec ce même modèle ([reçu](evidence/CD-02-public-grok-execution.json)), puis a été corrigé et vérifié par le parent. Pour les lots suivants, la roadmap retient désormais Grok 4.7 `low`, ou `medium` pour scripts/UI : les niveaux sont documentés par xAI ; Fast est une accélération, pas un modèle moins coûteux. Le parent effectue les contrôles et l'inspection des sources ; Grok ne reçoit que documents, code et métadonnées, jamais les images ni secrets.

L'autorisation explicite du propriétaire a levé le blocage initial de transmission. Les écritures Grok sont autorisées par fichier, sans accès shell ni modification des permissions globales. Les premières tentatives annulées sont historiques, pas des lots encore actifs.

CD-01/03, le worker CD-05 et les contrôles ont été produits par la tâche Codex principale. Astra `high`/`xhigh` reste l'affectation prévue, mais son modèle/effort effectif n'est pas attesté par un reçu. Sol n'est pas crédité d'un travail non exécuté.

## Vérifications terminées

- Nouveau prototype de finition à taille constante : [gate complet réussi](evidence/CD-08-finish-source-gate.json), 1 181 Python, 275 frontend, 98 Rust, couverture 82,89 %, code 0. 49 tests ciblés, Ruff/mypy et [lecteur réel de quatre paires vérifié](evidence/CD-08-finish-reader.json), sans saisie de vote. [Huit runs portraits](evidence/CD-08-finish-pilots.json) et [deux smokes synthétiques](evidence/CD-08-finish-smoke.json) réussis ; aucun gain visuel encore déclaré.
- Nouveau gate complet avec le worker : 1 153 Python, 275 frontend, 98 Rust, couverture 83 %, code 0. [Reçu](evidence/CD-source-gate-r2.json). Les scripts de campagne/lecture ajoutés pendant ce gate ont 34 tests ciblés (21 worker, 3 runner, 10 lecteur/import), Ruff, et une QA Chromium distincte avec pixels synthétiques.
- Chaîne MPS complète C/D jusqu’à 1024², E sans débruiteur, reuse et annulation réels : [reçu](evidence/CD-05-mps-smokes.json).
- Lecteur Grok terminé `end_turn`, modèle effectif `grok-4.7-build`, effort demandé `medium` : [reçu CLI](evidence/CD-06-reader-grok-execution.json). Parent : corrections, masquage, pixel crops et [QA navigateur](evidence/CD-06-reader-validation.json). Aucun vote réel.

- Sesqui : deux tailles de latents aléatoires, MPS fp32, comparaison CPU, sorties finies, géométrie ×2. [Reçu final](evidence/CD-03-sesqui-mps-r2.json).
- Refus : fallback CPU activé, reçu existant, code altéré avant import. [Résultat](evidence/CD-03-smoke-guards.json).
- Frontière Diffusers : latents quatre canaux déjà normalisés, bruit ajouté une fois, six/dix pas réels. [Résultat sans poids SDXL](evidence/CD-03-diffusers-latent-boundary.json).
- Manifeste CD-04 accepté par `ModelManifest` ; les 26 chemins, tailles et SHA-256 concordent avec les relevés SDXL/Sesqui. Le reçu initial était déclaratif ; le [reçu local CD-04](evidence/CD-04-assets-local.json) vérifie depuis les octets des 26 fichiers.
- Gate complet `scripts/check-local.sh` terminé avec code 0 et `Local validation passed.` : 275 tests frontend, 98 Rust, 1 132 Python réussis, 2 Python ignorés. [Reçu](evidence/CD-source-gate.json). Ancien gate de préparation du corpus, antérieur au worker ; remplacé pour celui-ci par le reçu r2 ci-dessus. Sessions `29686` (gate), `20176` (Grok CD-04) terminées : ne pas reprendre ni relancer ces handles.

Les 28 sorties pilotes sont terminées et vérifiées ; leurs fichiers restent locaux. Dix préférences humaines ont été relevées après demande d'arrêt pour charge de lecture ; voir le bilan partiel CD-08. Aucune inférence Windows ni admission produit. Les huit cas réservés restent sans sortie de modèle. Le statut SeedVR2 est non qualifié uniquement à cause du cache Metal système non isolable par MLX ; poids et code sont vérifiés. Ce motif est conservé.

## Suite

1. Conserver les dix réponses et le bilan provisoire CD-08. La clé a été consultée après l'amendement explicite pour charge de lecture ; ce relevé n'est pas un import complet à deux lecteurs.
2. Les quatre votes du nouvel essai sont importés : SeedVR2 seul gagne 4/4 ; arrêter F selon le contrat. Aucun autre questionnaire ni calcul réservé n'est nécessaire pour cette décision. Candidate Mac livrée sur Lanczos et SeedVR2 existants : [paquet, gate et QA native](../releases/2026-09-26/RELEASE.md).
3. Une éventuelle nouvelle recherche devra figer une autre recette avant calcul. CD-09 à CD-14 ne sont pas exécutés pour les candidats arrêtés ; aucune admission de ces finitions n'est revendiquée.

Le blocage historique de lecture est résolu. La décision négative et la livraison locale sont archivées ; [audit de clôture](../releases/2026-09-26/completion-audit.json). Les qualifications non réalisées restent explicitement exclues des annonces.
