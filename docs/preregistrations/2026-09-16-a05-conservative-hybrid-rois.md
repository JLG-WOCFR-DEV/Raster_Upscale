# Preregistration · A05 / HY-09 conservative hybrid ROIs

**Status:** registered 2026-09-16, **before** any A05 CNN measurement.
**This is not A05 closed.** It does not admit Real-PLKSR, Real-ESRGAN, or Texte.
**This is not a ranking.** `recommendation_status: not-evaluated`.

Machine copy: [`src/raster_upscale/corpus/builtin/a05-hybrid-rois-v1.yaml`](../../src/raster_upscale/corpus/builtin/a05-hybrid-rois-v1.yaml).
Protocol: [`docs/a05-conservative-corpus.md`](../a05-conservative-corpus.md).

## Hypothesis (instrument, not admission)

Before measuring a conservative CNN, the A05 corpus names where lashes, hair,
flat skin, S6 glyphs/lines, a real FUNSD word, a real XFUND-FR word, and a
flat logo live. A mean that « looks sharper » cannot hide a failure on one of
these boxes.

## Cells (declared separately)

| Split | Content | Scale | JPEG |
| --- | --- | --- | --- |
| Synthetic | smoke portrait / illustration 640×480 | ×4 in smoke; A05 also reports ×2 as its own cell | portrait recipe `82 − 3×variant` |
| Synthetic | S6 glyph chart, S6 line chart | ×2 and ×4, never fused | none (binary mire) |
| Real | FUNSD EN word | ×2 and ×4 | q=50, subsampling 2 |
| Real | XFUND FR word | ×2 and ×4 | q=50, subsampling 2 |

SEAL / NTIRE: synthetic and real stay in different tables. ×2 and ×4 stay in
different tables. No NTIRE composite as an admission score.

## Primary ROI set

Portrait (synthetic smoke, single-face variant): `lashes`, `hair-part`,
`skin-control`.
Document: `glyph-s6`, `line-s6`, `word-funsd`, `word-xfund`, `logo-flat`.

Judges are already in the lab: `face_art`, redgrad, S6 glyph/line charts,
OCR EN and OCR FR. They are **not** averaged. S6 stays open (no product
pass/fail).

## Exclusions

- Do not mix synthetic with real, or ×2 with ×4, in one mean.
- Do not admit Texte from a look-better mean.
- Do not add a popular engine that is not already on the A05 table.
- Do not requalify R4 Nomos numbers. Do not regenerate `smoke-v0.2`.
- Do not open A06 / Advisor from these overlays.

## What this file does not authorise

- HY-10 admission (`admis` / `rejeté` / `preuves insuffisantes`)
- A campaign run or evidence ZIP
- A product preset or mix mask
