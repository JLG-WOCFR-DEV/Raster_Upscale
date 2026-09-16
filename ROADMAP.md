# Roadmap

**Roadmap active au 8 septembre 2026 :**
[`docs/ROADMAP_ASTRA_GROK_2026-09-08.md`](docs/ROADMAP_ASTRA_GROK_2026-09-08.md).
Elle réserve dix lots de contrats/architecture/qualification à Astra et confie vingt-neuf lots
d'implémentation bornée à Grok. Le [bilan actuel](docs/BILAN_APP_2026-09-08.md) identifie les
défauts d'intégration R5 à stabiliser avant la suite. Lire [HANDOFF_GROK.md](HANDOFF_GROK.md)
pour l'ordre immédiat ; aucun de ces lots n'est déclaré implémenté par le seul bilan.

**Feuille satellite (15 septembre 2026, rév. 16 sept.), non exécutoire :**
[`docs/ROADMAP_HYBRID_DETAIL_2026-09-15.md`](docs/ROADMAP_HYBRID_DETAIL_2026-09-15.md)
détaille une voie hybride cils / texte / détails fins, plus un jalon **HY-I**
(craft local : coutures, trop restaurer, ×2→×2 mesuré). Elle n'admet aucun
moteur, n'importe pas Clarity / Crystal, ne réordonne pas H0–H2, et n'ouvre
qu'un slice UI (HY-01–HY-05) en parallèle de R13-06/R13-08. Le collage spatial
reste de la recherche.

Les séquences M0–M5 ci-dessous et le plan
[`docs/ROADMAP_AI_EFFORT_MACOS_LINUX.md`](docs/ROADMAP_AI_EFFORT_MACOS_LINUX.md)
sont historiques. Ils conservent les acquis et les identifiants ; ils ne déterminent plus
le prochain lot. R2/R3 sont déjà construits, avec des réserves de qualification explicites.

La roadmap normative historique, avec affectation `Terra` / `Luna`, effort de raisonnement,
charge de réalisation et gates produit, est disponible dans
[`docs/ROADMAP_TERRA_LUNA.md`](docs/ROADMAP_TERRA_LUNA.md).
L'ancien handoff Windows/RTX reste archivé dans
[`docs/NEXT_GOAL_LUNA_SOL.md`](docs/NEXT_GOAL_LUNA_SOL.md). Les anciennes étiquettes restent
inchangées pour conserver la traçabilité des lots déjà définis et exécutés.
Les décisions de portefeuille sont justifiées par l'[état de l'art open source,
scientifique et commercial au 9 août 2026](docs/STATE_OF_THE_ART_2026.md).

Le plan historique H2 daté du 13 août, découpé en paquets autoporteurs pour un
agent de reprise (Grok 4.6, Codex ou équivalent), avec faits externes vérifiés, runbooks,
définitions de done et amendements soumis au propriétaire, est dans
[`docs/ROADMAP_EXECUTION_2026H2.md`](docs/ROADMAP_EXECUTION_2026H2.md) (13 août 2026).

## M0 — Reproducible core · complete in 0.1

- [x] package and CLI;
- [x] versioned model manifests;
- [x] common adapter protocol;
- [x] run store with hashes, environment, timings and memory;
- [x] Lanczos reference and optional Spandrel adapter;
- [x] standalone reports and tests;
- [x] validate installation and CUDA execution on the user's Windows 11 / RTX 4080 machine;
- [ ] validate the current checkout and imported RTX bundles on the user's macOS machine.

## M1 — Smoke benchmark · implementation complete in 0.2

- [x] eight content families and deterministic degradation recipes;
- [x] fixed ROIs extracted after full-image inference;
- [x] reference metrics and technical sentinels;
- [x] corpus, run and aggregate HTML reports;
- [x] summary JSON, per-case CSV and external-result import;
- [x] exact case-id filters for focused hardware runs;
- [ ] validate the full corpus on Windows and macOS.

## M2 — First CUDA comparison · instrumentation and transfer path complete in 0.5

- [x] shared model-session lifecycle;
- [x] one-shot and persistent worker protocols;
- [x] managed checkpoint cache and licence gate;
- [x] pinned Real-PLKSR checkpoint slot;
- [x] context-crop pixel tiling;
- [x] declared-boundary seam diagnostics;
- [x] encoded-RGB bias and clipping diagnostics;
- [x] pinned PiSA-SR Python 3.10/CUDA bridge;
- [x] RTX Real-PLKSR full-frame/tiled smoke script;
- [x] PiSA-SR balanced smoke runner;
- [x] verified, weight-free evidence bundles for hardware transfer;
- [x] fail-closed macOS transfer-pack verifier with retained receipt and blind-package guard;
- [x] execute Real-PLKSR BF16 full-frame and tiled smokes on the RTX 4080;
- [ ] verify both RTX evidence bundles on another machine and record blind full/tiled votes;
- [ ] execute PiSA-SR on the RTX 4080;
- [ ] resolve and record PiSA checkpoint/base-model hashes and licences;
- [ ] calibrate seam diagnostics against real outputs;
- [ ] add OSEDiff only if it adds measured value beyond PiSA-SR.

**Exit criterion:** at least two neural engines plus the deterministic baseline complete the same selected corpus through the same schema on target CUDA hardware, and their evidence bundles verify on another machine.

## M3 — Apple reference · worker and evidence path complete in 0.5

- [x] MFLUX SeedVR2 3B persistent worker;
- [x] MFLUX 0.18.0 version guard and Apple Silicon probe;
- [x] exact-size normalization and alpha passthrough;
- [x] setup and focused smoke scripts;
- [x] automatic verified evidence bundle after the Mac smoke session;
- [x] execute the legacy unquantized SeedVR2 3B smoke on Mac mini M4 (evidence ZIP verified; requested `fp16`, actual MFLUX default `bfloat16`, therefore `precision_unverified` until replay);
- [x] measure 8-bit quantize mode on the same cases (evidence ZIP + blind A/B vs the legacy unquantized run and vs Lanczos; not a controlled fp16/q8 comparison);
- [x] expanded multi-family q8 smoke (11 cases) + evidence ZIP + A/B vs Lanczos;
- [x] record HF hub revision + per-file SHA-256 for SeedVR2/VAE cache assets;
- [x] SeedVR2 licence/provenance note (`docs/seedvr2-licensing.md`);
- [x] SSIM always + optional LPIPS/DISTS (`.[metrics]`, recompute script);
- [x] OCR-free text structure proxy metrics;
- [x] PaddleOCR CER/WER consistency metrics (isolated env + recompute);
- [x] first human votes + summarize for expanded SeedVR2 q8 vs Lanczos (1 rater: jeje);
- [x] human↔auto metric correlation (LPIPS/DISTS best trackers);
- [x] OCR auto-rank SeedVR2 q8 vs Lanczos and legacy unquantized vs q8 on text cases;
- [x] wave-2 multi-family q8 + OCR confirmation;
- [x] wave-3 multi-family q8 + OCR;
- [x] wave-4 multi-family q8 + French OCR rank on smoke grid;
- [x] French synthetic text corpus + OCR FR **16–0** vs Lanczos;
- [x] LPIPS auto-rank across all Mac waves (SeedVR2 wins all shared cases);
- [x] portrait ROI LPIPS face-proxy rank (SeedVR2 12–0 across waves);
- [x] FaceNet cosine identity on portrait ROIs (SeedVR2 12–0; optional `.[face]`);
- [x] consolidated auto-judge dashboard (`docs/lab-auto-judges.md`);
- [x] lab scoreboard roll-up (`scripts/metrics/lab_scoreboard.py` → `evaluations/lab-scoreboard-mac/`);
- [x] local source-gate hardening on macOS (GitHub automation retired by owner on 20 August 2026);
- [x] source-redgradation rank (Lanczos wins LR-cycle; SeedVR2 wins perceptual axes);
- [x] face-artifact rank on portrait ROIs (SeedVR2 12–0);
- [x] session inspect/compare debug CLI + doctor judge readiness;
- [x] multi-session additive recompute (redgrad+text persisted on 86 Mac runs);
- [x] document-gate-v1 strata report (EN/FR ×2/×4 JPEG50, bi-OCR agree);
- [x] native-LR + digit CER + field presence on Paddle FUNSD/XFUND;
- [x] NTIRE 2026 perceptual-partial (LPIPS+DISTS only, research);
- [x] RTX 4080 day script + runbook (local only);
- [x] synthetic text-ui R10 slice (6 SeedVR2 cases) folded into document-gate;
- [x] field_exact / digit_cer metric keys;
- [x] document ×2/×4 human study preregistration + Bradley-Terry script;
- [ ] document study raters (5–10; not started);
- [x] AuraSR-v2 S0 research-external-only (no product slot);
- [x] degradation-distribution-v1 spec + deterministic generator + CLI;
- [x] matrix_slice strata (scale × severity × family) + worst decile;
- [ ] degradation-distribution SeedVR2 q8 campaign (listed, not executed);
- [x] degradation matrix corpus (scale×JPEG) + campaign YAML;
- [x] unified `judge run` + `campaign validate/run/judge` CLI;
- [x] degradation campaign executed (36/36 Seed+Lanczos; multi-judge scoreboard);
- [x] matrix slice report (OCR/LPIPS/redgrad by scale×JPEG cells);
- [x] campaign SUMMARY.md + auto matrix_slice in judge pipeline;
- [x] engine selection guide from measured evidence (`docs/engine-selection.md`);
- [x] FUNSD scanned-forms corpus v1 + import CLI + campaign YAML;
- [x] FUNSD campaign executed (24/24 Seed+Lanczos; OCR scale-gated confirmed on real scans);
- [x] XFUND-FR corpus + campaign (16/16; same OCR scale gate in French);
- [x] annotation-GT OCR ranker (`annotation_ocr_rank_sessions.py`);
- [x] evidence ZIPs for scanned EN/FR sessions;
- [x] annotation_ocr wired into campaign manifests;
- [x] real-scans EN+FR rollup with timings;
- [x] `raster-upscale export nvidia` pack (START.html button + RUN_ME.ps1 for RTX);
- [x] competitive landscape doc (measured lab vs market apps; no false Topaz claims);
- [x] commercial comparison path: `export commercial-challenge` + `import-session`;
- [ ] optional additional human raters (not required for OCR-led ranking);
- [ ] complete shared-corpus output-quality comparison against imported CUDA candidates;
  keep RTX and Mac timing profiles separate (the Real-PLKSR technical smoke is captured);
- [ ] add DiffBIR/MPS only if it brings measured value without destabilising the protocol.

## M4 — Evaluation and safeguards · blind A/B foundation complete in 0.5

- [x] encoded-RGB colour transport diagnostics;
- [x] uncalibrated residual tile-seam detector;
- [x] deterministic blind A/B interface by content family and ROI;
- [x] separate fidelity, detail, artifact and overall-preference questions;
- [x] blinded answer key and exported vote schema;
- [x] descriptive aggregation by question, family and model/configuration;
- [x] session audit and portable evidence verification;
- [ ] scene-linear ICC-aware colour metrics and Delta-E;
- [x] LPIPS (optional Alex backend) for known-reference cases;
- [x] DISTS (optional) for known-reference cases;
- [x] OCR transcription consistency (PaddleOCR CER/WER; optional);
- [ ] richer glyph / font-identity checks;
- [x] face identity proxy (FaceNet cosine on portrait ROIs; optional);
- [x] face-artifact structural checks (oversmooth / HF residual / composite index);
- [x] source-redgradation consistency with multi-kernel uncertainty band;
- [ ] masked anti-hallucination experiments;
- [ ] best-of-n only after scorer validation;
- [ ] confidence intervals and statistical design for larger human studies.

## M5 — Product shell

- [x] Tauri 2 + React + Vite scaffold for the experimental read-only macOS U0 viewer;
- [x] Base UI + StyleX for the U0 viewer;
- [x] queue, presets, before/after viewer and batch mode;
- [x] headless local model manager with explicit licence acceptance;
- [x] graphical model manager with verified manual install and resumable macOS downloads;
- [x] light/dark U0 interface without decorative gradients or AI-styled excess.

## Current sequence (RTX smoke complete; calibration and independent review next)

1. ~~MFLUX SeedVR2 unquantized + 8-bit + expanded q8~~ **done**
2. ~~Provenance hashes + licence note + SSIM/LPIPS/OCR/face/scoreboard~~ **done**
3. ~~RTX 4080 Real-PLKSR BF16 full-frame/tiled smoke + local bundle verification~~ **done**
4. Verify the RTX bundles independently on macOS and complete the blind full/tiled review
5. Calibrate seams and build repeated S10 timings; a single smoke is not a Pareto benchmark
6. Run PiSA only after exact local paths, hashes and licence boundaries are recorded
7. Then compare shared-corpus CUDA/MLX outputs; never merge RTX/Mac timings or hardware Pareto
