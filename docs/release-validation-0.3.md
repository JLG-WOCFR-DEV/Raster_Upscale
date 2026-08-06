# Release validation · 0.3.0

Validation date: 3 August 2026.

## Source checks

- Python 3.13.5 in the release container;
- 23 automated tests passed;
- 71% measured line coverage across the package (worker subprocess modules are not attributed to the parent coverage process);
- every source and test module compiled successfully;
- all eight built-in manifests validated;
- an AST import-use audit found no unused imports in `src/`;
- project runtime requirements were checked individually against the release environment.

The container-wide `pip check` reports an unrelated pre-existing conflict between MoviePy and Pillow. Upscale Lab's own declared runtime requirements are satisfied; the release wheel was therefore validated outside the source tree rather than treating the shared container as a clean virtual environment.

## Wheel validation

The `0.3.0` wheel was installed into a separate target directory with no source-tree import path. From `/tmp`, the installed package successfully executed:

```text
python -m raster_upscale version
python -m raster_upscale models validate
python -m raster_upscale doctor
```

The imported package path resolved to the installed wheel target, not `src/`.

## Persistent-worker validation

A three-case benchmark was launched from the installed wheel using the protocol-v2 reference worker.

Observed invariants:

- 3 successful cases, 0 failures;
- one worker PID for all cases;
- request indices `1, 2, 3`;
- one shared model load;
- reuse count `3`;
- one recorded unload;
- 204 local links and image references checked across the validation reports, with no missing target.

The fixture uses Pillow Lanczos. It validates process lifecycle and reporting, not neural super-resolution quality.

## Deliberate non-claims

The release container does not have CUDA or the model dependencies and weights required to execute Real-PLKSR or PiSA-SR. Version 0.3.0 therefore validates the integration path, cache, tiling and worker lifecycle, but does not contain a real neural-quality result.
