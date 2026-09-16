# Preregistration · A05 / HY-10 conservative CNN admission

**Status:** registered 2026-09-16, **before** any new CNN run under HY-09 ROIs.
**R4 is not this study.** Do not copy PSNR/MAE from
[r4-bakeoff-results.md](../r4-bakeoff-results.md) into an A05 table.

Campaign: [`campaigns/a05-conservative-hybrid-v1.yaml`](../../campaigns/a05-conservative-hybrid-v1.yaml).
ROI catalog: [`a05-hybrid-rois-v1`](../../src/raster_upscale/corpus/builtin/a05-hybrid-rois-v1.yaml).

## Candidates (already on the table)

| Voie | Modèle | Rôle |
| --- | --- | --- |
| Ancre | `lanczos` | déterministe |
| Conservateur | `realplksr-nomos-webphoto-4x` | candidat |
| Contrôle | `realesrgan-x4plus-control` | contrôle recherche ; licence poids à revoir |

Aucun autre moteur. Pas de Nomos « requalifié ». Pas de SeedVR2 dans cette
admission (voie créative inchangée).

## Primary criterion

Admit **at most one** conservative CNN into the product slot **only if** every
HY-09 cell is observed, OCR ×2 and ×4 are separate, S6 glyph and line charts
ran on the same outputs, Real-ESRGAN control ran, and a performance envelope
exists on the **declared** host (CUDA for RTX claims; MPS only as a Mac
quality host, never mixed). A photo look-better mean **does not** admit Texte.

Otherwise: `rejeté` (cells complete and document/S6 lose to Lanczos) or
`preuves insuffisantes` (any cell, judge, weight, or envelope missing).

## Exclusions

- Reusing R4 n=1 PSNR as an A05 hybrid-ROI result
- Averaging LPIPS / face_art / OCR / S6
- Publishing a ranking or opening A06
- Fetching Real-ESRGAN before licence review
- Treating CPU wall-clock as CUDA
- `best-of-n`

## What this file does not authorise

- Product preset, mix mask, Advisor
- Closing S6 as pass/fail
- Regenerating `smoke-v0.2`
