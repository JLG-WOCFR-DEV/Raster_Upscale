# Upscale Lab 0.3.0 · 3 August 2026

## Model lifecycle

- Added reusable `ModelSession` instances for corpus benchmarks.
- Model load and unload now occur once per session rather than once per image.
- Session and run manifests record shared load time, reuse count and use index.

## External worker protocol v2

- Added persistent process lifecycle: `load → ready → run/completed × N → shutdown/stopped`.
- Retained per-image request/response JSON documents and path confinement.
- Added startup and shutdown timeouts, session logs and per-run log snapshots.
- Added a persistent Pillow fixture proving one PID and one model load across multiple cases.

## Managed checkpoints

- Added a cross-platform cache, explicit licence acceptance, HTTPS download, local install, size/SHA-256 verification, atomic moves and provenance receipts.
- Added CLI commands: `models fetch`, `install`, `verify`, `path` and `remove`.
- Added a pinned `4xNomosWebPhoto RealPLKSR` manifest with checkpoint filename, byte size, SHA-256, licence and attribution.

## Spandrel path

- Targeted the Spandrel 0.4.2 descriptor API.
- Added architecture/native-scale metadata and CUDA memory reporting.
- Added deterministic context-crop pixel tiling with exact non-overlapping core coverage.
- Disabled CUDA TF32 by default for reproducible benchmark settings.

## PiSA-SR path

- Added a persistent CUDA worker around the exact upstream revision `9c76e12e261d1980148738a0cff41e5e27d18c9f`.
- Exposed adjustable/default modes, pixel/semantic strengths, colour correction and latent/VAE tiling.
- Added Windows/Linux setup scripts and a non-loading environment probe.

## Verification

- 23 automated tests pass.
- Eight built-in manifests validate.
- The installed wheel completed a three-case persistent-worker benchmark with one shared PID and model load.
- No neural model result is claimed: the release build environment has no CUDA, Spandrel installation or checkpoint weights.
