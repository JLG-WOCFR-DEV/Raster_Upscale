# MFLUX SeedVR2 3B worker on Apple Silicon

Upscale Lab 0.4 includes a persistent protocol-v2 bridge to the SeedVR2 3B implementation shipped by MFLUX. The bridge is deliberately isolated from the core environment and pins the MFLUX Python package to `0.18.0`.

## Scope

- platform: Apple Silicon macOS;
- model slots: `mflux-seedvr2-3b` and exploratory `mflux-seedvr2-7b`;
- runtime: native MLX through MFLUX;
- package version: `mflux==0.18.0`;
- model lifecycle: one load per benchmark session;
- output: exact benchmark geometry, with an explicitly recorded Lanczos correction only if MFLUX rounding differs;
- alpha: RGB inference plus separately resized alpha passthrough.

MFLUX manages the underlying SeedVR2 assets and may download them on first use. Upscale Lab does not bundle, hash, or license those assets yet. Keep the MFLUX/Hugging Face cache, package lock and worker logs with any result intended for reproduction.

## Installation

From the repository root on the Mac mini:

```bash
chmod +x scripts/mflux/setup.sh
./scripts/mflux/setup.sh
```

The script creates `.venvs/mflux-seedvr2`, installs `mflux==0.18.0`, then installs Upscale Lab into that environment.

Set the worker interpreter in the shell that launches a run:

```bash
export RASTER_UPSCALE_MFLUX_PYTHON="$PWD/.venvs/mflux-seedvr2/bin/python"
```

Probe imports and versions without loading several gigabytes of weights:

```bash
"$RASTER_UPSCALE_MFLUX_PYTHON" scripts/mflux/probe.py
```

## First persistent smoke benchmark

```bash
./scripts/mflux/run-smoke.sh
```

It runs `clean-photo-01` and `technical-seams` in one model session. The first inference can be substantially slower because MFLUX may download and initialise model assets.

Exploratory 7B q8 smoke (same two cases, 16 GiB MLX cache, abort above 20 GiB peak):

```bash
chmod +x scripts/mflux/run-smoke-7b-q8.sh
./scripts/mflux/run-smoke-7b-q8.sh
```

The 7B slot is not a recommendation. The fp16 transformer is about 16.5 GiB on disk.

Equivalent manual command:

```bash
"$RASTER_UPSCALE_MFLUX_PYTHON" -m raster_upscale benchmark run \
  --corpus corpus/smoke-v0.2/corpus.json \
  --model mflux-seedvr2-3b \
  --device mlx \
  --dtype fp16 \
  --case clean-photo-01 \
  --case technical-seams \
  --param softness=0.0 \
  --param quantize_bits=0 \
  --param mlx_cache_limit_gb=0
```

## Precision evidence

New `run.json` and `session.json` records keep `requested_dtype`, `actual_dtype` and
`precision_status` separately. A MFLUX result can enter a controlled precision comparison
only when `actual_dtype` is present and consistent across every run. Audit existing sessions
without modifying their immutable evidence:

```bash
python scripts/mflux/audit-precision.py \
  --benchmarks benchmarks \
  --output docs/mflux-precision-audit.json
```

The command exits non-zero while any session remains `precision_unverified`.

## Memory controls

The persistent bridge exposes:

- `softness`: MFLUX input pre-downsampling strength, from 0 to 1;
- `quantize_bits`: `0` or `8`;
- `mlx_cache_limit_gb`: optional MLX cache ceiling.

MFLUX also offers a CLI `--low-ram` mode, but it intentionally unloads model components between images. That conflicts with the benchmark's persistent-session design and is not exposed in this worker.

## Reproducibility boundary

The package version and all Upscale Lab parameters are pinned and recorded. The actual SeedVR2
files remain MFLUX-managed rather than Upscale-Lab-managed, but their immutable HF snapshot,
per-file hashes, MFLUX code tree and worker environment are resolved after load. Only a matching
v3 receipt receives `reproducibility_status: qualified`; this qualification does not by itself
grant redistribution rights.
