# Document gate v1

Owner decision (13 August 2026): **dual OCR is enough to judge the document
task**. Human raters are not required to close this local tranche. OCR still
does **not** judge look, artifacts, or product preference.

JSON: `docs/examples/document-gate-v1.json`.

Field exact is **page-presence** of the normalized GT string, not per-box crop OCR.
Synthetic GT is the frozen renderer copy in `synthetic_document_gt.py`.

## Page CER — real scans (FUNSD EN / XFUND FR, JPEG 50)

Both OCR engines agree on Seed vs Lanczos. n = 12 EN / 8 FR per scale.

| lang | ×2 Seed vs Lanczos | ×2 vs LR | ×4 Seed vs Lanczos | ×4 vs LR |
|------|--------------------|----------|--------------------|----------|
| EN | **Lanczos 12–0** | Seed loses to LR | **Seed 12–0** | both beat LR |
| FR | **Lanczos 8–0** | Seed loses to LR | **Seed 8–0** | both beat LR |

FR ×2 Lanczos vs LR still disagrees across OCR (Paddle: LR; docTR: Lanczos).

## Page CER — synthetic text-ui (R10, 1 medoid × 3 severities)

SeedVR2 6/6 `…/20260813T201735Z_mflux-seedvr2-3b_59b5afa3`. n = 1 per cell.

| scale | Both OCR agree | Notes |
|------:|----------------|-------|
| ×4 | **Seed** on mild / moderate / severe | Same direction as real ×4 |
| ×2 mild | **Lanczos** | Same direction as real ×2 |
| ×2 moderate / severe | **no** | Paddle vs docTR disagree; do not claim |

## Digit CER

×2 prefers Lanczos / LR. ×4 is **not** stable across OCR engines. No digit default at ×4.

## What this authorises

- Real scans, page CER: mild ×2 → Lanczos (never Seed); heavy ×4 → SeedVR2 q8.
- Synthetic ×4 page CER: same direction as real, n=1, exploratory.
- “Do not run Seed on a mildly degraded document” holds on real and on synthetic ×2 mild.

## What this does not authorise

- A single product default
- Averaging ×2 with ×4 or real with synthetic
- A synthetic ×2 moderate/severe claim
- Look / artifact preference, S4, G4, S11
