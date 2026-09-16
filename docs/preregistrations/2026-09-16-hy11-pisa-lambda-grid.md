# Preregistration · HY-11 PiSA `λpix` / `λsem` grid

**Status:** registered 2026-09-16, **before** any PiSA inference under this grid.
**This is not HY-12.** Zero inference in this lot.
**This is not a product slot.** PiSA stays `research-external-only`.

Campaign: [`campaigns/hy11-pisa-lambda-grid-v1.yaml`](../../campaigns/hy11-pisa-lambda-grid-v1.yaml).
Worker: [`docs/pisasr-setup.md`](../pisasr-setup.md).
ROI catalog: [`a05-hybrid-rois-v1`](../../src/raster_upscale/corpus/builtin/a05-hybrid-rois-v1.yaml).

## A7 exception (documented, not filled)

| Artefact | Status on 16 September 2026 |
| --- | --- |
| Upstream `LICENSE` at `csslc/PiSA-SR` | README link 404 (recorded 13 August 2026) |
| Checkpoint `pisa_sr.pkl` | SHA-256 and size **null** in `pisasr.yaml` |
| SD 2.1 base | SHA-256 **null**; licence separate, unresolved |
| Managed cache / watchlist slot | **Forbidden** while LICENSE 404 |
| Owner contact to upstream | Deferred 13 August 2026; do not open the draft issue |

Loading remains blocked until the checkpoint has an immutable SHA-256 and byte
size. HY-11 does not fetch weights, does not hash local pickles, and does not
create a managed download.

## Grid (four points, not a sweep)

| id | `lambda_pix` | `lambda_sem` | seed |
| --- | ---: | ---: | ---: |
| `pisa-lp1-ls05` | 1.0 | 0.5 | 2026091601 |
| `pisa-lp1-ls1` | 1.0 | 1.0 | 2026091602 |
| `pisa-lp1-ls15` | 1.0 | 1.5 | 2026091603 |
| `pisa-lp08-ls1` | 0.8 | 1.0 | 2026091604 |

One seed per point. `best-of-n` is forbidden. Native geometry is ×4 only
(PiSA rejects other scales). Device: CUDA fp16. This Mac is not that host.

## Cases

| Cell | Role | Split | Cases |
| --- | --- | --- | --- |
| Cils 1 | `lashes` | synthetic | `portrait-01` |
| Cils 2 | `lashes` | synthetic | `portrait-02` |
| Texte 1 | `glyph-s6` | synthetic | S6 glyph chart (existing script, not smoke-v0.2) |
| Texte 2 | `word-funsd` | real | FUNSD word ROI, OCR ×4 only for this grid |

`hair-part` is not a second eyelash box; HY-15 may add a contralateral eye.
Synthetic and real stay in different tables. Do not regenerate `smoke-v0.2`.

## Judges (axes not averaged)

LPIPS, DISTS, FaceNet, `face_art`, OCR Paddle **and** docTR, S6 glyph, redgrad,
seams. Campaign YAML lists only runner-known ids; DISTS / S6 / seams remain on
existing scripts. No scoreboard as an admission gate.

## Exclusions

- Sweeping `λpix`/`λsem` beyond the four points
- Extra seeds or `best-of-n`
- Mixing Mac CPU/MPS duration with CUDA
- Averaging cils with texte
- Simple slider, product preset, Advisor, A06
- Managed cache while LICENSE 404
- Fetching `pisa_sr.pkl` or SD 2.1 in this lot
- Closing S6 as pass/fail

## What this file does not authorise

- HY-12 CUDA execution or evidence ZIPs
- HY-13 admission / Lab knobs (HY-H)
- Any inference on the machine that registered this file
