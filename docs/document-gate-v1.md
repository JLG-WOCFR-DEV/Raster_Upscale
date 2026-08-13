# Document gate v1

Owner decision (13 August 2026): **dual OCR is enough to judge the document
task**. Human raters are not required to close this local tranche. OCR still
does **not** judge look, artifacts, or product preference.

Rebuilt with `scripts/metrics/document_gate_report.py`. JSON: `docs/examples/document-gate-v1.json`.

Field exact here is **page-presence** of the normalized GT string, not a per-box crop OCR.

## Page CER (primary task judge)

Paddle (new ranks with native LR) + previous docTR ranks. Both engines agree on Seed vs Lanczos.

| lang | OCR | ×2 Seed vs Lanczos | ×2 vs LR | ×4 Seed vs Lanczos | ×4 vs LR |
|------|-----|--------------------|----------|--------------------|----------|
| EN | Paddle | **Lanczos 12–0** | Lanczos beats LR; Seed loses to LR | **Seed 12–0** | Seed and Lanczos both beat LR |
| EN | docTR | **Lanczos 12–0** | not re-scored | **Seed 12–0** | not re-scored |
| FR | Paddle | **Lanczos 8–0** | **native LR beats both** | **Seed 8–0** | Seed and Lanczos both beat LR |
| FR | docTR | **Lanczos 8–0** | not re-scored | **Seed 8–0** | not re-scored |

## Digit CER (Paddle only)

Numbers do **not** copy the page-CER ×4 flip.

| lang | ×2 | ×4 |
|------|----|----|
| EN | Lanczos 11–1; native LR beats both | **tie 6–6**; Seed beats LR, Lanczos beats LR |
| FR | Lanczos 8–0; Lanczos beats LR, Seed loses to LR | **Lanczos 4–2**; native LR beats Seed |

If the downstream task is **digits**, do not follow the page-CER ×4 Seed default.

## Field presence (Paddle only)

Tracks page CER more than digits: ×2 Lanczos, ×4 Seed. Absolute rates stay low (EN ~0.04–0.12, FR ~0.14–0.33).

## What this authorises

- Per-stratum document **task** calls: mild ×2 → Lanczos (or leave LR on FR); heavy ×4 → SeedVR2 q8 for page text.
- Digit-critical forms: prefer Lanczos / LR; Seed is not the digit winner.

## What this does not authorise

- A single product default
- Averaging ×2 with ×4, EN with FR, or CER with digits
- Look / artifact / overall preference (that is still human, still not S4)
- S11 commercial claims
- Generic “better OCR” without naming the stratum
