# Document gate v1

Source ranks: FUNSD EN + XFUND FR, Paddle and docTR, JPEG 50 only.
Rebuilt with `scripts/metrics/document_gate_report.py`. JSON twin:
`docs/examples/document-gate-v1.json`.

Strata are language × OCR × real/synthetic × scale × severity.
**No global aggregate.** A single winner would be a protocol violation.

Metric: `ocr_cer_gt` (lower better).

## Strata

| lang | OCR | kind | scale | severity | Seed | Lanczos | ties | n | verdict |
|------|-----|------|------:|----------|-----:|--------:|-----:|--:|---------|
| en | `doctr` | real | 2 | jpeg50 | 0 | 12 | 0 | 12 | **lanczos** |
| en | `doctr` | real | 4 | jpeg50 | 12 | 0 | 0 | 12 | **seedvr2-q8** |
| en | `paddle` | real | 2 | jpeg50 | 0 | 12 | 0 | 12 | **lanczos** |
| en | `paddle` | real | 4 | jpeg50 | 12 | 0 | 0 | 12 | **seedvr2-q8** |
| fr | `doctr` | real | 2 | jpeg50 | 0 | 8 | 0 | 8 | **lanczos** |
| fr | `doctr` | real | 4 | jpeg50 | 8 | 0 | 0 | 8 | **seedvr2-q8** |
| fr | `paddle` | real | 2 | jpeg50 | 0 | 8 | 0 | 8 | **lanczos** |
| fr | `paddle` | real | 4 | jpeg50 | 8 | 0 | 0 | 8 | **seedvr2-q8** |

## OCR agreement (same cell, different engine)

| lang | kind | scale | severity | agree |
|------|------|------:|----------|-------|
| en | real | 2 | jpeg50 | yes |
| en | real | 4 | jpeg50 | yes |
| fr | real | 2 | jpeg50 | yes |
| fr | real | 4 | jpeg50 | yes |

## Limitations

- Claims are valid only inside a named stratum.
- No overall winner is defined or permitted.
- Native LR (no upscale) is absent until scored explicitly.
- Synthetic R10 severities appear only when those ranks are supplied.
- Exploratory / uncalibrated OCR. Not a product badge.
