# Preregistration · document readability ×2/×4 (bounded study)

**Status:** registered 2026-08-13. Collection **deferred** the same day: the owner
treats dual OCR (page CER, digit CER, field presence, native LR) as sufficient
to **judge the document task**. This file stays the protocol if a human
readability study is opened later.
**This is not S4.** It does not unlock G4, commercial claims, or a product default.

## Hypothesis (primary)

On **real scanned forms** (FUNSD EN + XFUND FR), at **×4** with JPEG degradation already in the locked corpora, independent raters prefer SeedVR2 3B q8 over Lanczos on **overall readability** more often than chance.

The ×2 cell is a **secondary**, predeclared contrast: existing auto OCR is Lanczos-led at ×2. The human study must not be used to overwrite that auto result.

## Primary criterion

- **One question:** overall preference for document readability.
- **One pair:** SeedVR2 3B q8 vs Lanczos.
- **One scale for the confirmatory test:** ×4.
- Fidelity, detail, and artifacts are collected but analysed as **separate** Bradley-Terry axes. They are not fused with overall.

## Practical margin

A 60/40 split (0.60 preference for SeedVR2 at ×4) is the smallest effect we treat as practically interesting. The local 1-rater pilot (~95 % overall on a mixed package) is **not** the design effect.

## Sample

- Target: 5–10 independent raters (not the 15-judgement S4 floor).
- At least 5 independent judgements per pair on a stratified subset of FUNSD/XFUND cases (both languages, both scales present in the package, ×4 is confirmatory).
- One rater (`jeje`) already exists on a **non-document** mixed package and is **excluded** from this confirmatory count.

## Stopping

Stop at 10 raters or when 5 independent ×4 overall judgements exist, whichever comes first. No optional peeking that changes the primary question.

## Exclusion / attention

- Exclude raters who fail a predeclared obvious-pair attention item.
- Exclude incomplete submissions (any required overall answer missing on ×4 items).
- Ties are allowed and counted as half-wins in Bradley-Terry.

## Analysis

`scripts/metrics/human_bt_model.py` (numpy MM, grouped bootstrap by rater).  
Report strengths **per question**. No composite. Compare to auto OCR/LPIPS on the same items without claiming calibration.

## What this study does not authorise

- S4 complete
- G4 / 1.0
- S11 commercial challenge
- Changing engine-selection defaults
- Averaging mild ×2 with heavy ×4
