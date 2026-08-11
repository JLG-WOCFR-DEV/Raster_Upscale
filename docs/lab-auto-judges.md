# Automatic judges in Upscale Lab (no human votes required)

This page consolidates Mac-side automatic ranking tools and current results.

## Judges

| Judge | Script | Better when | Primary use |
|-------|--------|-------------|-------------|
| **OCR CER** | `scripts/metrics/ocr_rank_sessions.py` | lower | text / UI / documents |
| **LPIPS / DISTS** | `scripts/metrics/lpips_rank_sessions.py` | lower LPIPS | general perceptual fidelity |
| **ROI / portrait** | `scripts/metrics/roi_rank_sessions.py` | lower LPIPS on face crops | portrait proxy |
| **Face identity** | `scripts/metrics/face_rank_sessions.py` | higher cosine | FaceNet ID proxy on portrait ROIs |
| **Face artifacts** | `scripts/metrics/face_artifact_rank_sessions.py` | lower index | structural oversmooth/HF residual on faces |
| **Source redgradation** | `scripts/metrics/redgradation_rank_sessions.py` | lower input MAE | LR cycle / anti-hallucination proxy |
| **Scoreboard** | `scripts/metrics/lab_scoreboard.py` | — | rolls up existing rank JSON |

Newly generated rank reports embed their versioned metric profile, descriptive 95% bootstrap
intervals, configured strata and a Pareto front with no implicit weighting. Metric direction is
resolved from the registry rather than guessed from the judge name. See
[`metric-registry.md`](metric-registry.md).

## Current Mac result snapshot (SeedVR2 q8 vs Lanczos)

| Judge | Outcome |
|-------|---------|
| OCR smoke waves 1–4 (FR flag) | SeedVR2 **22–0** (+8 ties) on text-rich pairs |
| OCR French synthetic corpus | SeedVR2 **16–0** |
| LPIPS full-frame all waves | SeedVR2 wins **every** shared case (**39–0**) |
| Portrait ROI LPIPS (face proxy) | SeedVR2 **12–0** (3 ROIs × 4 waves) |
| FaceNet cosine (portrait ROIs) | SeedVR2 **12–0** (mean cosine ~0.95–0.99 vs Lanczos ~0.63–0.76) |
| Face-artifact index (portrait ROIs) | SeedVR2 **12–0** (less oversmooth / lower HF residual vs ref) |
| Source redgradation (input cycle MAE) | **Lanczos 39–0** (expected: neural detail ≠ LR-invertible) |
| Human (1 rater, expanded package) | ~**95%** SeedVR2 overall preference |

**Lab default on Apple Silicon:** `mflux-seedvr2-3b` with `quantize_bits=8` (perceptual / OCR / face axes).  
Redgradation is a **separate conservative axis** — Lanczos wins cycle fidelity; SeedVR2 wins look/text/identity.

Report directories:

- `evaluations/ocr-auto-rank-mac-wave1234-fr/`
- `evaluations/ocr-auto-rank-french-text/`
- `evaluations/lpips-auto-rank-mac/`
- `evaluations/roi-portrait-rank-mac/`
- `evaluations/face-identity-rank-mac/`
- `evaluations/face-artifact-rank-mac/`
- `evaluations/redgradation-rank-mac/`
- `evaluations/lab-scoreboard-mac/` ← consolidated roll-up

## Commands

```bash
# OCR rank
export RASTER_UPSCALE_OCR_PYTHON="$PWD/.venvs/paddle-ocr/bin/python"
export RASTER_UPSCALE_OCR_LANG=fr   # or en
export PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True
"$RASTER_UPSCALE_OCR_PYTHON" scripts/metrics/ocr_rank_sessions.py \
  --session path/A --session path/B --rois \
  --output evaluations/ocr-auto-rank-...

# LPIPS rank
.venvs/mflux-seedvr2/bin/python scripts/metrics/lpips_rank_sessions.py \
  --session path/A --session path/B \
  --output evaluations/lpips-auto-rank-...

# Portrait ROI rank
.venvs/mflux-seedvr2/bin/python scripts/metrics/roi_rank_sessions.py \
  --session path/A --session path/B --lpips --family portrait \
  --output evaluations/roi-portrait-rank-...

# Face identity (optional: pip install -e '.[face]')
.venvs/mflux-seedvr2/bin/python scripts/metrics/face_rank_sessions.py \
  --session path/A --session path/B --family portrait \
  --output evaluations/face-identity-rank-...

# Face artifacts (no neural model)
.venvs/mflux-seedvr2/bin/python scripts/metrics/face_artifact_rank_sessions.py \
  --session path/A --session path/B --family portrait \
  --output evaluations/face-artifact-rank-...

# Source redgradation (LR cycle consistency)
.venvs/mflux-seedvr2/bin/python scripts/metrics/redgradation_rank_sessions.py \
  --session path/A --session path/B \
  --output evaluations/redgradation-rank-...

# Scoreboard from existing JSON (no recompute)
python scripts/metrics/lab_scoreboard.py \
  --include ocr-auto-rank-mac-wave1234-fr \
  --include ocr-auto-rank-french-text \
  --include lpips-auto-rank-mac \
  --include roi-portrait-rank-mac \
  --include face-identity-rank-mac \
  --include face-artifact-rank-mac \
  --include redgradation-rank-mac \
  --output evaluations/lab-scoreboard-mac
```

## Interpreting multi-judge disagreement

When perceptual judges prefer model A and redgradation prefers model B:

- A is likely **synthesizing** high-frequency content (sharper text, skin, texture).
- B is likely **closer to a linear resampler** (projects back to LR cleanly).

That is a product trade-off, not a single “winner.” Report both axes.

The confidence intervals in automatic reports describe case variation only. They are not
multi-rater confidence intervals and do not upgrade the historical one-rater snapshot into a
commercial comparison.

## Real scanned documents

| Campaign | Path |
|----------|------|
| FUNSD EN | `evaluations/campaigns/scanned-forms-v1/` |
| XFUND FR | `evaluations/campaigns/scanned-forms-fr-v1/` |
| Rollup | `evaluations/campaigns/real-scans-rollup/` |

OCR scale gate holds on EN+FR; annotation-GT OCR agrees. Seed is ~100× slower than Lanczos.

## Campaigns (matrix + unified judge)

| Piece | Path |
|-------|------|
| Degradation matrix corpus | `corpus/degradation-matrix-v1/` (36 cases) |
| Campaign YAML | `campaigns/degradation-matrix-v1.yaml` |
| Results | `evaluations/campaigns/degradation-matrix-v1/` |
| CLI | `raster-upscale campaign run\|judge` · `raster-upscale judge run` |
| Doc | `docs/campaign-degradation-v1.md` · `docs/engine-selection.md` |
| Summary | `evaluations/campaigns/degradation-matrix-v1/SUMMARY.md` |

On the matrix: LPIPS/face Seed; OCR **×2 Lanczos / ×4 Seed**; redgradation Lanczos. Campaign judge now auto-runs `matrix_slice` + `SUMMARY.md`.

## Debugging missing metrics / failed sessions

```bash
raster-upscale doctor                          # which judges are installable here
raster-upscale session inspect PATH            # coverage + suggestions + artifacts
raster-upscale session compare A B --metric reference_lpips_alex
```

See `docs/debug-session.md`.

## What these judges do **not** prove

- Superiority to commercial desktop products (Topaz, etc.) without the same protocol.
- Cross-vendor CUDA ranking (needs RTX evidence bundles).
- Biometric face verification (FaceNet cosine is a lab proxy on ROI crops, not a security system).
- That redgradation MAE alone should pick the product default (it often prefers pure resamplers).
- Legal redistributability of third-party weights beyond recorded provenance notes.
