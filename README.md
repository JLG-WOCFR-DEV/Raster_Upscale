# Raster_Upscale

**GitHub:** [JLG-WOCFR-DEV/Raster_Upscale](https://github.com/JLG-WOCFR-DEV/Raster_Upscale)  
**Python package / CLI:** `upscale-lab` (historical name: *Upscale Lab*)

Raster_Upscale is a reproducible local laboratory for image super-resolution engines. It is the engineering foundation for a future open-source desktop upscaler. It is not yet a GUI, and no integrated neural model is declared superior to proprietary software without target-hardware and human validation.

## What this repo is

| Layer | Status |
|-------|--------|
| Benchmark core + CLI | ✅ installable (`pip install -e .`) |
| Auto judges (OCR, LPIPS, redgrad, face, campaigns) | ✅ |
| Mac SeedVR2 q8 evidence | ✅ (run locally; large files gitignored) |
| NVIDIA / Real-PLKSR | pack: `upscale-lab export nvidia` |
| Desktop GUI | ❌ deferred until rankings justify it |

**Not published in git (by design):** model weights, benchmark sessions, corpora copies, evidence ZIPs, `.venvs/`. Regenerate with scripts/docs below.

Version **0.5.0** adds the missing evidence and evaluation layer:

- static blind A/B evaluations generated from completed benchmark sessions;
- separate fidelity, perceived-detail, artifact and overall-preference questions;
- deterministic candidate randomization and a separate answer key;
- local browser vote persistence, JSON export and descriptive aggregation;
- benchmark-session audits and portable evidence ZIPs;
- per-file SHA-256 verification, safe extraction and structured path redaction;
- automatic evidence packaging in the RTX Real-PLKSR and Mac SeedVR2 scripts;
- a dedicated PiSA-SR CUDA smoke runner;
- all model-session, checkpoint-cache, corpus, ROI, seam, colour and report functions retained from 0.4.

No neural checkpoint was executed in the Linux build environment used to produce this release. It has no CUDA or Apple MLX device. Neural output quality remains a target-machine measurement, not a release claim.

## Core setup

Python 3.11 or 3.12 is recommended for the benchmark core. Research engines use isolated environments when required.

Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

Or use `scripts/bootstrap.ps1` / `scripts/bootstrap.sh`.

## Inspect the environment and model slots

```bash
upscale-lab version
upscale-lab doctor
upscale-lab session inspect path/to/session
upscale-lab session compare path/A path/B
upscale-lab models list
upscale-lab models validate
upscale-lab campaign validate campaigns/degradation-matrix-v1.yaml
upscale-lab judge run --session path/A --session path/B --lpips --redgradation
```

`doctor` records Python, OS, CUDA, MPS, MLX, package versions, model-cache location, and automatic-judge readiness. Session inspect/compare debug incomplete metrics and A/B deltas — see [docs/debug-session.md](docs/debug-session.md). Campaigns and the degradation matrix: [docs/campaign-degradation-v1.md](docs/campaign-degradation-v1.md).  
Engine pick from measurements: [docs/engine-selection.md](docs/engine-selection.md).  
Market positioning (vs Topaz etc., honest): [docs/competitive-landscape.md](docs/competitive-landscape.md).  
Commercial A/B protocol: [docs/commercial-comparison.md](docs/commercial-comparison.md)
  (`export commercial-challenge` → Topaz → `import-session`).  
Real scanned forms: [FUNSD EN](docs/scanned-forms-v1.md) · [XFUND FR](docs/scanned-forms-fr-v1.md).

## Deterministic reference run

```bash
upscale-lab run \
  --model lanczos \
  --input path/to/image.png \
  --scale 4
```

An optional target-resolution reference enables known-reference metrics and colour-transport diagnostics:

```bash
upscale-lab run \
  --model lanczos \
  --input low-resolution.png \
  --reference original-high-resolution.png \
  --target-width 1920 \
  --target-height 1080
```

Each run is stored under `runs/<run-id>/` with `run.json`, a model-manifest snapshot, normalized images, previews, diagnostics and a standalone `report.html`.

## Smoke corpus and batch benchmark

The generator creates 32 content cases across eight families plus four technical sentinels:

```bash
upscale-lab corpus generate-smoke \
  --output corpus/smoke-v0.2 \
  --cases-per-family 4

upscale-lab corpus validate corpus/smoke-v0.2/corpus.json
```

Run the complete deterministic baseline:

```bash
upscale-lab benchmark run \
  --corpus corpus/smoke-v0.2/corpus.json \
  --model lanczos \
  --device cpu \
  --dtype uint8 \
  --output-root benchmarks
```

The runner loads a model once, processes complete images sequentially, extracts fixed ROIs after inference and writes a session record, one run per case, summary JSON, CSV and aggregate HTML report.

Family and exact-case filters can be combined:

```bash
upscale-lab benchmark run \
  --corpus corpus/smoke-v0.2/corpus.json \
  --model lanczos \
  --family technical \
  --case technical-seams \
  --case technical-alpha
```

Unknown case ids fail before the model is loaded.

## Blind A/B evaluation

Create a blinded comparison from two or more completed sessions using the same corpus:

```bash
upscale-lab evaluation create \
  --session benchmarks/model-a/SESSION_ID \
  --session benchmarks/model-b/SESSION_ID \
  --output evaluations/model-a-vs-model-b
```

Distribute `evaluations/model-a-vs-model-b/evaluator-package.zip`. It contains the viewer and assets but deliberately excludes `answer-key.json`. The evaluator sees source, optional reference and candidates A/B, but no model or session ids.

Validate the package before distribution:

```bash
upscale-lab evaluation validate evaluations/model-a-vs-model-b
```

After evaluators export their JSON votes:

```bash
upscale-lab evaluation summarize \
  --evaluation evaluations/model-a-vs-model-b \
  --votes votes/evaluator-01.json \
  --votes votes/evaluator-02.json \
  --output evaluations/model-a-vs-model-b-summary
```

The summary keeps fidelity, detail, artifacts and overall preference separate and also groups results by content family. See [docs/blind-evaluation.md](docs/blind-evaluation.md).

## Portable hardware evidence

Audit a completed session:

```bash
upscale-lab bundle audit benchmarks/ENGINE/SESSION_ID
```

Create a verified ZIP without model weights:

```bash
upscale-lab bundle create \
  --session benchmarks/ENGINE/SESSION_ID \
  --output evidence/ENGINE-SESSION_ID.zip
```

Verify or safely extract a received bundle:

```bash
upscale-lab bundle verify evidence/ENGINE-SESSION_ID.zip

upscale-lab bundle extract \
  --bundle evidence/ENGINE-SESSION_ID.zip \
  --output imported/ENGINE-SESSION_ID
```

Structured absolute paths are redacted by default; arbitrary free-form logs can still contain local paths. Every member is declared with its size, role and SHA-256 in `bundle-manifest.json`. See [docs/evidence-bundles.md](docs/evidence-bundles.md).

## Export pack for NVIDIA (RTX)

From the Mac lab, build a portable Windows pack with a big **Export / Test NVIDIA** entry point:

```bash
upscale-lab export nvidia
# → exports/upscale-lab-nvidia-<timestamp>/
# → exports/upscale-lab-nvidia-<timestamp>.zip
```

On the Windows + RTX machine: open `START.html` or run `RUN_ME.ps1`.  
Details: [docs/nvidia-export.md](docs/nvidia-export.md).

## Real-PLKSR on NVIDIA

Install the optional Spandrel runtime:

```powershell
pip install -e ".[dev,spandrel]"
```

Fetch and verify the pinned checkpoint after reviewing its licence:

```powershell
upscale-lab models fetch realplksr-nomos-webphoto-4x `
  --accept-license CC-BY-4.0
upscale-lab models verify realplksr-nomos-webphoto-4x
```

The target validation script runs the seam sentinel full-frame and tiled, creates one evidence bundle for each session and generates a blind full-frame-versus-tiled evaluation:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\rtx\realplksr-smoke.ps1
```

No Real-PLKSR result is bundled with 0.5.0 because the release environment has no NVIDIA GPU or checkpoint.

## PiSA-SR isolated CUDA bridge

PiSA-SR runs in a Python 3.10 environment isolated from the core. The persistent bridge exposes pixel and semantic controls, colour-fix choices, latent/VAE tile parameters, upstream timing and CUDA peak-memory records.

Setup and provenance requirements are documented in [docs/pisasr-setup.md](docs/pisasr-setup.md). After the required environment variables are resolved:

```powershell
.\scripts\pisasr\run-smoke.ps1
```

The script processes representative phone/JPEG and portrait cases and packages the session as evidence. The bridge remains experimental until executed on the RTX 4080 and until checkpoint/base-model licensing is resolved.

## MFLUX SeedVR2 on Apple Silicon

The 0.5 worker uses MFLUX's native MLX SeedVR2 3B path in a persistent process and pins `mflux==0.18.0`.

```bash
chmod +x scripts/mflux/setup.sh scripts/mflux/run-smoke.sh
./scripts/mflux/setup.sh
export UPSCALE_LAB_MFLUX_PYTHON="$PWD/.venvs/mflux-seedvr2/bin/python"
./scripts/mflux/run-smoke.sh
```

The script now emits a verified evidence ZIP. The first inference may download model assets through MFLUX/Hugging Face. Those assets are not yet managed or licensed by Upscale Lab. See [docs/mflux-setup.md](docs/mflux-setup.md).

## Diagnostics

For tiled Spandrel runs, the adapter reports every core boundary in final-output coordinates. The orchestrator measures discontinuity on `output − reference`, or on `output − bicubic(source)` when no reference exists. This avoids treating a legitimate scene edge as a seam merely because it crosses a tile boundary.

Known-reference runs also report channel bias, RGB bias magnitude, luma bias/MAE, chroma MAE and clipping. These values are currently computed in normalized encoded RGB; they detect transport regressions but do not replace a scene-linear ICC-aware colour pipeline.

See [docs/diagnostics-0.4.md](docs/diagnostics-0.4.md).

## External results

Outputs from another application can be normalized into the same run format without making that application a dependency:

```bash
upscale-lab import-result \
  --input low-resolution.png \
  --result external-upscale.tif \
  --reference original-high-resolution.tif \
  --label "External model" \
  --application "External application" \
  --application-version "1.0" \
  --model-name "Named preset"
```

A future session-level importer can place a complete external model across the same corpus. The current blind evaluator consumes completed benchmark sessions, not isolated imported runs.

## Current limits

The project still lacks:

- target-machine Real-PLKSR and PiSA-SR CUDA evidence (Mac SeedVR2 q8 evidence is present);
- immutable licence resolution for PiSA dependencies (SeedVR2 provenance notes exist);
- OSEDiff integration, conditional on measured value after PiSA-SR;
- deeper forensic face detectors beyond structural proxies (LPIPS/DISTS, OCR, FaceNet identity, face-artifact index, and source-redgradation are available);
- calibrated seam thresholds;
- professional scene-linear, wide-gamut and complete 16-bit colour handling;
- statistical confidence intervals for multi-rater human evaluation;
- the Tauri/React desktop product.

See [STATUS.md](STATUS.md), [ROADMAP.md](ROADMAP.md), [docs/lab-auto-judges.md](docs/lab-auto-judges.md), [docs/ocr-paddle.md](docs/ocr-paddle.md), [RELEASE_NOTES_0.5.0.md](RELEASE_NOTES_0.5.0.md), [docs/architecture.md](docs/architecture.md), [docs/benchmark-v0.md](docs/benchmark-v0.md), [docs/worker-protocol.md](docs/worker-protocol.md) and [HANDOFF_GROK.md](HANDOFF_GROK.md).
