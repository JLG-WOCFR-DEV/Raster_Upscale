# Upscale Lab 0.4.0 · 3 August 2026

## Added

- residual-based seam analysis at declared Spandrel tile-core boundaries;
- annotated seam preview and aggregate report columns;
- mean channel bias, RGB bias magnitude, luma/chroma and clipping diagnostics;
- exact repeatable `benchmark run --case CASE_ID` selection;
- persistent MFLUX SeedVR2 3B worker for Apple Silicon;
- `mflux==0.18.0` guard, MLX memory probes, exact-size correction and alpha passthrough;
- MFLUX setup, probe and focused smoke scripts;
- RTX 4080 Real-PLKSR full-frame/tiled validation script;
- dedicated documentation for MFLUX and the 0.4 diagnostics.

## Changed

- Spandrel records tile boundaries in final-output coordinates;
- benchmark CSV/HTML surfaces colour-bias and seam-excess fields;
- benchmark sessions record exact selected case ids;
- the model-cache User-Agent now follows the package version;
- built-in fixture revisions and the package version are updated to 0.4.0.

## Validation boundary

The release validates transport, schema, metrics, scripts and worker logic without claiming neural output quality. The build host has no CUDA GPU or Apple MLX device, so Real-PLKSR, PiSA-SR and SeedVR2 must still be executed on the user's RTX 4080 and Mac mini M4.

MFLUX-managed SeedVR2 assets remain outside the Upscale Lab model cache. Their immutable revision, hashes and weight licence must be resolved before results are considered fully reproducible or redistributable.
