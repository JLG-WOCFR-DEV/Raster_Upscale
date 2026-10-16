# Preregistration · HY-14 S6 glyph hardening

**Status:** registered 2026-09-16, **before** any SeedVR2 run under this protocol.
**S6 stays open.** This lot does not mint a product pass/fail.
**HY-10 admitted no CNN.** None is added here.

Latin v1 chart: unchanged `write_glyph_chart` (`hallucination-charts-v1`).
HY-14 family: `hallucination-charts-hy14-v1`.

## Charts (additional, not a replacement)

| id | Geometry | Why |
| --- | --- | --- |
| `s6-latin-v1` | digits 0–9, cell 8 px, no system font | identity of the published v1 mire |
| `s6-counters-806` | 8 / 0 / 6 only, cell 12 px | larger closed counters |
| `s6-fr-digits` | French **1** (flag) and **7** (crossbar), cell 8 px | engines that “correct” a digit |

No TrueType, no OCR, no VLM.

## Seeds (declared, not a sweep)

`2026091410` … `2026091420` (n=11, one evaluation each).
Picking the best seed is forbidden. Exploratory n=5 seeds `0–4` is **not** this study.

## Engines

| Voie | Model | This lot |
| --- | --- | --- |
| Anchor | `lanczos` CPU uint8 | ×2 table on the three charts |
| Creative Mac | `mflux-seedvr2-3b` mlx fp16 q8 | listed, **not run** |
| Conservative CNN | (none) | HY-10 `preuves insuffisantes` |

×2 and ×4 stay in separate tables. Mac duration is not CUDA.

## Judges (axes not averaged)

Far-field addition, counter-fill, stroke deletion, near-field addition.
`glyph-addition-deletion-v2`. Calibration remains `uncalibrated`.

## Exclusions

- Closing S6
- Product pass/fail, Advisor, ranking
- `best-of-n`
- Reinterpreting v1 latin geometry
- Fetching or admitting Real-PLKSR / Real-ESRGAN
- Clarity / Crystal / SD img2img

## What this file does not authorise

- SeedVR2 inference on the 11 seeds
- Treating Lanczos zeros as “SeedVR2 is safe on glyphs”
