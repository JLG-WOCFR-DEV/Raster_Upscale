# Mac M4 · expanded SeedVR2 q8 vs Lanczos (metrics + human agreement)

Automatic metrics recomputed with SSIM, LPIPS (Alex), DISTS. Text edge proxy on text/technical families.
Human agreement (1 rater, all answered item×question pairs): see `evaluations/.../human-auto/`.

| Case | PSNR S/L | SSIM S/L | LPIPS S/L | DISTS S/L |
|------|----------|----------|-----------|-----------|
| clean-photo-01 | 30.69/27.59 | 0.966/0.919 | 0.048/0.215 | 0.170/0.258 |
| phone-jpeg-01 | 23.93/23.67 | 0.876/0.801 | 0.156/0.654 | 0.292/0.441 |
| portrait-01 | 35.93/31.65 | 0.972/0.941 | 0.051/0.281 | 0.200/0.316 |
| text-ui-document-01 | 26.88/21.60 | 0.972/0.871 | 0.027/0.314 | 0.167/0.330 |
| illustration-01 | 28.34/25.71 | 0.922/0.874 | 0.081/0.320 | 0.184/0.312 |
| archive-grain-01 | 34.84/29.37 | 0.972/0.881 | 0.063/0.535 | 0.177/0.368 |
| oversharpened-01 | 19.80/17.01 | 0.850/0.555 | 0.064/0.671 | 0.228/0.436 |
| ai-cgi-01 | 32.99/28.88 | 0.909/0.847 | 0.191/0.406 | 0.235/0.299 |
| technical-orientation | 26.71/21.59 | 0.971/0.873 | 0.029/0.311 | 0.165/0.330 |
| technical-alpha | 24.44/23.70 | 0.886/0.899 | 0.128/0.191 | 0.179/0.242 |
| technical-seams | 10.04/12.70 | 0.197/0.323 | 0.162/0.541 | 0.210/0.395 |

## Text structure proxy (`text-ui-document-01`)

- SeedVR2 stroke edge MAE: 4.688486
- Lanczos stroke edge MAE: 9.89849
- SeedVR2 stroke coverage: 0.36584
- Lanczos stroke coverage: 0.231357

Lower stroke edge MAE / higher coverage is better vs reference. Not OCR accuracy.

## Human–auto agreement

| Metric | Agreement |
|--------|----------:|
| LPIPS | 97.5% |
| DISTS | 97.5% |
| PSNR / MAE | 88.3% |
| SSIM | 83.4% |

On this single-rater package, perceptual metrics (LPIPS/DISTS) track human preference better than PSNR/SSIM.

