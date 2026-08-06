# Release validation · 0.4.0

Validation date: 3 August 2026.

## Validation boundary

The release host is Linux/x86-64 and has CPU-only PyTorch. It has neither an NVIDIA CUDA device nor Apple Silicon/MLX hardware. Version 0.4.0 therefore validates the orchestration, schemas, diagnostics, persistent-worker logic and packaging, but it does not contain or claim a real Real-PLKSR, PiSA-SR or SeedVR2 quality result.

## Source checks

- Python 3.13.5 in the release container;
- 35 automated tests passed;
- 71.36% measured line coverage across the package;
- every source, test and validation module compiled successfully;
- all shell scripts passed `bash -n`;
- all eight built-in manifests validated;
- an AST import-use audit found no unused imports in `src/`;
- no model weights are included in the source archive or wheel.

Ruff is declared in the development extras and CI configuration, but its executable was not available in the isolated release container. The release claim is therefore limited to the checks listed above rather than asserting a local Ruff pass.

## Wheel validation

The `0.4.0` wheel was installed into a separate target directory, outside the source tree. From `/tmp`, the installed package successfully executed:

```text
python -m raster_upscale version
python -m raster_upscale models validate
python -m raster_upscale doctor
```

The imported package resolved to the wheel target rather than `src/`. A focused Lanczos benchmark was then executed through the installed wheel on the exact cases `technical-icc`, `technical-alpha` and `technical-seams`:

- 3 successful cases;
- 0 failures;
- one shared model session;
- reuse count 3;
- encoded-RGB channel, luma, chroma and clipping fields present in the generated JSON/CSV/HTML outputs.

## Persistent-worker validation

A separate three-case benchmark was launched from the installed wheel with the protocol-v2 persistent reference worker on `clean-photo-01`, `technical-icc` and `technical-alpha`.

Observed invariants:

- 3 successful cases, 0 failures;
- one worker PID for all three requests;
- request indices `1, 2, 3`;
- one model load;
- reuse count `3`;
- one unload;
- source/result/reference artifacts and ROI reports generated for every case.

The persistent reference worker uses Pillow Lanczos. It validates process lifecycle, exact-case selection and reporting, not neural super-resolution quality.

## Seam-diagnostic evidence

The release evidence generator creates a synthetic reference image, a clean copy and a copy containing a controlled `+18` encoded-RGB vertical step exactly at a declared tile boundary.

Results:

| Input | Mean boundary excess | Suspicious fraction | Signed coherence |
|---|---:|---:|---:|
| Clean copy | 0.000000 | 0.000000 | 0.000000 |
| Injected step | 18.000017 | 1.000000 | 1.000000 |

This proves the detector suppresses an unchanged declared boundary and responds to a coherent artificial step. It does not calibrate a universal pass/fail threshold for real neural tiles.

## Report integrity

The complete validation directory contains ten HTML documents. A local-link audit checked 208 `href`/`src` references and found no missing target.

## Target-hardware exit checks

Before milestone M2/M3 can be declared complete, the supplied scripts still need to run on the user's machines:

```text
Windows RTX 4080: scripts/rtx/realplksr-smoke.ps1
Apple Silicon:    scripts/mflux/run-smoke.sh
```

Those runs must archive the package versions, checkpoint/cache provenance, worker logs, timings, memory measurements, output images and generated reports. Neural model quality remains unvalidated until those artifacts exist.
