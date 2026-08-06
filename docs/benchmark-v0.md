# Benchmark v0 protocol

## Objective

Select product model slots by measured behaviour rather than paper claims or attractive examples. Results are reported by content family; no single aggregate rank may hide a failure on text, faces or clean photography.

The initial benchmark does not depend on Topaz. Proprietary outputs can be imported later as optional external runs when they are obtained legitimately and with named application/model settings.

## Content families

1. clean high-quality photography;
2. phone photography and strongly compressed JPEG;
3. portraits and groups of faces;
4. text, UI, scanned documents and signage;
5. anime, illustration, line art and halftones;
6. archive scans and film grain;
7. already-upscaled, oversharpened or repeatedly compressed images;
8. AI-generated images, CGI and 3D renders.

The synthetic smoke corpus uses four cases per family by default. Four additional technical sentinels exercise EXIF orientation, transparency, embedded ICC profiles and continuous structures that expose tile seams.

## Corpus levels

- **Smoke:** 4 cases per family, used for crashes, geometry, colour and seam checks.
- **Development:** 15–30 or more real and synthetic cases per family, used to tune presets.
- **Locked validation:** separate images never used to select parameters.

The generator included in version 0.2 is a technical smoke corpus, not a statistically sufficient quality dataset. A model cannot be declared generally superior from these images alone.

## Full-image policy

The primary benchmark processes complete images. Fixed regions of interest are declared in `corpus.json` and extracted only from completed results. Each region receives input-pixel, output, reference and amplified-difference artifacts plus the same basic reference metrics. Crop-only inference remains a diagnostic because generative models may behave differently without global context.

## Run invariants

Every run records:

- input, normalized input, output, reference and checkpoint SHA-256 where applicable;
- manifest snapshot and model implementation revision;
- checkpoint and base-model provenance fields;
- seed and resolved model parameters;
- operating system, Python version, device and dtype;
- load, inference, unload, report and total timings;
- sampled process peak memory;
- target geometry;
- warnings, errors and generated artifacts;
- aggregate `summary.json` statistics and a flat `results.csv` table.

## Ground-truth metrics in 0.2

For synthetic cases with a known high-resolution reference:

- RGB MAE;
- RGB MSE and RMSE;
- PSNR;
- grayscale edge MAE;
- alpha MAE when transparency is present.

These are transport and baseline metrics, not a complete perceptual quality score. LPIPS/DISTS, OCR, identity, seam and source-redgradation consistency are planned.

## Evaluation order

1. stable single candidate with fixed seed;
2. technical validation and per-run report;
3. known-reference and specialist metrics;
4. blind human comparisons by family;
5. optional regenerate-on-demand;
6. best-of-n only after the scorer has been validated.

## Colour policy v0

The benchmark records ICC, EXIF, mode and alpha information. Input orientation is normalized, and the embedded profile is preserved when an adapter cooperates. Neural models receive the encoded RGB representation expected by their training pipeline; images are not indiscriminately linearized before inference.

Version 0.2 does not yet claim:

- scene-linear fusion;
- wide-gamut round-trip validation;
- complete 16-bit tensor processing;
- RAW development parity;
- reconstructed output EXIF suitable for every delivery workflow.

These remain product-blocking requirements before a professional desktop release.

## Model-session timing policy added in 0.3

Corpus benchmarks load a model once before the first image and release it after the final image. `session.json` records shared load, reuse and unload durations. Individual `run.json` files record a session id/use index and report zero per-image model-load/unload time.

This separates model startup cost from steady-state image inference. A single-image command still records its own complete load/infer/unload cycle.

## Focused hardware selectors added in 0.4

A benchmark may select exact case ids with repeatable `--case` arguments. Case and family filters are combined. Unknown ids fail before the model session opens, which avoids loading multi-gigabyte weights for a misspelled target.

## Tile-seam instrumentation added in 0.4

Seam analysis runs only when the adapter declares actual tile-core boundaries. It does not scan arbitrary positions and does not infer a tiling grid from the output.

With ground truth, the detector measures gradients in the residual `output − reference`. Without ground truth, it uses `output − bicubic(source)`. Metrics remain diagnostic until calibrated on paired tiled and untiled neural outputs.

## Colour transport instrumentation added in 0.4

Known-reference comparisons include encoded-RGB channel bias, luma/chroma errors and clipping fractions. These fields detect obvious pipeline drift but are not used as a professional colour score. Scene-linear ICC-aware comparison remains a later milestone.
