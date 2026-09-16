# Index de la documentation

Lecture courte : utilisateur d’abord, puis développeur. Les pages historiques restent
accessibles ; elles ne déterminent plus le prochain lot.

## Utilisateur

| Document | Contenu |
| --- | --- |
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
| [Plan Grok du 13 septembre](audits/2026-09-13/PLAN_GROK.md) | Ordre R13, bugs reproduits, critères d’acceptation et prompt prêt à transmettre |
| [État de l’art et audit du 13 septembre](audits/2026-09-13/AUDIT.md) | Comparatifs officiels, revue du code et du paquet G19, captures actuelles, résultats de tests |
| [HANDOFF_GROK.md](../HANDOFF_GROK.md) | Mandat Grok, ordre des lots, format de remise |
| [Roadmap Astra / Grok](ROADMAP_ASTRA_GROK_2026-09-08.md) | Lots A00–A09 et G00–G28 |
| [Roadmap hybride cils / texte](ROADMAP_HYBRID_DETAIL_2026-09-15.md) | Feuille satellite 15–16 sept. 2026 : HY-A puis craft local HY-I ; ne réordonne pas H0–H2 ; pas de prior Clarity |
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

## Histoire (ne plus exécuter comme plan actif)

- [ROADMAP.md](../ROADMAP.md) — pointeur vers la roadmap active, puis séquences M0–M5
- [docs/ROADMAP_TERRA_LUNA.md](ROADMAP_TERRA_LUNA.md) et `docs/roadmap-state.yaml`
- [docs/ROADMAP_AI_EFFORT_MACOS_LINUX.md](ROADMAP_AI_EFFORT_MACOS_LINUX.md)
- [docs/archive/HANDOFF_GROK_2026-09-08_AVANT_BILAN.md](archive/HANDOFF_GROK_2026-09-08_AVANT_BILAN.md)
