# NTIRE 2026 perceptual profile (partial, research only)

Named profile `ntire-2026-perceptual-partial-v1`. **Not a product score.**
Not wired to the default judge CLI.

NTIRE 2026 publishes
`(1−LPIPS)+(1−DISTS)+CLIPIQA+MANIQA+MUSIQ/100+max(0,(10−NIQE)/10)`.
This lab implements only the two terms whose licences and pins already exist:

`0.5 * (1 − LPIPS_Alex) + 0.5 * (1 − DISTS)`

Omitted, not guessed: CLIP-IQA, MANIQA, MUSIQ, NIQE.

```bash
python scripts/metrics/ntire_partial_rank.py \
  --rank evaluations/campaigns/degradation-matrix-v1/lpips/lpips-rank.json \
  --output evaluations/ntire-2026-perceptual-partial
```

## Mac matrix (36 cells, SeedVR2 q8 vs Lanczos)

| Config | n | mean partial (higher better) |
|--------|--:|-----------------------------:|
| SeedVR2 q8 | 36 | 0.8782 |
| Lanczos | 36 | 0.7360 |

This restates the existing LPIPS/DISTS direction. It does not add a new claim
and must not be shown as a product badge.
