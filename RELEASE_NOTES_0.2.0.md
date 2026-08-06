# Upscale Lab 0.2.0

## Benchmark loop

- deterministic 36-case smoke corpus by default;
- eight content families and four technical sentinels;
- corpus integrity validation and static gallery;
- batch benchmark command with family filters, limits and failure policy;
- per-case, per-family and overall machine-readable exports;
- optional import of externally generated outputs.

## Reference evaluation

- target-resolution ground-truth support;
- RGB MAE/MSE/RMSE, PSNR and edge MAE;
- alpha MAE when applicable;
- three fixed post-inference regions of interest per case;
- per-ROI input, output, reference and difference artifacts.

## Isolated workers

- version 1 JSON request/response protocol;
- subprocess timeout and stdout/stderr capture;
- request-id validation;
- output/artifact path confinement to the run directory;
- executable Pillow worker fixture used by integration tests.

## Verification

- 15 automated tests;
- installable wheel tested outside the source tree;
- full 36-case Lanczos benchmark completed without failures;
- no external model weights bundled.

## Remaining before model selection

- validate a real Real-PLKSR checkpoint through Spandrel;
- add pinned PiSA-SR and OSEDiff CUDA workers;
- add MFLUX SeedVR2 3B on Apple Silicon;
- extend metrics with perceptual, OCR, identity and seam measures.
