# Current status · 0.5.0

> **Since 16 October 2026 the only active plan is [ROADMAP.md](ROADMAP.md).** The dated
> snapshots below are historical.

## Audit and planning snapshot — 8 September 2026

The current plan is [Astra / Grok](docs/ROADMAP_ASTRA_GROK_2026-09-08.md), with the
[app assessment](docs/BILAN_APP_2026-09-08.md), [validation receipt](docs/VALIDATION_BILAN_2026-09-08.md)
and updated [Grok handoff](HANDOFF_GROK.md). Source audited: `16aec84`; initial worktree clean,
two commits ahead of the local origin tracking ref, without a remote fetch.

The audit reproduced an item-ID mismatch between JavaScript lowercasing and Python casefold,
overlays absent from the effective dry-run, and the 200-item IPC argument limit. It also
identified a Rust reader still checking per-item delivery against the batch-global format,
UI-only reorder, global resource/scale labels and an exposed model override that deliberately
fails. These findings are planned work, **not fixes delivered by this documentation change**.
The current source gate must not be described as green based on the older entry below;
see the dated validation receipt for failures and focused reruns. Visual/native UI capture
was unavailable. No neural campaign, bundle release or publication was performed.

The following 6 September entry and later historical sections retain their original dates.
The generated roadmap-state block remains owned by its existing YAML generator.

Grok lots of 8 September 2026: G00 isolated the two Rust gate failures;
G01/G03/G04/G02/G14/G15/G17/G23 and G18 preparation were implemented on the
existing app. A00–A09 remain Astra. Frontend `npm --prefix app run check`
passed 159 tests after these lots. The full Rust/Python source gate was not re-run.

Development handoff, 6 September 2026: [Cursor / Grok 4.6](HANDOFF_GROK.md).
AE9.4.6 (R3) admits Lanczos native16 in the existing macOS Upscale form without treating
the screen preview as 16-bit proof. Commit `c18c01c` is on `codex/macos-local-workflow`.
Local `check-local.sh` is green. Browser E2E includes a mocked 16-bit source that keeps the
8-bit preview disclaimer; it still does not deposit a real TIFF16. React Doctor remains
76/100 with 35 pre-existing warnings. An ad-hoc signed `.app` was rebuilt (Portly
`tmp_0eaea873`); the sidecar started three times without repair. That does not
qualify a native TIFF16 walkthrough inside the packaged UI.

## Implemented and tested

### Practical macOS upscale alpha and evidence viewer

- Tauri 2, React, Vite, Base UI and StyleX provide an offline U1 shell whose default surface
  accepts one image, offers direct 2×/4× or progressively disclosed custom dimensions, prepares
  a confirmed local Lanczos CPU run and displays a local before/after result;
- a typed Rust bridge validates the source and destination, invokes the Python machine contract
  without a shell, reports the resolved runtime and opens the resulting file through a scoped
  local asset protocol;
- the practical surface derives a user-facing name from the source, previews the target pixel
  dimensions, delivers verified PNG/JPEG/WebP/TIFF beside the chosen folder, preserves ICC under
  the safe metadata contract and automatically renames conflicts without overwriting;
- single-image delivery presets now retain geometry, format, folder and filename template locally,
  without changing the engine or starting a render; custom names use the core's resolved dimensions
  and require a confirmed plan, including at 2×/4×;
- the native integration test selects an image through the macOS dialog and completes a real
  160×120 → 320×240 run with a qualified journal; Rust also repeats the real Lanczos lane when the
  project `.venv` exists;
- the previous U0 shell remains available for sessions, jobs, comparison workspaces and history;
  a completed single-image batch or its nested run can now reopen the verified result or prepare
  the same source, destination, format, geometry and recipe in Upscale without starting a process;
- a private native macOS index remembers the last completed single-image result; the empty
  Upscale surface discovers it without a root picker, rechecks source/output SHA-256 and proof
  structure, then offers an explicit reopen. Forgetting the pointer never deletes the result;
- Upscale and Queue can import a canonical local recipe after schema, hash, manifest and resolver
  validation, retain its exact domain, or export the current recipe through a macOS save sheet;
  scale, format and destination remain separate and import never starts a treatment;
- a macOS system dialog grants one evidence root dynamically; the capability exposes read-only
  filesystem operations, scan and file sizes are bounded, symlinks and future schemas fail closed;
- metrics remain separate raw axes, cross-device quality is separated from host timings, and no
  recommendation, telemetry or network path exists;
- light/dark UI, keyboard navigation, fixture tests, browser E2E and a local unsigned `.app` build
  are validated by the macOS workflow in `app/README.md`.
- local runtime checks and repairs are bounded and retryable; a failed controller is restarted,
  while the packaged PyInstaller child is accepted only inside Tauri's dedicated process group;
  model refresh retains the last inventory, and moved comparison proofs expose explicit relocalize
  or forget actions instead of an unbounded activity state;
- the macOS release now embeds a ready-to-run console helper bundle in `Contents/Helpers`;
  it avoids repeated one-file extraction and checks three real Rust-owned startups after signing,
  with no retry/repair and a five-second local release budget (the ten-second handshake limit is
  unchanged). An incomplete app never silently selects a development Python;
- the AE1 local gate passed on 4 September 2026 with 547 Python tests (2 allowed skips, 82.51%
  coverage), 40 Rust tests, 51 frontend tests, a 90/100 React Doctor scan, an ad-hoc signed app
  bundle, and a bundled-sidecar Lanczos 160×120 → 320×240 smoke.
- AE2 reduces the Simple macOS navigation to Upscale, File d’attente, Bibliothèque and Modèles,
  keeps the seven technical destinations in Lab, makes the primary action sticky without a second
  settings scroll, and restores focus after the native image dialog. The freshly built ad-hoc
  signed bundle bounded an initial controller handshake failure, exposed its repair action, then
  recovered the integrated sidecar with 2/2 engines ready. Its local gate passed on 4 September
  2026 with 547 Python tests (2 allowed skips, 82.51% coverage), 40 Rust tests, 55 frontend tests
  and all 15 Playwright paths, including keyboard and narrow-window coverage. React Doctor remains
  stable at 90/100 with 23 pre-existing maintainability warnings.
- AE3 adds a shared true-1:1 inspector to the single-result and multiversion comparisons. It
  separates Fit, 1:1, fixed steps and a 10–800% custom zoom; preserves the same relative centre;
  supports direct drag, Space-drag, keyboard and trackpad input; and can synchronize or separate
  views. A minimap, alpha checkerboard and local x/y, RGBA and luminance probe make pixel-level
  inspection explicit, including the logical-versus-physical Retina rule. The signed macOS app
  completed a real 480×300 → 960×600 Lanczos run and exposed its native colour probe. The 4
  September local gate passed with 547 Python tests (2 allowed skips, 82.51% coverage), 40 Rust
  tests, 61 frontend tests and all 15 Playwright paths; React Doctor remains at 90/100 with no
  design errors.
- AE4.0 freezes a portable source-pixel ROI contract before exposing an audition button. The plan
  records the oriented ROI, its bounded context crop, the exact output extraction and two to four
  distinct pixel treatments, so descriptive domain changes cannot fabricate A/B variants.
  Candidate cache identity additionally requires the resolved runtime;
  paths and display labels do not affect it. The local crop service normalizes EXIF orientation,
  preserves alpha and ICC, strips EXIF/GPS, and writes a private PNG. The full local gate passes
  with 557 Python tests (2 allowed skips, 82.58% coverage), 40 Rust tests and 61 frontend tests.
  AE4.1 now adds the local `audition run` orchestration, verified bounded cache, strict desktop
  controller request, native Tauri bridge and a direct-manipulation macOS surface. `Tester une zone`
  moves a source-pixel ROI by pointer or keyboard, compares distinct `Fidèle`, `Net` and optional
  experimental `Photo IA` treatments, exposes bounded progress/cancellation and renders successful
  candidates in Fit or true 1:1 with direct drag and Space-drag. A real Rust integration executes
  and reuses two pixel-distinct Lanczos treatments. AE4.2 retains an exact private hashed source
  ROI, randomizes blind A/B/C/D presentation while hiding timing/cache cues, adds Original,
  side-by-side, Wipe and screen-RGB Difference views with synchronized true-1:1 pan, and lets the
  human prepare the exact chosen treatment without auto-running the full image. Single, batch and
  recipe portability now preserve the allowlisted treatment profile, including measured Lanczos
  restoration. AE4 is done. The full local gate passes with 570 Python tests (2 allowed skips,
  82.55% coverage), 42 Rust tests and 65 frontend tests; all 16 Playwright paths pass. React Doctor
  reports no warning in the modified audition files; its whole-app baseline remains 75/100.
  AE5.0 is now in progress under Astra: the macOS Lab panel captures the commercial application,
  exact version/model/preset, local-or-cloud execution and declared output color space before a
  Finder-selected challenge is imported. Core and Tauri both verify the challenge/corpus identity,
  all eight unambiguous output geometries and a private `commercial-import-v1` receipt containing
  per-output SHA-256, dimensions, bit depth and detected ICC hash. No Topaz output or human vote has
  been fabricated; real imported results, vote preregistration and three evaluators remain open.
  The full local gate passes with 574 Python tests (2 allowed skips, 82.57% coverage), 42 Rust
  tests and 65 frontend tests; all 16 Playwright paths pass. React Doctor reports no warning in
  the new commercial-import component; its whole-app baseline remains 75/100.
  AE5.1 freezes a private byte-verified challenge snapshot before processing and retains originals,
  inputs and references in the session. Failed imports publish no partial session. Evidence ZIPs
  retain clean JSON bytes and cross-check snapshot hashes against receipts and runs; re-import and
  blind comparison remain usable after moving the session and deleting the caller's originals.
  Import bookkeeping durations are excluded from commercial inference aggregates. Real licensed
  corpus coverage, authentic commercial outputs and independent human evaluation remain open.
  The AE5.1 full local gate passes with 590 Python tests (2 allowed skips, 82.69% coverage),
  42 Rust tests and 65 frontend tests. No UI code changed in this lot; the 16 Playwright paths
  remain the preceding AE5.0 run, not a new browser validation.
  AE5.2 adds a content-bound local exploratory voting protocol, an explicit case-coverage report
  and strict collection checks. Duplicate identities cannot inflate the evaluator count; missing
  responses, abstentions and source-session exclusions stay visible. Protocols are retained with
  reports. Registration is not a trusted timestamp or proof of independent humans, and does not
  replace the deferred August document study. No genuine Topaz session or human study was run.
  The complete AE5.2 local gate passes with 611 Python tests (2 allowed skips, 82.75% coverage),
  42 Rust tests and 65 frontend tests; 21 new tests exercise registration, package consistency,
  case accounting, collection and the CLI. No new browser or installed-bundle validation is claimed.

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
- `docs/CLI_REFERENCE.md` is generated from the Typer tree and checked for drift in tests and
  the local source/release gates, completing roadmap item M6;
- a versioned backend catalog and `models backends` probe retain package versions, requested and
  actual providers, licences, serialization risks, and an environment fingerprint;
- the ncnn versus ONNX Runtime bakeoff is fail-closed and remains `pending-hardware`; no portable
  runtime has been selected from package availability alone;
- ten versioned evaluator manifests cover every registered metric/protocol exactly once and retain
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
- twelve validated built-in model manifests, including a byte-pinned Real-ESRGAN
  x4plus safetensors research control whose licence and execution gates remain open;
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

The seam metrics remain instrumentation, not calibrated pass/fail scores. The colour protocol is
now a float64 matrix-shaper comparison (`icc-lab-d50-deltae00-v2`, 8/16-bit RGB, XYZ D50 + Delta-E)
plus a Lanczos engine roundtrip on profiled patch charts. It is still exploratory: no product
threshold, no SeedVR2/CUDA colour loop, and no 16-bit delivery. 16-bit sources are refused on the execution path instead of being silently quantized.
A SeedVR2 3B q8 color-chart roundtrip on this Mac preserved ICC and shifted chromatic
patches (sRGB, Display P3, and Adobe RGB interior mean ΔE00 ~0.07, max ~0.62) while Lanczos stayed at 0.
A same-seed sRGB replay matched every patch ΔE00 and every pixel; PNG hashes
differed only because LittleCMS timestamps sRGB profiles. Generated charts now
freeze that header date at 2026-01-01, shared with the smoke corpus.
PiSA and MFLUX workers copy source ICC. A Lanczos-vs-SeedVR2 sRGB comparison
joins patch ΔE00 without a winner. An exploratory S6 glyph chart records far-field addition, counter-fill, and stroke
deletion against a GT mask. On Mac, Lanczos and five SeedVR2 q8 seeds all had far-field
addition 0 and counter-fill 0; Lanczos near-field addition (0.17) is resample blur.
n=5 does not prove absence of hallucination. Line charts now also record shaft
beading (block-mean luma vs the shaft 90th percentile) and junction halo. On Mac
×2, Lanczos and one SeedVR2 q8 seed both had far-field 0 and stroke-break 0.
Lanczos corridor/halo (0.16 / 0.25) is resample at the crossing; SeedVR2 is
thinner (0.05 / 0.09) but beads on the diagonal (0.26). Exploratory only.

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

### Mac mini M4 · MFLUX SeedVR2 7B q8 (executed, exploratory)

Same two smoke cases. One load reused. Precision `verified` fp16. Reproducibility
`unqualified` (Metal kernel cache, same as other MFLUX sessions). Not a recommendation.

| Field | Value |
|-------|--------|
| Session | `benchmarks/mflux-seedvr2-7b-q8/20260813T173142Z_mflux-seedvr2-7b_433216d3` |
| Bundle | `evidence/mflux-seedvr2-7b-q8/mflux-seedvr2-7b-q8.zip` (verified) |
| Load | 165 s · reuse 2 |
| Infer clean / seams | 51.6 s / 95.0 s |
| MLX peak | 11.82 / 11.86 GB (abort threshold 20 GB, not hit) |
| PSNR clean / seams | 29.18 / 11.41 dB |
| vs 3B q8 PSNR | 3B higher on clean (30.69); 7B higher on seams (11.41 vs 10.04). Lanczos seams ~12.7 dB. |
| Blind A/B | `evaluations/seedvr2-7b-q8-vs-3b-q8/` (created, not voted) |
| Provenance | `evidence/mflux-seedvr2-7b-q8/provenance-seedvr2-7b-assets.json` |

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

### Lab scoreboard + local source-gate hardening

- Consolidated auto-judge scoreboard (OCR / LPIPS / ROI / FaceNet / face-artifacts / redgradation family roll-up).
- Canonical gate: `scripts/check-local.sh` on the primary Mac, with `pip check`, full Ruff,
  strict mypy slice, generated-file drift checks, a 67% coverage floor and scoreboard smoke.
- GitHub Actions and Dependabot were retired by owner decision on 20 August 2026. Dependency
  review and optional Torch/Spandrel/Face/PaddleOCR profiles are now explicit local operations.
- The APFS Unicode-normalization skip is allowed only on Darwin and remains named in the local
  script; every other unexpected skip still fails the gate.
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

### Windows 11 · RTX 4080 · Real-PLKSR (executed smoke)

Executed locally on 14 August 2026 with Python 3.13.7, PyTorch 2.13.0+cu130,
Spandrel 0.4.2 and BF16. `doctor --require-cuda` reported one
`NVIDIA GeForce RTX 4080`. A separate live `nvidia-smi` reading on 15 August reported
driver 610.62; that value was not embedded in the session receipt. `cu130` identifies
the Torch CUDA 13.0 build, not a captured driver-runtime receipt.

| Item | Measured smoke result |
|------|-----------------------|
| Full-frame session | `20260814T233730Z_realplksr-nomos-webphoto-4x_38a4c14c` · 1/1 succeeded · run total 1.003 s |
| Tiled session | `20260814T233735Z_realplksr-nomos-webphoto-4x_d03dc2c5` · 2/2 succeeded · run totals 0.858–1.168 s |
| Model loads | 2.704 s full · 2.586 s tiled · one load per session |
| Peak allocation | 30.824 MB full · 27.521 MB tiled (PyTorch allocation, not total board VRAM) |
| Runtime | requested/resolved BF16 · CUDA · precision verified |
| Bundles | `evidence/rtx-4080/realplksr-full-frame.zip` and `realplksr-tiled.zip`, both verified locally |
| Blind package | `evaluations/rtx-4080/realplksr-full-vs-tiled/` created; votes not recorded |

This closes the Real-PLKSR execution part of R4 only. The sessions remain
`reproducibility_status: unqualified` because the checkpoint source revision is `main`
and the captured CUDA cache identity lacks a driver/runtime/device receipt.
There are too few repetitions and no quality floor for an S10 Pareto or speed claim.

### Windows 11 · RTX 4080 · Real-PLKSR repeated measure (executed 18 August 2026)

Local only, `scripts/rtx/realplksr-repeated.ps1 -SkipDownload`. Values copied
from `benchmarks/rtx-4080/realplksr-repeated/machine-summary.json`. Checkout
`c2882eb` with `git_dirty=true`. 160×120 → 640×480, warmup 2, measured 5,
CUDA sync before-and-after, driver 610.62, BF16.

| Lane | Case | tiles | p50 s | p95 s |
|------|------|------:|------:|------:|
| full-frame | technical-seams | 0/32 | 0.0508719 | 0.05542716 |
| full-frame | technical-alpha | 0/32 | 0.0658594 | 0.0702688 |
| tiled | technical-seams | 96/32 | 0.1293016 | 0.13465216 |
| tiled | technical-alpha | 96/32 | 0.1400969 | 0.15024854 |

Protocol-qualified `s10-warm-v1` timings on this smoke geometry only. Not a
quality floor, not energy, not Pareto. Transfer hashes:
`docs/rtx-4080-transfer-v1.md`.

### NVIDIA export workflow (checkout validated; pack to revalidate)

| Item | Value |
|------|--------|
| Command | `raster-upscale export nvidia` |
| Button | `START.html` → **Export / Test NVIDIA** · or `RUN_ME.ps1` |
| Output | `exports/raster-upscale-nvidia-<timestamp>/` + `.zip` |
| Doc | `docs/nvidia-export.md` |
| Smoke script | `scripts/rtx/rtx-4080-day.ps1 -SkipPiSA` (preferred) |

The current checkout workflow ran on the RTX machine; the regenerated export pack still needs
its own end-to-end replay. For another Windows run, use the pack or the current checkout. Bring
back `doctor-rtx-4080.json`, `evidence/rtx-4080/*.zip` and, if needed, only the blind
`evaluator-package.zip`—never the answer key before voting.

### Still open after the RTX smoke

- independent verification of both Real-PLKSR bundles on macOS and blind full/tiled votes;
- PiSA-SR CUDA smoke on the same local 4080 — last; research worker only;
  the isolated worker is in use as the research engine, not blocked by the missing
  upstream `LICENSE`;
- multi-rater human completion of the Mac blind packages;
- formal licence review text for SeedVR2/HF assets;
- calibrated seam thresholds on real tiled outputs.

### H2 2026 execution delta (13 August 2026)

The 90-day agent plan lives in `docs/ROADMAP_EXECUTION_2026H2.md`. It does not replace
this file or `docs/ROADMAP_TERRA_LUNA.md`. Week-1 hygiene started in this session:

- **R1 done (docs only):** dated watchlist + licence column in
  `docs/ROADMAP_TERRA_LUNA.md` and an addendum in `docs/STATE_OF_THE_ART_2026.md`.
  No engine was installed, downloaded, or evaluated. Next review: November 2026.
  S12 shortlist is recalculated at shootout open; nothing is grandfathered.
- **R2 closed by the owner (13 August 2026):** no GitHub issue or PR against
  `csslc/PiSA-SR`. PiSA stays **in use** as the isolated CUDA research worker.
  Still not a managed product slot: no inferred checkpoint licence, no managed
  download, no weight-bearing bundle until `LICENSE` exists **and** hashes are
  recorded. Draft issue text remains in `docs/pisasr-setup.md`.
- **R3 done (docs + code):** JPEG-only gain-map detection (ISO 21496-1 APP2 URN,
  Adobe `hdrgm:Version`, MPF secondary) records `gain_map` on batch inputs and
  deliveries. Policy is `strip`. `user-batch-v5` + v4→v5 `legacy-partial` migration;
  preflight warns and never fails. PNG/TIFF/WebP/HEIC and preservation remain out of
  scope. JPEG XL stays deferred after 1.0.
- **R17 drafted as `proposed` only:** `docs/adr/0001-wedge-document-text-first.md`
  and `docs/adr/0002-two-tier-engine-runtime.md` are not accepted. Catalog adds
  `windows-ml` (`probe-only`, pending-hardware). DirectML is annotated as a
  legacy control. No runtime was selected.
- **R7 done (read-only):** VOSR S0 report is
  `docs/examples/vosr-admission-report-v1.json`, outcome `research-external-only`.
  Code is Apache-2.0 at `25fbf8e6`. Weights / SD2.1 VAE / Qwen-Image VAE / DINOv2
  / decoder remain unhashed. No download, no worker.
- **R18 done (exploratory smoke):** slot `mflux-seedvr2-7b` shares the 3B worker.
  2/2 cases succeeded, bundle verified, A/B vs 3B q8 created (unvoted). 7B is not
  a recommendation. 11-case grid not run. Metal cache still `unqualified`.
- **R16 done:** `docs/roadmap-state.yaml` is the only item-status source
  (counts live in the generated table below). `STATUS.md` table is generated;
  `docs/ROADMAP_TERRA_LUNA.md` is normative. Local drift check:
  `python scripts/generate_roadmap_state.py --check`.
- **R15 done:** frozen identifier `hallucination-charts-v1` in
  `docs/benchmarks/hallucination-charts-v1.md`. CONTRIBUTING has a 30-minute
  Lanczos evidence walkthrough, executed here: bundle verified,
  glyph far-field/counter-fill/stroke-deletion = 0, near-field 0.169 (resample).
  Exploratory only.
- **R14 partial (research only):** profile `ntire-2026-perceptual-partial-v1`
  is `0.5*(1-LPIPS)+0.5*(1-DISTS)`. CLIP-IQA / MANIQA / MUSIQ / NIQE omitted,
  not guessed. Not a judge CLI default. Matrix 36-cell restatement: Seed 0.878
  vs Lanczos 0.736. No product badge.
- **R4 partial on the 4080 (14 August 2026):** Real-PLKSR BF16 full/tiled smoke
  succeeded (1/1 + 2/2), both bundles verify locally and the blind package exists.
  Off-box verification, votes and repeated S10 profiles remain open. PiSA remains a separate
  R4/M2 research-worker task. Never rent.
- **R11 partial (OCR is the document judge):** owner deferred human raters for
  this task. Real EN/FR page CER: ×2 Lanczos / ×4 Seed, both OCR. Seed loses
  to LR at every real ×2 cell. Synthetic text-ui (6 SeedVR2 cases): ×4 Seed
  agrees; ×2 moderate/severe n=1 disagrees across OCR. Digit CER unstable at
  ×4. No full 48-case SeedVR2 grid. No global winner.
- **R12 tooling only:** preregistration
  `docs/preregistrations/2026-08-document-x2x4.md` committed before further
  collection. `human_bt_model.py` tested on synthetic known-winner data. No new
  raters. Not S4, not G4.
- **R8 S0 only:** `aurasr-v2` planned manifest + assessment. Outcome
  `research-external-only` (`docs/examples/aurasr-admission-report-v1.json`).
  Code CC-BY-SA-4.0; HF card lists apache-2.0 — licences not inferred. No
  download, no Spandrel slot, no CUDA smoke. Never rent a GPU.
- **R10 partial:** `degradation-distribution-v1` spec, JSON Schema, deterministic
  generator, CLI `corpus generate-degradation-distribution`, and campaign YAML.
  8 families × {2,4} × {mild,moderate,severe} × 1 medoid = 48 cases.
  Lanczos **48/48** `…/20260813T182552Z_lanczos_b35f0930`. Holdout reserved empty
  (`final-test-only`, unused). `matrix_slice` reports severity/family strata and
  worst decile. SeedVR2 q8 is listed, not executed. Do not merge strata.
  Never rent a GPU.
- **R9 done (tooling + control, not an S8 claim):** isolated docTR
  `python-doctr==1.0.1` + torch 2.13; detector `db_resnet50`
  `79bd7d70…ca483`, recognizer `crnn_vgg16_bn` `0417f351…c087`. Keys
  `doctr_*`. Rankers `--engine paddle|doctr`. Control annotation ranking
  reproduces the Paddle scale-gate: EN ×2 Lanczos 12–0, ×4 SeedVR2 12–0
  (`evaluations/annotation-ocr-doctr-en/`); FR ×2 Lanczos 8–0, ×4 SeedVR2
  8–0 (`evaluations/annotation-ocr-doctr-fr/`). Exploratory / uncalibrated.
  No generic document claim.
- **§7.2 recorded (13 August 2026): never spend money.** No rented GPU, no paid
  cloud, no paid API. The first CUDA smoke ran on the local RTX 4080; all later CUDA
  work remains local-only.
- **§7 owner decisions still open:** R6 `literature-calibrated`, R17 document wedge and R17
  two-tier runtime. R13 readonly UI was accepted and implemented as the bounded U0 slice.

## Roadmap item status

<!-- roadmap-state:start -->
Source: `docs/roadmap-state.yaml` (updated 2026-09-04).
This table is generated. Edit the YAML, then run `python scripts/generate_roadmap_state.py`.
Counts: done 41, partial 16, open 3, deferred 0.


| ID | Status | Date | Note |
| --- | --- | --- | --- |
| I1 | `done` | 2026-08-11 | Hardening lot on main; release hash reconcile still a release-time step. |
| I2 | `done` | 2026-08-11 | Historical MFLUX sessions marked precision_unverified; requested/actual dtype split. |
| I3 | `done` | 2026-08-11 | Worker healthy/poisoned/closed and restart covered. |
| I4 | `done` | 2026-08-11 | Atomic writers on canonical records. |
| I5 | `done` | 2026-08-11 | Transactional evidence bundles. |
| I6 | `done` | 2026-08-11 | Worker stdout/stderr bounds. |
| I7 | `done` | 2026-08-11 | Worker environment allow-list. |
| I8 | `done` | 2026-08-20 | Critical tests and local extra profiles; unexpected skips fail the local source gate. |
| I9 | `partial` | 2026-08-13 | safetensors preferred; PiSA pickle quarantined. Checkpoint hashes still open for PiSA. |
| A1 | `done` | 2026-08-11 | Schema migrations + exported JSON Schema. |
| A2 | `done` | 2026-08-11 | Machine envelope and events. |
| A3 | `done` | 2026-08-11 | --json on automatable commands. |
| A4 | `done` | 2026-08-11 | Uniform exit codes. |
| A5 | `done` | 2026-08-11 | Hashed preflight and --dry-run. |
| A6 | `done` | 2026-08-11 | Conflict/overwrite policies. |
| A7 | `partial` | 2026-08-15 | Exact app source identity, hardware receipts v1 and runtime cache v2 are implemented; PiSA/SD2.1 asset hashes and the MFLUX Metal cache gate remain incomplete. |
| A8 | `done` | 2026-08-20 | Local-only release script builds, smoke-installs and hashes immutable artifacts; remote publication is intentionally absent. |
| A9 | `done` | 2026-08-11 | Model vs runtime contracts separated. |
| A10 | `done` | 2026-08-11 | Bundle privacy profiles. |
| J1 | `done` | 2026-08-11 | Job fingerprint and journal. |
| J2 | `done` | 2026-08-11 | Progress and conservative ETA. |
| J3 | `done` | 2026-08-11 | Cooperative cancellation. |
| J4 | `done` | 2026-08-11 | --resume / --rerun-failed / --retry. |
| J5 | `done` | 2026-08-11 | User batch. |
| J6 | `done` | 2026-08-13 | Canonical PNG vs derived delivery; gain-map strip recorded in v5. |
| J7 | `done` | 2026-08-11 | Intents and versioned recipes. |
| J8 | `partial` | 2026-08-13 | Headless manager exists; GUI manager is U5. |
| J9 | `done` | 2026-08-11 | Product geometry targets. |
| J10 | `done` | 2026-08-11 | Runtime cache identity; MLX Metal cache still unverified. |
| M1 | `done` | 2026-08-11 | Shared worker callback loop. |
| M2 | `done` | 2026-08-11 | Shared ranking loader. |
| M3 | `done` | 2026-08-13 | Registry + named profiles. NTIRE 2026 partial is research-only (LPIPS+DISTS). |
| M4 | `done` | 2026-08-11 | Service layer under CLI. |
| M5 | `done` | 2026-08-11 | All eleven sub-apps extracted. |
| M6 | `done` | 2026-08-11 | Strict mypy slice + generated CLI reference. |
| M7 | `partial` | 2026-08-13 | Catalog + probe exist; bakeoff pending-hardware. Windows ML listed, not selected. ADR 0002 proposed. |
| M8 | `partial` | 2026-08-13 | Ten evaluator manifests. None human-calibrated. docTR weights pinned; PaddleOCR weights not. |
| P1 | `done` | 2026-08-11 | Static comparison workspace. |
| P2 | `done` | 2026-08-11 | Reference-free postprocess sidecar. |
| P3 | `partial` | 2026-08-13 | Safe 8-bit delivery + gain-map detect/strip. libvips and 16-bit delivery still gated. |
| P4 | `open` | 2026-08-13 | Explainable advisor waits for G4. |
| S0 | `done` | 2026-08-13 | Admission gate live. VOSR and AuraSR-v2 reports are research-external-only. |
| S1 | `partial` | 2026-08-13 | q8 and 7B q8 smokes exist. Controlled fp16/bf16/q8 replay still open. |
| S2 | `partial` | 2026-08-20 | RTX smoke, local verify, transfer pack and common-case workspace exist. A pinned Real-ESRGAN safetensors research candidate and opt-in runbook are prepared, not executed; licence review, off-box Mac verify and blind votes remain. |
| S3 | `partial` | 2026-08-18 | Tiled CUDA outputs and seam-calibration-v1 instrument study exist. Holdout unused. No pass/fail, no tiled determinism claim, human review still required. |
| S4 | `partial` | 2026-08-13 | Preregistration exists. Owner deferred raters: OCR is the document-task judge. Not S4, not G4. |
| S5 | `partial` | 2026-08-13 | float64 ICC protocol + Mac SeedVR2 chart. No 16-bit delivery, no CUDA colour. |
| S6 | `partial` | 2026-08-13 | Glyph and line charts published as hallucination-charts-v1. Faces/textures/human missing. |
| S7 | `partial` | 2026-08-13 | 48-case spec + Lanczos 48/48. SeedVR2 executed on 6 text-ui medoids only. Holdout unused. |
| S8 | `partial` | 2026-08-13 | Real EN/FR scale-gate holds. Synthetic text-ui ×4 agrees Seed; ×2 mid/severe n=1 disagrees. Digits unstable at ×4. |
| S9 | `open` | 2026-08-13 | Face proxies exist; not a portrait gate. |
| S10 | `partial` | 2026-08-18 | RTX 4080 Real-PLKSR p50/p95 published from machine-summary.json on 160x120 smoke cases, n=5, git_dirty. No quality floor, energy or Pareto. |
| S11 | `partial` | 2026-09-04 | Challenge-v2 imports retain verified original snapshots and replayable ZIPs. Local exploratory vote protocols pin the package and case coverage; summaries reject duplicate/unregistered evaluators and report incomplete collection. No trusted registration, genuine Topaz session, licensed broad corpus or independent three-rater report. |
| S12 | `open` | 2026-08-13 | Shortlist recalculated at shootout open. No generative product add. |
| U1 | `done` | 2026-08-30 | The macOS app owns a persistent Python control plane with strict bounded v1 handshake, execution, pause, cancel and shutdown contracts. Rust replaces and re-handshakes a crashed generation while exposing no process secrets. The architecture-specific PyInstaller sidecar accepts only the fixed core CLI and controller module shapes, is resolved next to the packaged app before development runtimes, and passes a frozen-controller Lanczos execution smoke. Core catalog/model actions use the same bundled runtime without embedding PyTorch; the optional MLX research worker remains external. |
| U2 | `done` | 2026-08-29 | The macOS shell runs local 2x/4x Lanczos and optional experimental MLX with explicit content profiles, resolved engine/recipe visibility, durable recipe domain, explicit destination, progress, cancel and reduced-motion-aware activity feedback. Runtime probing is shared and bounded; the local diagnostic exposes Python, unified memory and per-engine status with retry. A skippable first-run guide and a keyboard-accessible, locally persisted Simple/Lab depth shared by upscale and queue complete the surface. |
| U3 | `done` | 2026-08-30 | The local multi-image queue adds accessible pre-run reorder, scoped previews, geometric workload projection and a Mac resource floor based on its largest sequential item; model and Metal-cache peak are explicitly excluded. It supports cancel, durable pause at the next item boundary, restart recovery, resume and targeted retry with one bounded model session. Intake is capped at 200 images and four concurrent local inspections, keeps stable order after deduplication, preserves valid images after partial rejection, names each rejected file and retries only failed preparations. |
| U4 | `done` | 2026-08-30 | The macOS app provides result, wipe and side-by-side views with synchronized zoom/pan for a single upscale and every durable successful batch item. Its durable two-to-four candidate grid restores hash-verified previews, raw Lab axes and up to eight local named regions storing relative center plus zoom. It displays screen RGB differences against version one, exports the visible crops as a provenance-labelled PNG and prepares hash-keyed ImageIO previews capped at 3072 px. The ephemeral cache stays outside evidence, rejects silent full-size fallback, and is bounded to 64 files and 512 MiB. |
| U5 | `done` | 2026-08-30 | The macOS Models screen provides a bounded native inventory, exact runtime and licence readiness, explicit hash verification, manual safetensors install/repair and separately confirmed removal. Its two allowlisted SeedVR2 assets can also be acquired from manifest-derived revision-pinned HTTPS URLs after exact licence acceptance. Downloads expose byte progress and estimated ETA, support cooperative interruption and HTTP Range/ETag resume, retain valid partials, and enforce a hard size cap, redirect HTTPS, declared size, SHA-256 and Safetensors scan before atomic publication. Network access is limited to the user-triggered asset acquisition; image processing, outputs and evidence remain local. |
| U6 | `done` | 2026-08-30 | Local history can reopen a hash-verified single-image result or prepare its exact recipe without auto-running. A private native macOS pointer discovers the last single-image result without a root picker, revalidates source/output hashes and proof structure, and offers explicit reopen or pointer-only forget. Upscale and the batch screen import/export canonical recipes after schema, hash, manifest and local-resolver validation. Lab exports an opt-in support-safe-v1 diagnostic through the macOS save sheet with a fail-closed allowlist and private atomic publication. It also creates a portable challenge-v2 from eight bundled, hash-verified synthetic cases, with no user content or absolute path, no overwrite, and an output-quality-only scope whose timings remain host-specific. |
<!-- roadmap-state:end -->

## Deliberately pending

- off-box verification and blind review of the RTX Real-PLKSR bundles;
- PiSA-SR execution on the target RTX; S10 quality floor, energy and Pareto on a shared corpus;
- licence resolution and immutable asset hashes for PiSA-SR, SD 2.1 and MFLUX-managed SeedVR2 files
  (PiSA worker in use; README Apache-2.0 but `LICENSE` 404; owner deferred
  contacting upstream; hashes still open);
- calibration of seam thresholds against real tiled/untiled results;
- engine-roundtrip colour calibration and 16-bit delivery (float64 matrix-shaper protocol exists);
- safe output EXIF reconstruction;
- larger human studies with confidence intervals;
- OSEDiff only after the existing candidates are measured;
- qualification produit des lots post-AE3 : audition ROI, moteur Mac fidèle/restauration,
  livraison professionnelle et port Linux.

## Next engineering slice

Use `docs/ROADMAP_AI_EFFORT_MACOS_LINUX.md` for the next product goals:

1. AE0 baseline and roadmap reconciliation is done without changing hardware evidence;
2. AE1 is done: local-runtime probes are bounded, repairable and retryable;
3. AE2 is done: the Simple macOS path has four destinations and groups evidence in a Library;
4. AE3 is done: the shared comparator provides true 1:1 geometry, native pixel inspection and
   synchronized or independent navigation;
5. AE4 is done: exact ROI audition, blind comparison, original/wipe/difference views and explicit
   full-treatment preparation are complete without silent execution;
6. AE5 is in progress: strict macOS import and replay receipts are implemented; real Topaz outputs,
   preregistered blind evaluation and three independent evaluators remain mandatory before any
   comparative claim.
7. AE9.0 freezes the [desktop output geometry contract](docs/desktop-output-geometry.md):
   the local Python controller can preview all six existing core sizing modes and execute custom
   geometry only with the confirmed plan hash. CLI and desktop plans, actual Lanczos outputs,
   orientation/alpha, PPI and stale-preview refusals are covered by real controller tests.
   At that contract-only stage, Tauri/React and history geometry remained open and the app stayed
   at 2×/4×; that stage did not claim UI, browser or installed-bundle validation.
   The 5 September 2026 full local gate passes with 654 Python tests (2 allowed skips, 82.91%
   coverage), 42 Rust tests and 65 frontend tests; 43 new tests cover the sizing contract.
8. AE9.1 connects all six sizing modes to the macOS single-image flow with labelled inputs,
   French decimals, cancel/retry, explicit preview confirmation and stale-response invalidation.
   Native execution and history preserve custom geometry without inventing a scale alias.
   A packaged-sidecar UI smoke selects a 160×120 fixture, previews width 600 without writing,
   renders the actual 600×450 PNG, and reopens its verified result and comparator at that size.
   Local checks pass: 654 Python tests (2 allowed skips, 82.93% coverage), 47 Rust, 86 Vitest
   and 16 Playwright flows. The existing model test now waits for its disabled refresh state to
   finish before keyboard activation; a new narrow-window check prevents the run action from
   sitting beneath the toolbar. React Doctor remains 75/100 and the scoped design detector
   reports no findings. The app bundle is ad-hoc signed, not notarized. Queue/ROI custom sizes,
   destination presets, naming tokens, multiple deliveries and colour qualification remain open.

9. AE9.2 adds local delivery presets (create, apply, replace, remove/undo, reload on storage conflict)
   and deterministic filename tokens `{name}`, `{width}`, `{height}`, `{index}` across CLI, native
   preview/execution and verified history. Batch schema v6 retains the template; v5 remains frozen
   and readable, while the library accepts v6 and continues to reject unknown future versions.
   The 5 September full local gate passed: 681 Python tests, 2 allowed skips, 82.97% coverage,
   47 Rust tests and 103 frontend tests, including v5/v6 library regressions; all 16 Playwright
   flows pass. Browser verification covers preset persistence, explicit application, stale naming
   approval, invalid rules, undo and cross-window conflicts. The input-font regression checks actual
   computed sizes; the reset no longer replaces the component's explicit input font size.
   A real packaged-sidecar smoke saved and applied a width-600 JPEG preset, previewed without
   creating files, delivered `0001-output-preview-600x450.jpg`, checked 600×450 pixels and source/output
   SHA-256, then recognized all three evidence records in the library and reopened the result after
   restarting the final bundle, with its original template. The initial native runtime handshake
   timed out and recovered using the existing bounded repair action; cold-start reliability remains
   an AE11 concern. The packaging smoke reader now waits for complete queued lines, fixing the false
   timeout caused by mixing `select` with buffered text reads. React Doctor stays at 75/100; the
   scoped design detector reports no findings. This is an ad-hoc signed alpha, not notarized and
   not an MLX/Topaz quality or speed qualification. Multiple deliveries, colour qualification,
   per-image queue settings and the Linux GUI remain open.

10. AE11.1 reproduces the one-file controller startup failure in the real Rust owner, rules out
    the stdout reader and environment allowlist, and replaces runtime extraction with a macOS
    console helper bundle. PyInstaller's BUNDLE layout separates signed code from sealed data;
    both nested and outer ad-hoc signatures pass strict verification. The first three startups of
    the final signed helper take 0.83/0.39/0.38 seconds without recovery. The app opens the prior
    result, previews without creating files, delivers a new 600×450 JPEG with the same SHA-256 as
    the prior package, then reopens both versions after a verified process shutdown and restart.
    Source bytes remain unchanged. The permanent build gate exercises the final helper through
    Rust, rejects retries and requires each startup to stay below five seconds. Full diagnostics
    and qualification limits are in `docs/macos-runtime-startup.md`; first execution on a new
    Mac/account, Developer ID signing, notarization, Intel and the rest of AE11 remain open.
    The full local gate passes with 681 Python tests (2 allowed skips, 82.96% coverage),
    49 Rust tests and 103 frontend tests. No frontend source or engine output contract changed.
    A ditto ZIP roundtrip to another directory preserves the strict bundle signature and passes
    three more Rust-owned startups in 0.99/0.40/0.47 seconds, without recovery.

11. AE9.3.0 adds a [multiple-delivery core/CLI contract](docs/multiple-deliveries.md): 1–8
    PNG/JPEG/WebP/TIFF outputs reuse one verified canonical master without inference. Preview
    hashes bind exact destinations and geometry; exclusive publication never overwrites a late
    rival. Source snapshots, per-output verification, partial failures and cooperative cancellation
    are recorded in a separate delivery-set v1 journal, not a fabricated AI run. Read-only inspection
    checks parent/source linkage, output hashes, dimensions, alpha, ICC, metadata and requested PPI.
    This is deliberately a core/CLI slice: desktop controller, Tauri/React, Library integration,
    packaged-app validation and professional colour remain open. The current installed bundle
    still represents AE11.1 and has not been rebuilt for this contract-only work.
    The full local gate passes with 726 Python tests (2 allowed skips, 83.11% coverage), 49 Rust
    and 103 frontend tests. Forty-five new tests cover the core/CLI and exclusive publication.
    A separate real CLI smoke reuses the AE11.1 bundle's saved 600×450 master, previews without
    creating outputs, then publishes and reinspects PNG 600×450, JPEG 300×225, WebP 200×150
    and TIFF 600×450 at 300 PPI. The PNG's decoded pixels match the master and all original
    source/master/run hashes remain unchanged. No new browser, installed-UI or AI quality test
    is claimed.

12. AE9.3.1 is integrated and verified on the development Mac, not a general release certification. A strict desktop
    command, private request transport, Tauri preview/execute/inspect bridge and contextual
    result panel expose multiple deliveries without inference. Exact names require confirmation;
    partial results and cancellation retain their journal. A failed final inspection explicitly
    withholds the verified-output claim and offers reinspection. A bounded local pointer index
    remembers the latest delivery set per result, not a new standalone Library collection.
    The complete local gate passes with 734 Python tests (2 allowed skips, 83.12% coverage),
    52 Rust and 107 frontend tests; all 16 existing browser E2E paths pass. The ad-hoc signed
    arm64 bundle creates and reinspects PNG 600×450, JPEG 300×225, WebP 600×450 and TIFF 600×450
    from an existing master, whose hash and decoded PNG pixels remain unchanged.
    Light/dark result captures and return focus were checked. A complete process quit and
    native relaunch preserve the receipt pointer; reopening reinspects all four outputs.
    The compact editor was recaptured and the UI detector returned no findings. Finish review
    identified long unbroken filenames; emergency wrapping was added and confirmed in the
    rebuilt signed bundle. The frontend gate still passes with React Doctor at 76/100.
    Native preflight cancellation returns to the editor. The evening follow-up qualifies the
    exact 960×640 native window (editor/receipt scrolling and fixed actions), destination selection
    into a different existing folder, and cooperative execution cancellation. In the three-file
    test, two outputs finish and verify; the pending third is cancelled and absent. Independent
    inspection confirms the partial receipt, unchanged master/run hashes and no resized scratch.
    An active encoder may finish before cancellation takes effect; immediate interruption is not
    claimed. Notarization and other-host qualification remain separate. See `docs/multiple-deliveries.md`.

13. AE9.3.2 indexes delivery sets in the existing Library, with explicit recorded-state labels,
    source/date/short-ID lookup and native reinspection before exposing verified file actions.
    The macOS filesystem scope now grants only the known hidden evidence child of an already
    user-authorized parent; direct selection, ungranted parents and symlinks are tested.
    The signed arm64 bundle finds five delivery sets among 17 development-root records and
    reinspects the partial set without inference: two successes and one cancelled target.
    Light 1320×820 and dark 960×640 captures support the review verdict on three resolved fixes.
    The final full local gate passes on 6 September 2026: 734 Python (2 allowed skips, 83.12%),
    53 Rust, 121 Vitest; all 16 existing E2E paths pass. React Doctor remains 76/100 (35 warnings).
    A prior run interrupted by the OS is not counted as a pass. Final Finder selection was not
    confirmed after a delayed automation response. Linux/Intel, notarization and professional
    color remain outside this qualification. Details: `docs/multiple-deliveries.md`.

14. AE9.4.0 closes a native TIFF precision guard bypass: RGB/RGBA 16-bit sources decoded into
    Pillow's 8-bit modes were incorrectly reported as 8-bit. Inspection now reads TIFF
    BitsPerSample before normalization, so preflight refuses execution without output or source
    mutation. Twenty-four new tests cover classic TIFF, BigTIFF, endian/compression variants,
    actual CLI rejection and unchanged 8-bit grayscale/RGB/RGBA normalization. Big-endian
    BigTIFF remains decoder-rejected on this host, not supported; four warnings record that limit.
    The complete 6 September local gate passes: 758 Python (2 allowed skips), 53 Rust and
    121 frontend tests. Four CLI cases also pass against the rebuilt ad-hoc signed macOS arm64
    helper; three Rust-owned startups take 1.12/0.52/0.42 seconds without repair. No new GUI,
    Linux/Intel, notarization or AI quality qualification is claimed. True 16-bit execution,
    native TIFF colour evaluation and professional ICC/alpha processing remain open.
    See `docs/color-pipeline.md` for the reproduction, evidence and next boundary.

15. AE9.4.1 implements an experimental native uint16 PNG transport and float32 planar Lanczos
    resampler for grayscale/RGB with optional alpha. Premultiplied filtering prevents hidden
    transparent colour from bleeding; identity preserves every sample, including hidden colour.
    ICC bytes are carried unchanged, not transformed. Eighty regressions cover independent PNG
    filters/byte decoding, float64 Lanczos oracles, low bits, alpha and malformed/bounded inputs.
    A local 24-case protocol passes identity/upscale/downscale for gray, gray+alpha and RGB/RGBA
    with sRGB, Display P3 and Adobe RGB. Its report is `experimental-core-only`, not an AI run
    or quality ranking. The native modules and protocol lint are included in the permanent
    local gate. Production execution and deliveries still refuse 16-bit input; no GUI change
    or bundle rebuild is claimed. TIFF transport, linear-light colour, engine contracts, export
    integration, large images and packaged/cross-platform qualification remain open.
    The final unchanged-source gate passes: 838 Python (2 allowed skips, 83.41% coverage,
    4 existing BigTIFF decoder warnings), 53 Rust and 121 frontend tests. An earlier pass whose
    shell script was edited while running is not counted. A separate 1280×720 → 2560×1440
    RGBA/P3 smoke reopens the exact computed samples and ICC in 1.07 seconds, with about
    393 MiB maximum RSS; clipping on random transparent samples is reported, not hidden.
    Details and replay command: `docs/color-pipeline.md`.

16. AE9.4.2 adds explicit same-profile linear-RGB resampling: float64 ICC TRC decode/encode
    surrounds float32 planar filtering; alpha is premultiplied after colour decoding and is
    never gamma-transformed. The existing encoded mode remains the default. Profile admission
    bounds metadata and checks all 65,536 uint16 codes for finite monotonic decoding and an
    inverse within one code; unsupported LUT pipelines, device links and invalid profiles fail.
    Forty-two new regressions include independent light averages, float64 2D Lanczos, unequal
    coverage, hidden colour, tabulated curves and ICC type-4 offsets. A separate 18-case local
    protocol passes for sRGB/P3/Adobe RGB with RGB/RGBA and three sizes. The 3.69 MP RGBA/P3
    smoke reopens the computed samples and ICC in 1.63 seconds; clipping is explicitly reported.
    This remains experimental core work, not a general ICC CMM, AI benchmark or production
    16-bit activation. TIFF, destination transforms/BPC, real-image qualification and bundle
    integration remain open. Details: `docs/color-pipeline.md`.
    The final frozen-source local gate passes with 880 Python (2 allowed skips, 83.54% coverage,
    4 existing BigTIFF warnings), 53 Rust and 121 frontend tests; Ruff and mypy pass as well.

17. AE9.4.3 adds an experimental `export native16` CLI with bounded native TIFF/BigTIFF
    transport, alongside the existing PNG codec. RGB/grayscale, declared alpha, both endian
    orders, strips/tiles and separate planes are covered. Orientation and associated alpha
    are normalized and recorded; no missing premultiplied precision is invented. TIFF and
    PNG outputs are reread and compared to computed uint16 samples and original ICC bytes
    before exclusive publication with a separate conversion receipt. Failure cleanup preserves
    concurrent or modified files. The tifffile pin retains the project's Python 3.11 floor;
    NumPy 2.5 deprecation warnings remain visible. See `docs/native16-conversion.md`.
    The frozen-source local gate passes with 957 Python tests (2 allowed skips, 83.56% coverage,
    152 warnings), 53 Rust and 121 frontend tests. The rebuilt ad-hoc signed arm64 bundle
    passes strict signature checks and three Rust-owned startups in 1.12/0.38/0.40 seconds
    without repair. Eight native conversion cases and four ordinary-run precision refusals
    pass against the exact final signed helper. A BigTIFF/P3 conversion smoke is now permanent
    in the local sidecar build. This is not a new GUI or AI engine feature: Library, queue,
    production 16-bit engine/master integration, destination ICC transforms and real-image
    qualification remain open, as do Linux/Intel and notarization. No GitHub jobs were added.

18. AE9.4.4 freezes the end-to-end precision contract without activating 16-bit execution.
    Source depth, working space, compute precision, master encoding and delivery lane are
    separate from neural `dtype`. The capability matrix admits current 8-bit engines,
    experimental `export native16`, and a contract-only Lanczos native16 path. Historical
    v1/v5 runs remain readable; smuggled native16 fields are rejected; native16 plus an
    unqualified worker is refused before any output directory exists. Recipe v1 hashes are
    unchanged; execution identity includes a dedicated precision digest so uint8 and native16
    cannot share a cache key. See `docs/precision-contract.md`. No GUI toggle, new engine or
    dependency is included. The production 8-bit bit-depth guard is preserved.
    Local evidence, 6 September 2026: ruff, mypy contracts slice, generated schema/roadmap
    checks, 121 Vitest and 53 Rust (the commercial-challenge test timed out at 20s during a
    loaded `check-local.sh` run, then passed in 13.13s when replayed alone). Pytest:
    971 passed, 2 allowed skips, 83.64% coverage. Fourteen new contract tests. This is not a
    16-bit GUI, AI engine or Topaz qualification.

19. AE9.4.6 / R3 admits a single-image Lanczos native16 path in the existing macOS Upscale
    form and delivery panel. Desktop `--bit-depth 16` is allowlisted for one Lanczos PNG/TIFF
    source; SeedVR2, JPEG/WebP and physical PPI stay refused. Screen preview, probe and diff
    are labelled 8-bit and are not native16 proof. Library reads run.json v7 and
    delivery-set v2, and refuses `native16-conversion` receipts as AI runs. Multi-image
    queues and the frozen user-batch-v6 JSON Schema remain 8-bit. Local evidence,
    6 September 2026, Portly job `tmp_16900255`: ruff/mypy/generated checks, frontend
    `npm run check`, 55 Rust tests and pytest 983 passed / 2 allowed skips, 83.63%
    coverage. Browser E2E: historical 16 passed (`tmp_8a3742d7`) plus one mocked
    16-bit source that keeps the 8-bit preview disclaimer (`tmp_c6656e80`; not a
    real TIFF16 deposit). React Doctor 6 September 2026: 76/100, 35 warnings,
    same score as the last documented AE9.3.2 baseline (`tmp_ee68554b`). Ad-hoc
    `.app` rebuilt and sidecar start verified (`tmp_0eaea873`, 1.36 / 0.58 /
    0.56 s). A native TIFF16 walkthrough in that packaged UI is not claimed.
    Follow-up commit `9213335`: `BatchRunner` declares the Pillow runtime when a
    native16 Lanczos batch skips the model session, so `run_upscale_blocking`
    returns a verified TIFF16 delivery instead of `preuve runtime absente du
    batch`. A packaged-UI click is still not claimed.

20. R4 / AE6 local bakeoff on Darwin arm64, 6 September 2026. Protocol
    `docs/r4-bakeoff-protocol.md` was frozen before fetch. RealPLKSR Nomos
    was fetched with `--accept-license CC-BY-4.0` (SHA-256 `9be0228f…`,
    29_590_440 bytes). Same `smoke-v0.2` corpus
    (`751f3a1d…`) for Lanczos, RealPLKSR MPS fp32, and SeedVR2-3B q8.
    Quality n=1 on `clean-photo-01`, `text-ui-document-01`,
    `technical-seams`: RealPLKSR beats Lanczos only on the photo case
    (+1.01 dB) and loses on text and seams with much larger colour bias.
    SeedVR2-3B q8 has higher photo/text PSNR and worse seams, at
    118–188 s wall-clock. Timing `adapter-infer` on `clean-photo-01`
    (warmup=2, n=5): Lanczos warm p50 8.49 ms; RealPLKSR load 3.87 s,
    first 1.16 s, warm p50 0.150 s. SeedVR2 warm p50 was not obtained
    (first measure session left `pending` after the 45-minute Portly job
    died). Resume then failed because warmup PNGs were written under
    session `scratch/`, outside the worker `run_directory`. That scratch
    path now lives under `outputs/<case>/scratch`. p95 is not published.
    Decision: **non retenu** for a conservative product slot besides
    Lanczos; **preuves insuffisantes** for perceived-quality ranking. No
    catalogue addition, no Topaz, no 7B/PiSA/Real-ESRGAN. See
    `docs/r4-bakeoff-results.md`.

21. R5 / AE10 starts from `docs/r5-per-image-contract.md`. The macOS
    queue already has one global recipe, per-item resolved geometry, and
    pause/resume. `user-batch-v6` stays frozen and 8-bit. Core batch
    schema v7 records per-item `inherit`/`override` execution hashes;
    changing one item invalidates only that item. CLI `--item-param
    item-000001:key=value` overlays parameters without changing the
    envelope plan hash. The macOS queue exposes a Lanczos-only per-image
    checkbox mapped to that flag after the same path sort as the CLI.
    Mixed engine overrides are stored but not run yet. A 200-item light
    scheduling test covers CLI item ids, skip collisions, and one
    isolated Lanczos override without 200 neural inferences. CLI
    `--item-geometry item-000001:scale=4` overlays 2×/4× without changing
    the envelope plan hash. The macOS queue exposes a per-image scale
    checkbox (the other 2×/4× factor) mapped to that flag. CLI
    `--item-format` and `--item-model` overlay delivery or engine without
    changing the envelope plan hash. Distinct format is executed;
    distinct model is recorded then failed without a second session. The
    macOS queue exposes a per-image format select and the other-engine
    checkbox. Resume keeps the envelope plan hash when a format or
    geometry overlay already rewrote the frozen item destination; source
    identity is still rechecked. Mixed-engine execution is still later.

The Windows/RTX transfer history remains in `docs/NEXT_GOAL_LUNA_SOL.md`; Mac and RTX performance
profiles are never merged.
