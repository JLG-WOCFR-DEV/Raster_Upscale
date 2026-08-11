# Current status · 0.5.0

## Implemented and tested

### Application service boundary

- environment diagnostics, model catalog/readiness queries, and managed model-asset mutations are
  typed services with no Typer dependency and direct unit tests;
- recipe export, conflict handling, persistence, and canonical validation use the same typed
  service boundary
- machine envelopes, structured failures, interruptions, preflight rendering, parameter parsing,
  and compatibility conflict handling share one CLI presentation adapter
- the `models` Typer sub-app is isolated under `cli_commands`, with a golden public-help snapshot
  and unchanged machine-envelope/exit-code coverage;
- the `recipe` sub-app follows the same extraction and golden-help contract;
- the `bundle` sub-app is isolated without duplicating archive safety or transaction logic;
- the `evaluation` sub-app preserves deterministic creation, validation, and JSON summary contracts;
- read-only `session inspect/compare` commands are isolated with their report and exit semantics;
- commercial-challenge and NVIDIA pack exports share one isolated `export` sub-app;
- corpus generation/import/validation commands are isolated without changing deterministic inputs,
  safe archive extraction, or conflict semantics;
- `batch run` is isolated with its complete geometry/delivery/resume/cancellation contract;
- `benchmark run` is isolated with qualification, resume, progress, and aggregate-result contracts;
- `campaign` and `judge` complete the sub-app extraction while sharing generic durable-job CLI
  operations from `cli_job_support`;
- all eleven sub-apps now have golden public-help snapshots; the root CLI only wires them and owns
  root-level commands, completing roadmap item M5;
- strict mypy checks cover backend schemas, contracts, schema migrations, services, and the worker protocol without
  blanket ignores;
- `docs/CLI_REFERENCE.md` is generated from the Typer tree and checked for drift in tests, CI, and
  the release source gate, completing roadmap item M6;
- a versioned backend catalog and `models backends` probe retain package versions, requested and
  actual providers, licences, serialization risks, and an environment fingerprint;
- the ncnn versus ONNX Runtime bakeoff is fail-closed and remains `pending-hardware`; no portable
  runtime has been selected from package availability alone;
- nine versioned evaluator manifests cover every registered metric/protocol exactly once and retain
  packages, known weight hashes, preprocessing, colour/transfer, alignment, execution, aggregation,
  licences, and disjoint development/frozen evidence;
- ranking/profile metadata embeds relevant evaluator manifests, resolved package versions, and
  source hashes; every evaluator remains exploratory and PaddleOCR weight provenance is incomplete;
- `doctor` now emits a stable accelerator shape even when optional runtimes are absent;
- existing human output and machine envelopes remain CLI concerns and retain their contracts.

### Durable jobs and user batch

- versioned, atomically published job journals for direct runs, benchmarks, campaigns,
  judges and user batches;
- cooperative SIGINT cancellation plus exact-fingerprint `--resume`, `--rerun-failed` and
  bounded retry for long jobs;
- deterministic files/directories/globs batch input with optional tree preservation;
- one bounded inference lane and one shared model load per batch;
- per-file canonical and delivered hashes, conflict policy and crash-window recovery without
  repeating a completed inference.
- canonical PNG evidence separated from derived PNG/JPEG/WebP/TIFF delivery; format, quality,
  bit depth, ICC, EXIF policy, encoder parameters and transformations are recorded in
  `batch.json` v3.
- explicit `faithful`, `restore` and `creative-experimental` intents plus content domains,
  resolved into hash-verified import/export recipes; generative or unverified recipes retain
  a separate Lanczos intermediate and remain experimental/non-recommended.
- mutually exclusive product geometry targets: scale, exact or ratio-preserving dimensions,
  long edge, megapixels, physical size with verified PPI, and restoration at 1x; every item
  records realized dimensions, effective scales, ratios and rounding, while native-scale-only
  engines reject incompatible targets during preflight.

### Reproducible benchmark core

- installable Python package and cross-platform CLI;
- eight validated built-in model manifests;
- deterministic smoke corpus with eight content families and four technical sentinels;
- complete-image batch execution followed by fixed ROI extraction;
- known-reference metrics, difference artifacts, HTML reports, summary JSON and CSV;
- external-result import;
- run/session hashes, environment, timing and memory records;
- repeatable exact `--case` selection with validation before model load.

### Shared ranking contracts

- one typed loader shared by the OCR, annotation OCR, face, face-artifact,
  redgradation, ROI and LPIPS rankers;
- `session.json` is a backward-compatible index while canonical metrics and artifacts
  are always read from the matching successful `run.json`;
- session/run ids, model, case and family joins fail closed, and artifact paths remain
  confined to their run directory;
- missing primary metrics are excluded explicitly, pairwise wins use only shared
  identities, and JSON/CSV/Markdown reports are published atomically;
- golden aggregation fixtures preserve the seven historical report contracts.
- a versioned catalog defines metric axis, label, unit, direction/target, domain,
  calibration and protocol; unknown numeric fields remain explicit and unclassified;
- named judge profiles retain raw rows, descriptive deterministic-bootstrap intervals,
  single and intersected strata, and non-dominated Pareto fronts without hidden weights;
- `face_art_index` is now the explicit `portrait-artifact-v1` composite and records every
  raw/scaled/clamped component and contribution.

### Shared model lifecycle and isolated workers

- one model load per benchmark session;
- protocol v1 one-shot and protocol v2 persistent process transport;
- one functional protocol-v2 state machine shared by reference, MFLUX and PiSA through
  load/infer/metrics/close callbacks, with no worker mixin;
- startup, inference and shutdown timeouts;
- stdout/stderr retention and request/response validation;
- run-directory path confinement;
- persistent fixture proving one PID and increasing request indices.

### Managed checkpoints and Spandrel

- licence-acceptance gate, HTTPS/manual installation, size and SHA-256 verification;
- atomic cache installation and provenance receipt;
- pinned 4x NomosWebPhoto RealPLKSR slot;
- context-crop tiling with exact core coverage;
- final-output tile-boundary coordinates;
- alpha passthrough and exact-target resize;
- architecture, scale, dtype, parameter-count, timing and CUDA-memory metadata.

### Diagnostics

- residual seam analysis at adapter-declared tile boundaries;
- reference-residual mode and bicubic-source fallback;
- boundary excess, percentile, suspicious-fraction and signed-coherence metrics;
- annotated seam preview;
- known-reference encoded-RGB channel, luma, chroma and clipping diagnostics.

The seam and colour metrics remain instrumentation, not calibrated pass/fail scores or professional scene-linear colour measurements.

### PiSA-SR and MFLUX bridges

- pinned persistent PiSA-SR CUDA bridge with pixel/semantic controls, colour fixes and latent/VAE tiling;
- isolated Python 3.10 setup and new smoke runner;
- persistent MFLUX SeedVR2 3B worker pinned to `mflux==0.18.0`;
- Apple Silicon guard, optional 8-bit quantization, MLX cache control and exact output sizing;
- target scripts now package successful sessions for transfer.

### Blind A/B evaluation

- completed benchmark sessions can be compared without exposing model names in the viewer;
- common corpus, successful cases, normalized input hashes and target geometries are verified;
- full-image previews and fixed post-inference ROIs are supported;
- side assignment and item order are deterministic from a recorded seed;
- model/session mapping is isolated in `answer-key.json`;
- evaluator progress is stored locally and exported as a strict JSON submission;
- summaries retain separate fidelity, perceived-detail, artifact and overall-preference results;
- duplicate configurations of the same model remain distinct through session-qualified labels.

### Portable evidence bundles

- benchmark-session audit verifies schemas, statuses, path confinement, artifact existence and recorded image hashes;
- archives explicitly exclude common checkpoint formats;
- JSON/JSONL/YAML absolute paths are redacted by default;
- every bundled file has a role, byte size and SHA-256 in `bundle-manifest.json`;
- archive member safety, declaration completeness, sizes and hashes are verified before publication and extraction;
- free-form logs are retained for debugging and may still contain local paths, as stated in the manifest.

## Verification in the release environment

The exact final counts are recorded in `docs/release-validation-0.5.md`. The release suite validates:

- all previous benchmark, worker, cache, tiling, seam and colour tests;
- blind evaluation creation, identity hiding, asset hashes and vote aggregation;
- bundle audit, redaction, self-verification, extraction and tamper rejection;
- installation and execution from the built wheel outside the source tree.

No model weights are bundled and no neural-quality result is fabricated.

## Not validated on the original Linux release host

The original 0.5.0 release environment was Linux/x86-64 with CPU-only PyTorch. It had neither NVIDIA nor Apple MLX hardware and produced no neural images.

## Target-machine evidence (updated)

### Mac mini M4 · MFLUX SeedVR2 3B (executed)

Isolated `mflux==0.18.0` worker on Apple Silicon. Cases: `clean-photo-01`, `technical-seams`.

| Config | Session | Bundle | Infer clean / seams | MLX peak | PSNR clean / seams |
|--------|---------|--------|---------------------:|---------:|--------------------:|
| unquantized (`quantize_bits=0`) | `…/20260803T235046Z_mflux-seedvr2-3b_5031b49f` | `evidence/mflux-seedvr2-smoke/mflux-seedvr2-3b.zip` | ~54 s / ~159 s | ~10.4–10.7 GB | 30.68 / 10.05 dB |
| 8-bit (`quantize_bits=8`) | `…/20260804T000251Z_mflux-seedvr2-3b_4ea4cce7` | `evidence/mflux-seedvr2-smoke-q8/mflux-seedvr2-3b-q8.zip` | ~17 s / ~137 s | ~8.2 GB | 30.69 / 10.04 dB |

Lanczos baseline on the same cases: `benchmarks/lanczos-smoke-mac/20260804T000543Z_lanczos_1d7230a6`  
(PSNR clean ~27.6 dB, seams ~12.7 dB).

Blind packages (answer keys present locally; evaluator packages exclude them):

- `evaluations/seedvr2-fp16-vs-q8/` — legacy directory name; unquantized
  (bf16 historique inféré, `precision_unverified`) vs q8 (2 cases)
- `evaluations/seedvr2-fp16-vs-lanczos/` — legacy directory name; unquantized
  (bf16 historique inféré, `precision_unverified`) vs deterministic (2 cases)
- `docs/mflux-precision-audit.json` — sidecar machine-readable : 13/13 sessions MFLUX
  historiques locales sont `precision_unverified`; aucune preuve brute n’a été réécrite.
- `evaluations/seedvr2-expanded-q8-vs-lanczos/` — **11-case** multi-family A/B

### Expanded q8 multi-family session (executed)

| Field | Value |
|-------|--------|
| Session | `benchmarks/mflux-seedvr2-expanded-q8/20260804T001052Z_mflux-seedvr2-3b_619716d9` |
| Bundle | `evidence/mflux-seedvr2-expanded-q8/mflux-seedvr2-3b-expanded-q8.zip` (~14.6 MB, verified) |
| Cases | 11/11 succeeded (8 families + 3 technicals) |
| Script | `scripts/mflux/run-expanded-q8.sh` |
| Lanczos match | `benchmarks/lanczos-expanded-mac/20260804T003154Z_lanczos_07fc2186` |
| PSNR vs Lanczos | SeedVR2 higher on **10/11** (loses on `technical-seams`) |
| SSIM vs Lanczos | SeedVR2 higher on **9/11** |
| LPIPS vs Lanczos | SeedVR2 **better (lower) on 11/11** |
| DISTS vs Lanczos | SeedVR2 **better (lower) on 11/11** |
| Write-up | `docs/mac-m4-expanded-q8-vs-lanczos.md` |

SSIM always on. LPIPS+DISTS opt-in (`RASTER_UPSCALE_ENABLE_LPIPS=1` or recompute `--lpips` with `pip install -e ".[metrics]"`).  
OCR-free text edge proxy: recompute `--text`.  
**PaddleOCR CER/WER** (optional): `scripts/ocr/setup.sh` + recompute `--ocr` or `RASTER_UPSCALE_ENABLE_OCR=1` — see `docs/ocr-paddle.md`.

### SeedVR2 asset provenance + licence note

Recorded from the local HF hub cache after smokes (`scripts/mflux/record-provenance.py`):

- hub: `numz/SeedVR2_comfyUI` · revision `09ced71023636e9bc8cdf9cdecfb2625d1e691e8`
- `seedvr2_ema_3b_fp16.safetensors` · SHA-256 `2fd0e03a3dad24e0…` · ~6.78 GB
- `ema_vae_fp16.safetensors` · SHA-256 `20678548f420d98d…` · ~0.50 GB
- tree_sha256 `fd0b4aeeb125b8f6…` · file: `evidence/mflux-seedvr2-smoke/provenance-seedvr2-assets.json`
- Written-up policy: `docs/seedvr2-licensing.md` (upstream SeedVR2 **Apache-2.0** per ByteDance-Seed; not legal advice)

Comparison write-ups: `docs/mac-m4-seedvr2-comparison.md`, `docs/mac-m4-expanded-q8-vs-lanczos.md`. Doctor: `doctor-mac-m4.json`.

Notes:

- PSNR is an encoded-RGB known-reference metric, **not** human preference.
- On the technical seams sentinel, Lanczos can beat SeedVR2 PSNR; that does not mean Lanczos “looks better.”
### First human blind votes (1 rater)

Votes: `evaluations/votes/seedvr2-expanded-q8-vs-lanczos-jeje.json` (evaluator `jeje`).  
Summary: `evaluations/seedvr2-expanded-q8-vs-lanczos-summary/` (+ `NOTES.md`).

| Question | SeedVR2 q8 win rate | Lanczos | n (non-skipped) |
|----------|--------------------:|--------:|----------------:|
| fidelity / detail / artifacts / overall | **~0.95** | ~0.05 | 40–44 |

- Strong SeedVR2 preference on most content families (often 100% of answered items).
- Residual Lanczos wins mainly on **ai-cgi** (~25%) and a few **technical** items.
- Single evaluator, descriptive only — not a multi-rater study.

### Human ↔ automatic metric agreement (same package)

Script: `scripts/metrics/correlate_human_auto.py`  
Report: `evaluations/seedvr2-expanded-q8-vs-lanczos-summary/human-auto/`

| Metric | Agreement with human (n≈163 item×question) |
|--------|--------------------------------------------:|
| LPIPS Alex | **97.5%** |
| DISTS | **97.5%** |
| PSNR / MAE | 88.3% |
| SSIM | 83.4% |

On the **technical** family, PSNR/SSIM drop to ~41–62% agreement while LPIPS stays at **100%** — perceptual metrics better match the human preference when pixel PSNR is hostile.

### PaddleOCR automatic judge (executed on Mac — no human votes needed)

Isolated env `.venvs/paddle-ocr` (`paddleocr==3.7.0`). Ranker: `scripts/metrics/ocr_rank_sessions.py`.

| Comparison | OCR result |
|------------|------------|
| Wave 1–4 q8 vs Lanczos (FR OCR flag) | **22–0** SeedVR2 (+8 ties), n=30 text-rich views |
| Wave 4 alone | **6–0** (+1 tie) |
| SeedVR2 legacy unquantized vs q8 (text) | **identical CER** (earlier EN check ; comparaison de quantification, pas fp16 contrôlé) |
| text-ui-document-01…04 CER (FR run) | q8 **0.109 / 0.127 / 0.137 / 0.137** vs Lanczos **0.198 / 0.216 / 0.275 / 0.226** |

Note: smoke text is mostly English synthetic labels; `lang=fr` still ranks the same direction.  

Sessions wave4: `…898d7b7e` · Bundle: `evidence/mflux-seedvr2-expanded-q8-wave4/`  
Full FR report: `evaluations/ocr-auto-rank-mac-wave1234-fr/`. Docs: `docs/ocr-paddle.md`.

**Lab default on Mac:** SeedVR2 **q8**. **35 smoke samples** (8×4 + technicals) + **4 French text** cases.

### French synthetic text corpus + auto judges

| Item | Result |
|------|--------|
| Corpus | `corpus/french-text-v1` (generator `scripts/corpus/generate_french_text.py`) |
| OCR FR SeedVR2 vs Lanczos | **16–0** pairwise |
| Full-frame CER FR | Seed ~0.43–0.47 vs Lanczos ~0.58–0.67 |
| LPIPS all waves vs Lanczos | **SeedVR2 wins every shared case** (**39–0**) |
| Portrait ROI LPIPS (face proxy) | **SeedVR2 12–0** (3 ROIs × 4 waves) |
| FaceNet cosine (portrait ROIs) | **SeedVR2 12–0** (mean ~0.96 vs Lanczos ~0.69) |
| Reports | `evaluations/ocr-auto-rank-french-text/`, `lpips-auto-rank-mac/`, `roi-portrait-rank-mac/`, `face-identity-rank-mac/` |
| Scoreboard | `evaluations/lab-scoreboard-mac/` (`scripts/metrics/lab_scoreboard.py`) |
| Dashboard | `docs/lab-auto-judges.md` |
| Bundle FR | `evidence/mflux-seedvr2-french-text-q8/` |

OCR metrics store language-suffixed keys (`ocr_cer_fr` / `ocr_cer_en`).  
Optional face deps: `pip install -e '.[face]'` (facenet-pytorch).

### Lab scoreboard + CI hardening

- Consolidated auto-judge scoreboard (OCR / LPIPS / ROI / FaceNet / face-artifacts / redgradation family roll-up).
- CI: Python 3.11–3.13 on Linux/macOS/Windows, concurrency cancel-in-progress,
  `fail-fast: false`, pip cache, full Ruff gate, 67% coverage floor, scoreboard smoke step.
- Dependency maintenance: GitHub Actions v6, `pip check` in CI and weekly Dependabot
  groups for Python and Actions; focused Linux jobs resolve and test Torch/Spandrel/Face
  and PaddleOCR extras.
- Unit tests: `tests/test_lab_scoreboard.py`; face tests skip without facenet.

### Debug tooling (session inspect / doctor judges)

| Tool | Role |
|------|------|
| `raster-upscale doctor` | Env + **judge readiness** (LPIPS/DISTS/FaceNet/OCR/built-ins) |
| `raster-upscale session inspect PATH` | Health, artifacts, metric coverage, recompute suggestions |
| `raster-upscale session compare A B` | Per-case metric deltas (right − left) |
| Module | `raster_upscale.debug.session_inspect` / `judge_readiness` |
| Doc | `docs/debug-session.md` |

### Scanned forms corpus (FUNSD)

| Item | Value |
|------|--------|
| Corpus | `corpus/scanned-forms-v1/` · **24 cases** (12 FUNSD pages × s2/s4 × JPEG50) |
| Import | `raster-upscale corpus import-funsd --overwrite --limit 12` |
| Provenance | `PROVENANCE.json` + `LICENSE_NOTE.txt` (research / non-commercial) |
| Campaign | `campaigns/scanned-forms-v1.yaml` |
| Doc | `docs/scanned-forms-v1.md` |
| Lanczos | **24/24** `…/20260805T104950Z_lanczos_045b382e` |
| SeedVR2 q8 | **24/24** `…/20260805T105016Z_mflux-seedvr2-3b_7945d1d9` |
| Judges | LPIPS Seed 24–0 · redgrad Lanczos 24–0 · OCR full ×2 Lanczos 12–0 / ×4 Seed 12–0 |
| Reports | `evaluations/campaigns/scanned-forms-v1/` (+ `annotation-ocr/`) |
| Evidence | `evidence/scanned-forms-v1/*.zip` |
| Annotation GT OCR | ×2 Lanczos 12–0 · ×4 Seed 12–0 |

Source: FUNSD (Jaume et al. 2019) · zip cached in `.cache/external-datasets/funsd.zip`.

### Real-scans rollup + annotation_ocr in campaigns

| Item | Value |
|------|--------|
| Rollup | `evaluations/campaigns/real-scans-rollup/` (EN+FR judges, scale OCR, timings) |
| Script | `scripts/metrics/real_scans_rollup.py` |
| Campaign judges | `annotation_ocr` + `annotations_dir` in scanned-forms YAML |
| Throughput (Mac M4) | Seed ~47 s/case (FUNSD) · ~177 s/case (XFUND FR) · Lanczos ~0.4–1.2 s |

### Scanned French forms (XFUND fr.val)

| Item | Value |
|------|--------|
| Corpus | `corpus/scanned-forms-fr-v1/` · **16 cases** (8 pages × s2/s4 × JPEG50) |
| Import | `raster-upscale corpus import-xfund-fr --overwrite --limit 8` |
| Campaign | `campaigns/scanned-forms-fr-v1.yaml` |
| Doc | `docs/scanned-forms-fr-v1.md` |
| Lanczos / Seed | **16/16** each |
| LPIPS | Seed **16–0** |
| OCR full / ann. GT | ×2 Lanczos **8–0** · ×4 Seed **8–0** |
| Redgrad | Lanczos **16–0** |
| Evidence | `evidence/scanned-forms-fr-v1/*.zip` |
| Reports | `evaluations/campaigns/scanned-forms-fr-v1/` |

### Degradation matrix campaign + unified judge CLI

| Item | Status |
|------|--------|
| Corpus | `corpus/degradation-matrix-v1/` · 36 cases (4 text + 2 portrait × scales 2/4 × JPEG 30/50/70) |
| Generator | `raster-upscale corpus generate-degradation-matrix` |
| Campaign | `campaigns/degradation-matrix-v1.yaml` |
| CLI | `campaign validate\|run\|judge` · `judge run --lpips --ocr …` |
| Doc | `docs/campaign-degradation-v1.md` |
| Lanczos | **36/36** `…/20260804T224643Z_lanczos_8acc5494` |
| SeedVR2 q8 | **36/36** `…/20260804T234946Z_mflux-seedvr2-3b_0969ffd2` |
| Judges | LPIPS Seed 36–0 · face-art Seed 36–0 · OCR Seed 16–12 (+20 ties) · redgrad Lanczos 36–0 |
| OCR by scale (full) | **×2 Lanczos 12–0** · **×4 Seed 12–0** (`matrix-slice/`) |
| Reports | `evaluations/campaigns/degradation-matrix-v1/` (+ `SUMMARY.md`) |
| Engine guide | `docs/engine-selection.md` |
| Judge pipeline | auto `matrix_slice` + `SUMMARY.md` after campaign judge |

### Batch recompute (redgradation + text persisted)

`scripts/metrics/recompute_session_metrics.py` now accepts **multiple sessions** and `--additive`.

| Field | Value |
|-------|--------|
| Flags used | `--additive --redgradation --text` |
| Sessions | 14 Mac sessions (expanded waves, French, smokes, legacy fp16-named text) |
| Runs updated | **86** |
| Effect | `redgrad_*` (+ text edge where family matches) written into `run.json` / session aggregates |
| Verify | `session inspect` shows `redgrad_input_mae_rgb` **full**; `session compare --metric redgrad_input_mae_rgb` |

### Face-artifact structural judge (executed)

| Item | Result |
|------|--------|
| Module | `raster_upscale.metrics.face_artifacts` (no torch/face model) |
| Ranker | `scripts/metrics/face_artifact_rank_sessions.py` |
| Pairwise index | SeedVR2 q8 **12–0** vs Lanczos (portrait ROIs, 4 waves) |
| Reading | Lanczos oversmooth vs reference; Seed lower residual HF / index |
| Report | `evaluations/face-artifact-rank-mac/` |

### Source-redgradation cycle judge (executed)

| Item | Result |
|------|--------|
| Module | `raster_upscale.metrics.redgradation` (multi-kernel: lanczos/bicubic/box) |
| Ranker | `scripts/metrics/redgradation_rank_sessions.py` |
| Recompute | `recompute_session_metrics.py --redgradation` |
| Pairwise input MAE | **Lanczos 39–0** vs SeedVR2 q8 (waves + French) |
| Reading | Expected: neural detail is **not** LR-invertible; perceptual/OCR/face still favour SeedVR2 |
| Report | `evaluations/redgradation-rank-mac/` (+ NOTES) |

### Competitive landscape (honest positioning)

| Item | Value |
|------|--------|
| Doc | `docs/competitive-landscape.md` · `docs/commercial-comparison.md` |
| Measured engines | SeedVR2 q8 **vs Lanczos** only (multi-judge, EN+FR scans) |
| vs Topaz / Magnific / Adobe | **Not measured** on shared corpus — no “better than Topaz” claim |
| Differentiation | Multi-axis lab (OCR scale gate, redgrad, evidence ZIPs) before product UI |
| Path to real ranking | **`export commercial-challenge` → Topaz → `import-session` → judge** |
| Challenge pack | `raster-upscale export commercial-challenge` → `exports/commercial-challenge/` |

### NVIDIA export pack (ready for RTX machine)

| Item | Value |
|------|--------|
| Command | `raster-upscale export nvidia` |
| Button | `START.html` → **Export / Test NVIDIA** · or `RUN_ME.ps1` |
| Output | `exports/raster-upscale-nvidia-<timestamp>/` + `.zip` (~2.6 MB with smoke corpus) |
| Doc | `docs/nvidia-export.md` |
| Smoke script | `scripts/rtx/realplksr-smoke.ps1` (CUDA Real-PLKSR full + tiled) |

Copy the ZIP to the Windows RTX PC, run `RUN_ME.ps1`, bring back `evidence/realplksr-smoke/*.zip` + `doctor-nvidia.json`.

### Still not executed (deferred by choice / hardware)

- Real-PLKSR on RTX 4080 — **export pack ready; run on GPU machine**;
- PiSA-SR on CUDA — **later** (needs NVIDIA + licence paths);
- multi-rater human completion of the Mac blind packages;
- formal licence review text for SeedVR2/HF assets;
- calibrated seam thresholds on real tiled outputs.

## Deliberately pending

- RTX Real-PLKSR and PiSA-SR target scripts;
- licence resolution and immutable asset hashes for PiSA-SR, SD 2.1 and MFLUX-managed SeedVR2 files;
- calibration of seam thresholds against real tiled/untiled results;
- full scene-linear/wide-gamut/16-bit colour workflow;
- safe output EXIF reconstruction;
- larger human studies with confidence intervals;
- OSEDiff only after the existing candidates are measured;
- Tauri/React desktop product.

## Next engineering slice

1. optional: real scanned FR docs; more human style raters;
2. **Later (RTX):** Real-PLKSR smoke + PiSA; cross-engine CUDA↔MLX A/B;
3. no desktop UI until broader rankings exist (protocol gate).
