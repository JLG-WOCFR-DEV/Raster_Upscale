# R16-01a Inventaire détaillé avant versionnement

Inventaire initial : 233 chemins (58 modifiés, 175 non suivis), HEAD `574b2a0`.
Deux documents du propriétaire apparus pendant le lot sont recensés séparément.
Les tailles sont celles du relevé initial en octets ; les empreintes et flags
figurent dans le [registre JSON](R16-01a-inventory.json). Le [plan de commits](R16-01a.md)
décrit les groupes et les vérifications avant staging.

| État | Chemin | Octets | Thème | Dépendances du groupe |
| --- | --- | ---: | --- | --- |
| ` M` | `.grok/skills/upscale-lab-protocol/SKILL.md` | 6699 | C09-DOCS | C08-PREUVES |
| ` M` | `HANDOFF_GROK.md` | 29512 | C09-DOCS | C08-PREUVES |
| ` M` | `README.md` | 17868 | C09-DOCS | C08-PREUVES |
| ` M` | `ROADMAP.md` | 14690 | C09-DOCS | C08-PREUVES |
| ` M` | `STATUS.md` | 78500 | C09-DOCS | C08-PREUVES |
| ` M` | `app/src-tauri/src/upscale.rs` | 438059 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/FirstRunGuide.tsx` | 8577 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/evidence/EvidenceLibraryScreen.tsx` | 29014 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/evidence/libraryView.ts` | 1667 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/models/ModelManagerScreen.tsx` | 24247 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/models/catalog.ts` | 3222 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/upscale/AuditionDialog.tsx` | 39557 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/upscale/BatchQueuePane.tsx` | 38965 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/upscale/BatchQueueSidebar.tsx` | 14742 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/upscale/ComparisonViewer.tsx` | 15937 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/upscale/ImageInspectorViewport.tsx` | 12525 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/upscale/UpscalePresetPicker.tsx` | 5404 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/upscale/UpscaleScreen.tsx` | 39870 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/upscale/UpscaleSettings.tsx` | 29530 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/upscale/VariantComparisonDialog.tsx` | 16444 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/upscale/batchQueueView.ts` | 1746 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/upscale/format.ts` | 4709 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/upscale/imageInspector.ts` | 5830 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/upscale/masterCrop.ts` | 6490 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/upscale/presets.ts` | 3529 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/upscale/types.ts` | 13141 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/upscale/upscaleStyles.ts` | 33026 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/upscale/useAudition.ts` | 7185 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/upscale/useMasterCrops.ts` | 2071 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/upscale/useNamedComparisonRois.ts` | 5514 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/src/upscale/useVariantComparison.ts` | 8185 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/tests/batch-queue.test.ts` | 1082 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/tests/e2e/library.spec.ts` | 11006 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/tests/e2e/models.spec.ts` | 21706 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/tests/e2e/queue.spec.ts` | 9263 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/tests/e2e/upscale.spec.ts` | 92907 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/tests/evidence-library-view.test.ts` | 1755 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/tests/image-inspector.test.ts` | 3248 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/tests/master-crop.test.ts` | 4415 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/tests/model-catalog.test.ts` | 5335 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `app/tests/upscale-presets.test.ts` | 4118 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `docs/CLI_REFERENCE.md` | 49921 | C02-M18 | C01-EXCLUSIONS |
| ` M` | `docs/INDEX.md` | 7038 | C09-DOCS | C08-PREUVES |
| ` M` | `docs/NEXT_GOAL_LUNA_SOL.md` | 11598 | C09-DOCS | C08-PREUVES |
| ` M` | `docs/ROADMAP_AI_EFFORT_MACOS_LINUX.md` | 50045 | C09-DOCS | C08-PREUVES |
| ` M` | `docs/ROADMAP_ASTRA_GROK_2026-09-08.md` | 49453 | C09-DOCS | C08-PREUVES |
| ` M` | `docs/ROADMAP_EXECUTION_2026H2.md` | 56676 | C09-DOCS | C08-PREUVES |
| ` M` | `docs/ROADMAP_HYBRID_DETAIL_2026-09-15.md` | 31083 | C09-DOCS | C08-PREUVES |
| ` M` | `docs/ROADMAP_TERRA_LUNA.md` | 37840 | C09-DOCS | C08-PREUVES |
| ` M` | `docs/STATE_OF_THE_ART_2026.md` | 24517 | C04-HY25 | C01-EXCLUSIONS |
| ` M` | `docs/benchmarks/hallucination-charts-v1.md` | 3021 | C03-HY14 | C01-EXCLUSIONS |
| ` M` | `docs/competitive-landscape.md` | 9631 | C04-HY25 | C01-EXCLUSIONS |
| ` M` | `docs/glyph-hallucination.md` | 1759 | C03-HY14 | C01-EXCLUSIONS |
| ` M` | `scripts/evaluate_glyph_hallucination.py` | 5587 | C03-HY14 | C01-EXCLUSIONS |
| ` M` | `scripts/macos/build-app.sh` | 5626 | C07-PACKAGING | C02-M18 |
| ` M` | `src/raster_upscale/campaign/runner.py` | 14119 | C04-HY25 | C01-EXCLUSIONS |
| ` M` | `src/raster_upscale/hallucination/chart.py` | 6183 | C03-HY14 | C01-EXCLUSIONS |
| ` M` | `src/raster_upscale/planning/preflight.py` | 41324 | C02-M18 | C01-EXCLUSIONS |
| `??` | `app/src/upscale/auditionProgress.ts` | 1425 | C02-M18 | C01-EXCLUSIONS |
| `??` | `app/src/upscale/createdFileFacts.ts` | 1560 | C02-M18 | C01-EXCLUSIONS |
| `??` | `app/src/upscale/failureAction.ts` | 1714 | C02-M18 | C01-EXCLUSIONS |
| `??` | `app/src/upscale/launchBrief.ts` | 3455 | C02-M18 | C01-EXCLUSIONS |
| `??` | `app/src/upscale/masterCropSession.ts` | 3609 | C02-M18 | C01-EXCLUSIONS |
| `??` | `app/src/upscale/sourceFrames.ts` | 2066 | C02-M18 | C01-EXCLUSIONS |
| `??` | `app/tests/audition-progress.test.ts` | 3539 | C02-M18 | C01-EXCLUSIONS |
| `??` | `app/tests/created-file-facts.test.ts` | 2028 | C02-M18 | C01-EXCLUSIONS |
| `??` | `app/tests/failure-action.test.ts` | 1555 | C02-M18 | C01-EXCLUSIONS |
| `??` | `app/tests/launch-brief.test.ts` | 3266 | C02-M18 | C01-EXCLUSIONS |
| `??` | `app/tests/master-crop-session.test.ts` | 12766 | C02-M18 | C01-EXCLUSIONS |
| `??` | `app/tests/source-frames.test.ts` | 2469 | C02-M18 | C01-EXCLUSIONS |
| `??` | `campaigns/creative-detail-pilot-v1.json` | 7766 | C06-CD | C05-LATENT |
| `??` | `campaigns/hy25-seedvr2-2x2-vs-4x-v1.yaml` | 2240 | C04-HY25 | C01-EXCLUSIONS |
| `??` | `docs/BILAN_APP_2026-09-18.md` | 14365 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/HANDOFF_GROK_M18_2026-09-18.md` | 31442 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/ROADMAP_APP_2026-09-18.md` | 16031 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/ROADMAP_CREATIVE_DETAIL_2026-09-25.md` | 19644 | C06-CD | C05-LATENT |
| `??` | `docs/archive/ROADMAP_M0-M5.md` | 9427 | C09-DOCS | C08-PREUVES |
| `??` | `docs/audits/2026-09-17/VALIDATION.md` | 1603 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/audits/2026-09-17/logs/bundle-comparison-stderr.log` | 0 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/audits/2026-09-17/logs/bundle-comparison.json` | 1978 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/audits/2026-09-17/logs/cli-repro.log` | 77 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/audits/2026-09-17/logs/frontend-build.log` | 1685 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/audits/2026-09-17/logs/frontend-check.log` | 1007 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/audits/2026-09-17/logs/frontend-format.log` | 402 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/audits/2026-09-17/logs/frontend-tests.log` | 312 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/audits/2026-09-17/logs/python-targeted.log` | 2329 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/audits/2026-09-17/logs/rust-tests.log` | 8754 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/audits/2026-09-17/logs/source-gate.log` | 924 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/audits/2026-09-17/screenshots/01-accueil-paquet.png` | 74997 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/audits/2026-09-17/screenshots/02-resultat-paquet.png` | 109651 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/audits/2026-09-17/screenshots/03-file-paquet.png` | 102898 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/audits/2026-09-17/screenshots/04-bibliotheque-paquet.png` | 46515 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/audits/2026-09-17/screenshots/05-modeles-paquet.png` | 100790 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/benchmarks/2026-09-20-latent-x2.md` | 4998 | C05-LATENT | C01-EXCLUSIONS |
| `??` | `docs/cd/CD-02-inventory.md` | 11825 | C06-CD | C05-LATENT |
| `??` | `docs/cd/CD-02-public-corpus.md` | 5600 | C06-CD | C05-LATENT |
| `??` | `docs/cd/CD-03-sdxl-sesqui-contract.md` | 11596 | C06-CD | C05-LATENT |
| `??` | `docs/cd/CD-04-assets.md` | 17839 | C06-CD | C05-LATENT |
| `??` | `docs/cd/CD-05-worker.md` | 3292 | C06-CD | C05-LATENT |
| `??` | `docs/cd/CD-06-campaign.md` | 8139 | C06-CD | C05-LATENT |
| `??` | `docs/cd/CD-07-pilots.md` | 3590 | C06-CD | C05-LATENT |
| `??` | `docs/cd/CD-08-finish-brief.md` | 1569 | C06-CD | C05-LATENT |
| `??` | `docs/cd/CD-08-finish-decision.md` | 1556 | C06-CD | C05-LATENT |
| `??` | `docs/cd/CD-08-finish-results.md` | 3885 | C06-CD | C05-LATENT |
| `??` | `docs/cd/CD-08-partial-pilot.md` | 2760 | C06-CD | C05-LATENT |
| `??` | `docs/cd/EXECUTION.md` | 7686 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-02-corpus-validation.json` | 1083 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-02-grok-execution.json` | 173 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-02-local-metadata.json` | 4249 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-02-public-grok-execution.json` | 207 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-02-source-validation.json` | 614 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-03-diffusers-latent-boundary.json` | 848 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-03-sdxl-config-lock.json` | 1891 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-03-sesqui-mps-r1.json` | 1762 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-03-sesqui-mps-r2.json` | 1762 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-03-smoke-guards.json` | 216 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-04-assets-local.json` | 13216 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-04-grok-execution.json` | 173 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-04-manifest-validation.json` | 367 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-04-sdxl-asset-metadata.json` | 7741 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-05-mps-smokes.json` | 6598 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-06-grok-execution.json` | 457 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-06-reader-grok-execution.json` | 738 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-06-reader-validation.json` | 1502 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-07-pilots.json` | 40928 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-07-reader-build.json` | 1090 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-08-finish-grok.json` | 625 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-08-finish-human-decision.json` | 1594 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-08-finish-pilots.json` | 12266 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-08-finish-reader.json` | 1048 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-08-finish-smoke.json` | 2316 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-08-finish-source-gate.json` | 1219 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-08-partial-pilot.json` | 2804 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-source-gate-r2.json` | 543 | C06-CD | C05-LATENT |
| `??` | `docs/cd/evidence/CD-source-gate.json` | 457 | C06-CD | C05-LATENT |
| `??` | `docs/cd/prompts/CD-02-grok-finish.md` | 1590 | C06-CD | C05-LATENT |
| `??` | `docs/cd/prompts/CD-02-grok.md` | 2181 | C06-CD | C05-LATENT |
| `??` | `docs/cd/prompts/CD-02-public-corpus-grok.md` | 3746 | C06-CD | C05-LATENT |
| `??` | `docs/cd/prompts/CD-04-grok-finish.md` | 1799 | C06-CD | C05-LATENT |
| `??` | `docs/cd/prompts/CD-04-grok.md` | 4435 | C06-CD | C05-LATENT |
| `??` | `docs/cd/prompts/CD-06-grok.md` | 3160 | C06-CD | C05-LATENT |
| `??` | `docs/cd/prompts/CD-06-reader-grok.md` | 3965 | C06-CD | C05-LATENT |
| `??` | `docs/hy14-s6-glyph-hardening.md` | 1676 | C03-HY14 | C01-EXCLUSIONS |
| `??` | `docs/hy25-seedvr2-2x2-vs-4x.md` | 1598 | C04-HY25 | C01-EXCLUSIONS |
| `??` | `docs/latent-x2-lab.md` | 6371 | C05-LATENT | C01-EXCLUSIONS |
| `??` | `docs/m18/M18-01.md` | 1763 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/M18-01a.md` | 1273 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/M18-02-final-receipt.json` | 4432 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/M18-02.md` | 2906 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/M18-03.md` | 2565 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/M18-04.md` | 1717 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/M18-05.md` | 798 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/M18-06.md` | 539 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/M18-07a.md` | 676 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/M18-07b.md` | 722 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/M18-08-final-receipt.json` | 4432 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/M18-08-native.md` | 3842 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/M18-08.md` | 5659 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/m18-01-check-local-rerun.log` | 36441 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/m18-01-check-local.log` | 271 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/m18-01-npm-check.log` | 5039 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/m18-02-build.log` | 19692 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/m18-02-helper/16.json` | 1911 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/m18-02-helper/8.json` | 1911 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/m18-02-helper/jpeg16.json` | 207 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/m18-02-helper/seedvr16-creative.json` | 480 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/m18-02-source-inventory.txt` | 7504 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/m18-05-07-npm-check.log` | 5089 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/m18-08-build.log` | 19525 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/m18-08-format-matrix.json` | 2256 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/m18-08-format-matrix.log` | 2256 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/native/01-open.png` | 946731 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/native/02-after-click.png` | 1073053 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/native/03-after-quartz.png` | 1073292 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/native/04-click-at.png` | 1241872 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/native/05-after-goto.png` | 1099662 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/native/06-loaded.png` | 1148569 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/native/07-result-8bit.png` | 1168893 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/native/08-result-16bit.png` | 1308601 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/logs/native/09-relaunch.png` | 1172122 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/m18/run_helper_format_matrix.py` | 6476 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/preregistrations/2026-09-16-hy14-s6-glyph-hardening.md` | 1772 | C03-HY14 | C01-EXCLUSIONS |
| `??` | `docs/preregistrations/2026-09-16-hy25-seedvr2-2x2-vs-4x.md` | 2986 | C04-HY25 | C01-EXCLUSIONS |
| `??` | `docs/preregistrations/2026-09-20-latent-x2.md` | 3319 | C05-LATENT | C01-EXCLUSIONS |
| `??` | `docs/preregistrations/2026-09-25-creative-detail.md` | 14795 | C06-CD | C05-LATENT |
| `??` | `docs/preregistrations/2026-09-25-seedvr2-finish.md` | 3933 | C06-CD | C05-LATENT |
| `??` | `docs/releases/2026-09-26/CLOTURE-GROK.md` | 889 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/releases/2026-09-26/NOTICE.md` | 2086 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/releases/2026-09-26/RELEASE.md` | 4329 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/releases/2026-09-26/archive-receipt.json` | 468 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/releases/2026-09-26/build-receipt.json` | 4432 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/releases/2026-09-26/completion-audit.json` | 1796 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/releases/2026-09-26/grok-closure-receipt.json` | 511 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/releases/2026-09-26/grok-receipt.json` | 494 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/releases/2026-09-26/native-qa.json` | 6418 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/releases/2026-09-26/source-gate.json` | 456 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `docs/releases/2026-09-26/source-snapshot.json` | 76323 | C08-PREUVES | C02-M18, C03-HY14, C04-HY25, C05-LATENT, C06-CD, C07-PACKAGING |
| `??` | `node_modules/.vite/vitest/da39a3ee5e6b4b0d3255bfef95601890afd80709/results.json` | 379 | EXCLUDED | — |
| `??` | `scripts/creative_detail/build_reader.py` | 11597 | C06-CD | C05-LATENT |
| `??` | `scripts/creative_detail/import_votes.py` | 6682 | C06-CD | C05-LATENT |
| `??` | `scripts/creative_detail/manifest.yaml` | 20416 | C06-CD | C05-LATENT |
| `??` | `scripts/creative_detail/plan_campaign.py` | 13281 | C06-CD | C05-LATENT |
| `??` | `scripts/creative_detail/prepare_assets.py` | 4169 | C06-CD | C05-LATENT |
| `??` | `scripts/creative_detail/prepare_public_corpus.py` | 39590 | C06-CD | C05-LATENT |
| `??` | `scripts/creative_detail/public-corpus-lock.json` | 23884 | C06-CD | C05-LATENT |
| `??` | `scripts/creative_detail/reader.html.j2` | 27322 | C06-CD | C05-LATENT |
| `??` | `scripts/creative_detail/requirements.txt` | 399 | C06-CD | C05-LATENT |
| `??` | `scripts/creative_detail/run_pilots.py` | 7792 | C06-CD | C05-LATENT |
| `??` | `scripts/creative_detail/seedvr2_finish/README.md` | 2176 | C06-CD | C05-LATENT |
| `??` | `scripts/creative_detail/seedvr2_finish/build_reader.py` | 8215 | C06-CD | C05-LATENT |
| `??` | `scripts/creative_detail/seedvr2_finish/manifest.yaml` | 14681 | C06-CD | C05-LATENT |
| `??` | `scripts/creative_detail/seedvr2_finish/run.py` | 8204 | C06-CD | C05-LATENT |
| `??` | `scripts/creative_detail/sesqui-smoke-lock.json` | 1167 | C06-CD | C05-LATENT |
| `??` | `scripts/creative_detail/smoke_lifecycle.py` | 3964 | C06-CD | C05-LATENT |
| `??` | `scripts/creative_detail/smoke_pipeline.py` | 2916 | C06-CD | C05-LATENT |
| `??` | `scripts/creative_detail/smoke_sesqui.py` | 5293 | C06-CD | C05-LATENT |
| `??` | `scripts/latent_x2/manifest.yaml` | 10073 | C05-LATENT | C01-EXCLUSIONS |
| `??` | `scripts/latent_x2/prepare.py` | 2680 | C05-LATENT | C01-EXCLUSIONS |
| `??` | `scripts/latent_x2/requirements.txt` | 201 | C05-LATENT | C01-EXCLUSIONS |
| `??` | `scripts/latent_x2/run.py` | 5240 | C05-LATENT | C01-EXCLUSIONS |
| `??` | `src/raster_upscale/campaign/hy14_s6.py` | 5403 | C03-HY14 | C01-EXCLUSIONS |
| `??` | `src/raster_upscale/campaign/hy25_seedvr2.py` | 10806 | C04-HY25 | C01-EXCLUSIONS |
| `??` | `src/raster_upscale/workers/sd_latent_x2_persistent.py` | 11323 | C05-LATENT | C01-EXCLUSIONS |
| `??` | `src/raster_upscale/workers/sdxl_finish_persistent.py` | 19343 | C06-CD | C05-LATENT |
| `??` | `src/raster_upscale/workers/sdxl_sesqui_persistent.py` | 20618 | C06-CD | C05-LATENT |
| `??` | `tests/test_creative_detail_campaign.py` | 3169 | C06-CD | C05-LATENT |
| `??` | `tests/test_creative_detail_reader.py` | 6055 | C06-CD | C05-LATENT |
| `??` | `tests/test_creative_detail_worker.py` | 6340 | C06-CD | C05-LATENT |
| `??` | `tests/test_hy14_s6.py` | 4705 | C03-HY14 | C01-EXCLUSIONS |
| `??` | `tests/test_hy25_seedvr2.py` | 8648 | C04-HY25 | C01-EXCLUSIONS |
| `??` | `tests/test_sd_latent_x2_worker.py` | 7424 | C05-LATENT | C01-EXCLUSIONS |
| `??` | `tests/test_sdxl_finish_worker.py` | 4818 | C06-CD | C05-LATENT |
| `??` | `tests/test_seedvr2_finish_campaign.py` | 3542 | C06-CD | C05-LATENT |

## Ajouts du propriétaire pendant le lot

| État | Chemin | Octets | Thème | Dépendance |
| --- | --- | ---: | --- | --- |
| `??` | `AGENTS.md` | 997 | C09-DOCS | C08-PREUVES |
| `??` | `docs/HANDOFF_CODEX_R16_2026-10-16.md` | 14742 | C09-DOCS | C08-PREUVES |

## Fichiers produits ou actualisés par R16-01a

Les chemins ci-dessous sont les propres livrables de cet inventaire. ROADMAP.md et
docs/INDEX.md sont déjà comptés dans le relevé initial ; les cinq preuves et
.gitignore sont ajoutés au suivi courant par le vérificateur.

| Chemin | Thème |
| --- | --- |
| `.gitignore` | C01-EXCLUSIONS |
| `ROADMAP.md` | C09-DOCS |
| `docs/INDEX.md` | C09-DOCS |
| `docs/r16/R16-01a.md` | C09-DOCS |
| `docs/r16/R16-01a-inventory.json` | C09-DOCS |
| `docs/r16/R16-01a-grok-receipt.json` | C09-DOCS |
| `docs/r16/R16-01a-checks.json` | C09-DOCS |
| `docs/r16/R16-01a-inventaire.md` | C09-DOCS |

Aucun chemin initial ne dépasse 5 Mo. Aucun poids, archive, portrait hors docs/
ou sortie de campagne à conserver locale n’a été trouvé dans les chemins non
ignorés. Le fichier Vitest exclu reste sur disque. Les 14 captures et les 24
textes signalés doivent être relus avant staging ; le scan de motifs n’est pas
une preuve d’absence de tout secret.
