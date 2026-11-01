# Index de la documentation

Lecture courte : utilisateur d’abord, puis développeur. Les pages historiques restent
accessibles ; elles ne déterminent plus le prochain lot.

## Utilisateur

| Document | Contenu |
| --- | --- |
| [Livraison locale Mac du 26 septembre](releases/2026-09-26/RELEASE.md) | Paquet actuel, archive, contrôles natifs, hashes et limites de distribution |
| [Notice courte du paquet](releases/2026-09-26/NOTICE.md) | Premier résultat, réouverture, fichiers 16 bits et installation séparée de SeedVR2 |
| [Guide utilisateur](GUIDE_UTILISATEUR.md) | Premier résultat sans terminal ; cils vs Lanczos ; résultat ≠ preuve ≠ aperçu ≠ poids ; reprise, cache, modèles |
| [app/README.md](../app/README.md) | Périmètre de l’app macOS, permissions, build local |
| [PRODUCT.md](../PRODUCT.md) | Engagements produit déjà décidés |
| [Matrice de release (préparation)](RELEASE_MATRIX_PREP_2026-09-08.md) | Versions, architectures et chemins qualifiés — sans publication |
| [Reçu G19](G19_BUILD_RECEIPT_2026-09-09.md) | Build Mac local arm64, hashes, signature ad hoc, pas de publication |
| [Runbook G20](G20_NATIVE_QA_RUNBOOK_2026-09-09.md) | Gestes natifs 8 bits puis TIFF16 sur le paquet G19 |
| [Session G20 (partielle)](G20_NATIVE_QA_2026-09-10.md) | Ouverture réelle du `.app` le 10 septembre ; pas de livrable |
| [Session G20 11 sept. (partielle)](G20_NATIVE_QA_2026-09-11.md) | Livrable natif 8 bits 320×240 ; TIFF16 chargé puis échec JSON `batch_id` |
| [G25 install / désinstall](G25_INSTALL_UNINSTALL_2026-09-11.md) | Carte des données, retrait de l’app sans toucher aux livrables, signature ad hoc ; pas de notarisation |

## Développeur — reprise active

| Document | Contenu |
| --- | --- |
| [ROADMAP.md](../ROADMAP.md) | **Seule roadmap active** : état, sous-lots R16, IA/effort, critères de sortie, dépendances, clos et backlog Lab |
| [Handoff Codex R16](HANDOFF_CODEX_R16_2026-10-16.md) | Procédures R16 ; reprise des sous-lots Grok par Codex autorisée le 17 octobre |
| [Bilan et proposition de roadmap du 31 octobre](BILAN_APP_2026-10-31.md) | Adoptée le 1er novembre : livrer `0.2.0` après R16-05b, geler le paquet pendant l’attente, lots R17 de maintenance, recherche R16-07/08 en attente explicite |
| [Bilan pour Claude du 28 octobre](BILAN_APP_POUR_CLAUDE_2026-10-28.md) | Sources et paquets distingués, BigTIFF reproduit, bugs corrigés, contrôles rejoués et qualification restante |
| [Candidate du 28 octobre](releases/2026-10-28-candidate/RELEASE.md) | `8e5836b`, `0.2.0` : gate vert, build signé, identité concordante, rejeu R16-05 au niveau du helper ; gestes de fenêtre à rejouer |
| [R17-03 — évaluation des dépendances](r17/R17-03.md) | Terminé sur une branche non fusionnée : Pillow 13 et typer 0.27.3 adoptables, BigTIFF big-endian toujours illisible, lock ≠ venv livré ; [reçu](r17/R17-03-evaluation.json) |
| [R17-01 — build de candidate reproductible](r17/R17-01.md) | Terminé : pilote `build-candidate.sh` suivi, contournement Rust consigné dans le reçu, build à blanc de `8e5836b` avec écarts expliqués ; [reçu](r17/R17-01-rebuild.json) |
| [R16-09b — refus BigTIFF big-endian](r16/R16-09b.md) | Terminé côté sources : refus 8/16 bits avant aperçu, file et lancement, code `input.unsupported-tiff-variant`, fixtures rejouées |
| [R16-09a — identification des paquets](r16/R16-09a.md) | Terminé côté sources : `0.2.0`, révision et date injectées, ligne Application, export support v2 ; reçus exercés à la prochaine candidate |
| [R16-09 — proposition adoptée le 28 octobre](audits/2026-10-28/PROPOSITION_R16-09.md) | Option A : identification visible des paquets et BigTIFF big-endian rattachés en fin de table, critères et choix de candidate |
| [R16-01a — inventaire et commits](r16/R16-01a.md) | 233 chemins classés, exclusion Vitest, dépendances et plan de versionnement ; reçu IA et contrôles |
| [R16-01b — versionnement et livraison](r16/R16-01b.md) | Commits locaux par thème, gate complet vert, 688 empreintes rattachées et captures privées conservées hors Git |
| [R16-02a — durée persistée](r16/R16-02a.md) | Terminé : durée persistée, gate complet, helper et 27 UI verts ; remise finale et historique des diagnostics |
| [R16-02b — bundle différé](r16/R16-02b.md) | Entrée sous 500 kB, dialogues différés et reprise après échec ; 283 tests frontend et 29 UI verts |
| [R16-03a — contrat SeedVR2](r16/R16-03a.md) | Mode B choisi : installation depuis l’app avec Python autonome ; réalisation et preuves remises en R16-03b |
| [R16-03b — runtime SeedVR2 qualifié](r16/R16-03b.md) | Licences acceptées, installation réelle, sélection Tauri release et Metal vérifiés sans poids ; preuves et prompt UI Grok |
| [R16-03c — installation guidée](r16/R16-03c.md) | Runtime, hôte et poids distincts ; licences, reprise, retrait et 38 UI verts ; qualification native restante |
| [R16-04a — protocole de performance](r16/R16-04a.md) | Baseline 1K/2K/4K préenregistrée ; frontières de mesure, budgets et règle du p95 |
| [R16-04b — exécution initiale](r16/R16-04b.md) | Journaux durables et RSS ; Lanczos complet, SeedVR2 interrompu par pression globale ; cas manquants conservés |
| [R16-04c — conclusions de performance](r16/R16-04c.md) | Six dispositions, p50 descriptifs Lanczos, SeedVR2 non estimé et aucune nouvelle limite produit |
| [R16-05a — candidate locale](r16/R16-05a.md) | Build signé sur `86b1193`, snapshot, reçus finaux et helper portable ; aucune nouvelle livraison utilisateur |
| [R16-05b — qualification partielle](r16/R16-05b.md) | Trois sorties CPU natives, durées et dialogues vérifiés ; cas humains et premier SeedVR2 non testés ; [matrice](r16/R16-05-matrice.md) |
| [R16-05 — gestes à rejouer sur `8e5836b`](r16/R16-05-gestes-8e5836b.md) | Liste à cocher des onze cas de la fenêtre, avec l’attendu de chacun, pour le propriétaire |
| [R16-05c — test formatif préparé](r16/R16-05c.md) | Consigne et fiche pour cinq personnes ; zéro séance réalisée, objectif 4/5 sans aide |
| [R16-06a — frontières Rust](r16/R16-06a.md) | Contrat d’extraction image/crop, enveloppes et exécution ; IPC et tests réels conservés |
| [R16-06b — extraction image/crop](r16/R16-06b.md) | Déplacement borné, corps et IPC conservés ; 110 Rust et 276 frontend verts |
| [R16-06c — extraction des enveloppes et records](r16/R16-06c.md) | Déplacement borné, corps et IPC conservés ; 110 Rust et 276 frontend verts |
| [R16-06d — exécution et validation intégrée](r16/R16-06d.md) | Registre unique et processus extraits ; gate complet, 27 UI, helper 8/16 bits et sélection release/Metal verts |
| [R16-07a — candidat unique préenregistré](r16/R16-07a.md) | Nomos existant, manifeste Lab épinglé, corpus cils/logo/mots et mires figés ; smoke technique distinct de l’admission A05 |
| [R16-07b — smoke MPS](r16/R16-07b.md) | Trois sessions auditées et ZIP vérifiés, ×4/×2 et refus ; aucune admission qualité |
| [R16-07c — campagne en attente](r16/R16-07c.md) | Matériel et runbook prêts ; contrôle, transcriptions des cellules et revue humaine manquants |
| [R16-07d — décision non close](r16/R16-07d.md) | Preuves insuffisantes actuellement ; A05 et R4 inchangés, aucun nouveau slot produit |
| [R16-08a — glyphes et deux passes](r16/R16-08a.md) | Deux contrats inchangés, données présentes/manquantes rapprochées ; S6 ouvert et HY-25 sans sessions |
| [R16-08b/c — annexe d’exécution](r16/R16-08bc-annexe-execution.md) | Corpus et géométries communs, 66 cas glyphes sur onze seeds, deux bras HY-25, budgets et gardes figés avant inférence ; aucune lecture humaine |
| [R16-08b — ancres et arrêt conservé](r16/R16-08b.md) | Six ancres CPU auditées, première seed interrompue pour pression globale ; zéro seed complète, S6 ouvert |
| [R16-08c — deux passes non exécutées](r16/R16-08c.md) | Quatre cas et chaîne préparés ; douze étapes non exécutées après arrêt, aucun temps ni vote inventé |
| [R16-08d — constats séparés](r16/R16-08d.md) | Études ouvertes, tableau Lanczos seul et HY-25 preuves insuffisantes |
| [Exécution détails créatifs](cd/EXECUTION.md) | Worker MPS, poids vérifiés, campagne pilote, lecteur Grok ; preuves et dépendances réelles |
| [Corpus public cils/peau](cd/CD-02-public-corpus.md) | 12 portraits, droits, quatre pilotes/huit réservés, crops/ROI et vérification locale ; aucun gain de qualité encore mesuré |
| [Worker SDXL/Sesqui](cd/CD-05-worker.md) | Chaîne complète MPS jusqu’à 1024², bras C/D/E, annulation et limites techniques |
| [Campagne et lecteur local](cd/CD-06-campaign.md) | 28 sorties pilotes, 32 paires par lecteur, export et import immuable des votes ; images locales |
| [Bilan partiel du pilote](cd/CD-08-partial-pilot.md) | Dix fiches conservées, arrêt pour charge de lecture ; recette initiale suspendue |
| [SeedVR2 puis finition légère](cd/CD-08-finish-results.md) | Huit runs à taille constante et témoin VAE ; historique technique, décision négative liée en tête |
| [Décision sur la finition légère](cd/CD-08-finish-decision.md) | Quatre votes humains importés : SeedVR2 seul préféré 4/4 ; recette SDXL arrêtée, finalisation de l'app existante |
| [Bilan SD latent ×2](benchmarks/2026-09-20-latent-x2.md) | Premier essai synthétique MPS ; portée corrigée le 25 septembre, intérêt créatif sur portraits réels encore non évalué |
| [Guide Lab latent ×2](latent-x2-lab.md) | Prototype existant, environnement isolé et reproduction |
| [Bilan applicatif du 18 septembre](BILAN_APP_2026-09-18.md) | État du code et du paquet distingués, cinq captures natives, tests rejoués et limites |
| [M18-01](m18/M18-01.md) | Gate complet vert (244 TS, 97 Rust, 1120 pytest) |
| [M18-01a](m18/M18-01a.md) | Ruff `zip(..., strict=True)` et formatage borné |
| [M18-02](m18/M18-02.md) | Candidate arm64, reçu de hashes après signature ; helper 16 bits ; UI native partielle |
| [M18-03](m18/M18-03.md) | Cycle asynchrone des crops master ; lint frontend |
| [M18-04](m18/M18-04.md) | Audition : ROI visible, compteur candidats, garde terminale |
| [M18-05](m18/M18-05.md) | Réglages repliés après résultat Simple |
| [M18-06](m18/M18-06.md) | Résumé destination/compte près du lancement de file |
| [M18-07a](m18/M18-07a.md) | Bibliothèque : résultat et source d’abord |
| [M18-07b](m18/M18-07b.md) | Modèles : Lanczos inclus ; prêt ≠ fichier présent |
| [M18-08](m18/M18-08.md) | Candidate `e8a87d90…` ; helper + **clics natifs 8/16 bits** |
| [M18-08 native](m18/M18-08-native.md) | Gestes NSOpenPanel 8 bits et TIFF16 uint16 |
| [Validation du 17–18 septembre](audits/2026-09-17/VALIDATION.md) | Commandes et logs de la nouvelle revue |
| [Plan Grok du 13 septembre](audits/2026-09-13/PLAN_GROK.md) | Ordre R13, bugs reproduits, critères d’acceptation et prompt prêt à transmettre |
| [État de l’art et audit du 13 septembre](audits/2026-09-13/AUDIT.md) | Comparatifs officiels, revue du code et du paquet G19, captures actuelles, résultats de tests |
| [HANDOFF_GROK.md](../HANDOFF_GROK.md) | Mandat Grok, contraintes et format de remise ; l'ordre vient de ROADMAP.md |
| [Bilan applicatif](BILAN_APP_2026-09-08.md) | Défauts B01–B11 |
| [Relevé de validation du bilan](VALIDATION_BILAN_2026-09-08.md) | Tests du 8 septembre 2026 |
| [Baseline G00](VALIDATION_G00_2026-09-08.md) | Rejeu isolé des échecs Rust |
| [Protocole Grok](../.grok/skills/upscale-lab-protocol/SKILL.md) | Preuves, licences, isolation ; desktop existant autorisé |

## Contrats de la tranche actuelle

- [docs/r5-per-image-contract.md](r5-per-image-contract.md)
- [docs/a02-effective-plan.md](a02-effective-plan.md)
- [docs/precision-contract.md](precision-contract.md)
- [docs/native16-conversion.md](native16-conversion.md)
- [docs/color-pipeline.md](color-pipeline.md)
- [docs/multiple-deliveries.md](multiple-deliveries.md)
- [docs/a05-conservative-corpus.md](a05-conservative-corpus.md)
- [docs/a05-conservative-decision.md](a05-conservative-decision.md)
- [docs/hy11-pisa-lambda-grid.md](hy11-pisa-lambda-grid.md)
- [docs/hy25-seedvr2-2x2-vs-4x.md](hy25-seedvr2-2x2-vs-4x.md)
- [docs/hy14-s6-glyph-hardening.md](hy14-s6-glyph-hardening.md)

## Histoire (ne plus exécuter comme plan actif)

- [Roadmap produit M18 du 18 septembre](ROADMAP_APP_2026-09-18.md) — contrats M18-01 à M18-11
- [Handoff guidé Grok M18](HANDOFF_GROK_M18_2026-09-18.md) — procédures techniques M18
- [Roadmap détails créatifs du 25 septembre](ROADMAP_CREATIVE_DETAIL_2026-09-25.md) — lots CD-01 à CD-14
- [Roadmap hybride cils / texte](ROADMAP_HYBRID_DETAIL_2026-09-15.md) — lots HY
- [Roadmap Astra / Grok](ROADMAP_ASTRA_GROK_2026-09-08.md) — lots A00–A09 et G00–G28
- [docs/archive/ROADMAP_M0-M5.md](archive/ROADMAP_M0-M5.md) — checklists M0–M5
- [docs/ROADMAP_EXECUTION_2026H2.md](ROADMAP_EXECUTION_2026H2.md) et [docs/NEXT_GOAL_LUNA_SOL.md](NEXT_GOAL_LUNA_SOL.md)
- [docs/ROADMAP_TERRA_LUNA.md](ROADMAP_TERRA_LUNA.md) et `docs/roadmap-state.yaml`
- [docs/ROADMAP_AI_EFFORT_MACOS_LINUX.md](ROADMAP_AI_EFFORT_MACOS_LINUX.md)
- [docs/archive/HANDOFF_GROK_2026-09-08_AVANT_BILAN.md](archive/HANDOFF_GROK_2026-09-08_AVANT_BILAN.md)
