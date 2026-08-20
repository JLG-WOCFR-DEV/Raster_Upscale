# Engine selection (from measured lab evidence)

This is a **decision aid**, not a product UI. Defaults below come from Mac mini M4
campaigns (SeedVR2 3B q8 vs Lanczos) on smoke + degradation-matrix-v1. Re-run campaigns
when engines or corpora change.

## Default on Apple Silicon

| Use case | Prefer | Why (measured) |
|----------|--------|----------------|
| General photo / mixed | **SeedVR2 q8** | LPIPS/DISTS win; human ~95% overall (1 rater) |
| Portraits / face look | **SeedVR2 q8** | ROI LPIPS, FaceNet cosine, face-artifact **sweep** |
| UI / text **heavily** downscaled (~×4) + harsh JPEG | **SeedVR2 q8** | OCR full-frame **×4 Seed 12–0** on matrix |
| UI / text **mild** (~×2) | **Lanczos** | OCR full-frame **×2 Lanczos 12–0** (over-restoration can hurt CER) |
| Max LR-cycle / anti-hallucination projection | **Lanczos** | Redgradation **36–0** and earlier smoke waves |
| Speed / no neural stack | **Lanczos** | Deterministic, no MLX worker |

**Lab default remains SeedVR2 q8** for “looks better / readable under hard damage.”  
Use Lanczos when the goal is **faithful resampling** or **mild-document OCR**.

## Multi-axis (do not collapse to one score)

| Axis | SeedVR2 q8 | Lanczos |
|------|------------|---------|
| LPIPS / DISTS | wins | — |
| Face identity / artifacts | wins | oversmooth proxy |
| OCR (hard ×4) | wins | collapses more |
| OCR (mild ×2) | often worse CER | wins |
| Source redgradation | loses | wins |

Disagreeing judges are expected: neural detail improves perception but is not LR-invertible.

## Document gate (S8, local tranche)

Owner: OCR is the document-task judge. Details: `docs/document-gate-v1.md`.

Page CER, Paddle + docTR, FUNSD EN + XFUND FR, JPEG 50:

| Language | OCR | ×2 | ×4 |
|----------|-----|----|----|
| EN (FUNSD) | Paddle and docTR | Lanczos | SeedVR2 q8 |
| FR (XFUND) | Paddle and docTR | Lanczos | SeedVR2 q8 |

Native LR (both OCR engines): Seed **loses to the LR at ×2** on every real cell. At ×4 both upscalers beat LR. Digit CER is **not** stable at ×4 (Paddle and docTR disagree). Synthetic text-ui (n=1/cell) reproduces ×4 Seed and ×2 mild Lanczos; ×2 moderate/severe disagree across OCR. Do not average ×2 with ×4, or page CER with digits.

## Degradation matrix rules of thumb

From `evaluations/campaigns/degradation-matrix-v1/matrix-slice/`:

1. If input was produced at **~2×** of target → try Lanczos first for OCR-critical docs.
2. If input was produced at **~4×** (or unknown phone screenshot of fine text) → SeedVR2 q8.
3. JPEG quality alone did **not** flip OCR winner; **scale** did.
4. Always report redgradation separately when “don’t invent” is a requirement.

## Commands to re-verify

```bash
export RASTER_UPSCALE_MFLUX_PYTHON="$PWD/.venvs/mflux-seedvr2/bin/python"
export RASTER_UPSCALE_OCR_PYTHON="$PWD/.venvs/paddle-ocr/bin/python"

raster-upscale campaign judge campaigns/degradation-matrix-v1.yaml
# → evaluations/campaigns/degradation-matrix-v1/SUMMARY.md
# → scoreboard/ + matrix-slice/
```

## Real scanned evidence (FUNSD + XFUND-FR)

| Corpus | LPIPS | OCR ×2 | OCR ×4 | Redgrad | Seed mean s/case |
|--------|-------|--------|--------|---------|-----------------:|
| FUNSD EN | Seed 24–0 | Lanczos 12–0 | Seed 12–0 | Lanczos 24–0 | ~47 s |
| XFUND FR | Seed 16–0 | Lanczos 8–0 | Seed 8–0 | Lanczos 16–0 | ~177 s (larger pages) |

Annotation-GT OCR **reproduces the same scale split** on both languages.  
Rollup: `evaluations/campaigns/real-scans-rollup/real-scans-rollup.md`.

Lanczos stays ~0.4–1.2 s/case on the same hardware (~100× faster).

## What is not decided yet

- Broader Gallica / admin FR archives beyond XFUND.
- Imported CUDA outputs (Real-PLKSR, later PiSA) vs SeedVR2 on identical inputs; hardware
  performance remains a separate per-host profile.
- Multi-rater human CIs.
- Commercial apps (Topaz, etc.) under the same protocol — see **`docs/competitive-landscape.md`**.

Docs: `docs/scanned-forms-v1.md`, `docs/scanned-forms-fr-v1.md`.
