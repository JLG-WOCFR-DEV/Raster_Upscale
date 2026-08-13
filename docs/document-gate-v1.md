# Document gate v1

Owner decision (13 August 2026): **dual OCR is enough to judge the document
task**. Human raters are not required to close this local tranche. OCR still
does **not** judge look, artifacts, or product preference.

Rebuilt with `scripts/metrics/document_gate_report.py` from Paddle and docTR
ranks that include a **native LR** condition. JSON: `docs/examples/document-gate-v1.json`.

Field exact here is **page-presence** of the normalized GT string, not a per-box crop OCR.

## Page CER (primary task judge)

Both OCR engines agree on Seed vs Lanczos. Native LR is now scored on both.

| lang | OCR | ×2 Seed vs Lanczos | ×2 vs LR | ×4 Seed vs Lanczos | ×4 vs LR |
|------|-----|--------------------|----------|--------------------|----------|
| EN | Paddle | **Lanczos 12–0** | Lanczos beats LR; Seed loses to LR | **Seed 12–0** | both beat LR |
| EN | docTR | **Lanczos 12–0** | LR beats Lanczos 6–5; Seed loses to LR 12–0 | **Seed 12–0** | both beat LR 12–0 |
| FR | Paddle | **Lanczos 8–0** | **LR beats both** | **Seed 8–0** | both beat LR |
| FR | docTR | **Lanczos 8–0** | Lanczos beats LR 6–2; Seed loses to LR 8–0 | **Seed 8–0** | both beat LR |

Stable calls:

- Mild ×2 page text → **Lanczos**, never Seed (Seed loses to the raw LR on every OCR).
- Heavy ×4 page text → **SeedVR2 q8**.
- FR ×2 “leave as LR” is **Paddle-only**. docTR prefers Lanczos over LR there. Do not claim a cross-OCR LR default for French ×2.

## Digit CER

×2: both OCR engines prefer Lanczos (and often the LR over Seed).  
×4: **the two OCR engines disagree** (docTR Seed, Paddle tie EN / Lanczos FR). No digit default at ×4.

## Field presence

Tracks page CER: ×2 Lanczos, ×4 Seed, both OCR engines. Absolute rates stay low.

## What this authorises

- Per-stratum document **task** calls named above.
- “Do not run SeedVR2 on a mildly degraded scan” is the strongest cross-OCR native-LR result.

## What this does not authorise

- A single product default
- Averaging ×2 with ×4, EN with FR, or CER with digits
- Look / artifact / overall preference
- S11 commercial claims
- Generic “better OCR” without naming the stratum
