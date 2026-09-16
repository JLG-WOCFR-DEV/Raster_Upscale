# PiSA-SR isolated CUDA worker

Upscale Lab does not install PiSA-SR into the core environment. The pinned research revision uses Python 3.10, Torch 2.0.1, Diffusers 0.25.0 and other tightly coupled dependencies. It therefore runs as a persistent protocol-v2 worker in its own virtual environment.

## What is pinned

- upstream repository: `csslc/PiSA-SR`;
- revision: `9c76e12e261d1980148738a0cff41e5e27d18c9f`;
- worker transport: persistent JSON-lines protocol v2;
- model geometry: native ×4;
- model load: once per benchmark session;
- seed and all PiSA parameters: stored in `session.json` and each `run.json`.

Checkpoint and base-model weights are not distributed by Upscale Lab. Their licences remain separate from the Apache-2.0 application code and must be reviewed before redistribution or commercial use.

HY-11 grid (16 September 2026, **zero inference**):
[docs/hy11-pisa-lambda-grid.md](hy11-pisa-lambda-grid.md). CUDA execution is HY-12.

## License status (13 August 2026)

PiSA-SR is **in use** as the isolated CUDA research worker. It is not a product
slot. The missing upstream `LICENSE` file does not pause that worker; it only
blocks a managed cache entry, a weight-bearing evidence bundle, and any
distributable/commercial claim.

The owner deferred contacting `csslc/PiSA-SR` on 13 August 2026 (no issue, no
PR). Keep using the pinned worker with local weights the operator already
accepted. Do not infer the checkpoint or SD 2.1 / RAM licences from the README.

| Artefact | Status on 13 August 2026 |
| --- | --- |
| Upstream README | Declares Apache-2.0 and links to `LICENSE`. |
| `LICENSE` file in `csslc/PiSA-SR` | Missing — the README link returns 404. |
| Checkpoint `pisa_sr.pkl` | Licence **not** inferred from the README. Hash and size still unresolved (A7). |
| SD 2.1 base + RAM assets | Separate licences, still unresolved (A7). |
| Upscale Lab worker / pin | Apache-2.0 application code only. Pinned revision `9c76e12e261d1980148738a0cff41e5e27d18c9f`. |

Promotion to a managed product asset (watchlist + A7) still requires an
upstream `LICENSE` file **and** recorded checkpoint / SD 2.1 / RAM hashes.
A research smoke on local or rented CUDA stays allowed; it must not create a
managed download slot.

Prepared text (not posted):

```text
Title: LICENSE file referenced by the README returns 404

The README states "This project is released under the Apache 2.0 license (LICENSE)"
but the LICENSE file is missing from the repository, so the link 404s.

Could you add the LICENSE file? We are evaluating PiSA-SR in a reproducible
benchmark and our compliance review requires an explicit licence file.

Two follow-up questions, if you can clarify:
1. Does the released checkpoint (pisa_sr.pkl) carry the same licence as the code?
2. Are there licence constraints inherited from SD 2.1 / RAM assets that you are
   aware of for benchmark use?

Thanks for the great work.
```

Do not open this issue from this repository unless the owner reverses the deferral.

## Windows 11 / NVIDIA setup

From the repository root:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\pisasr\setup.ps1
```

The script creates `.venvs\pisasr`, checks out the pinned upstream commit, installs the upstream dependency set and installs Upscale Lab into that isolated environment.

Download the SD 2.1 base model and the official PiSA-SR checkpoint only after accepting their respective terms. Then set paths in the same PowerShell session:

```powershell
$env:RASTER_UPSCALE_PISASR_PYTHON = "$PWD\.venvs\pisasr\Scripts\python.exe"
$env:RASTER_UPSCALE_PISASR_REPO = "$PWD\.external\PiSA-SR"
$env:RASTER_UPSCALE_PISASR_SD21 = "D:\models\stable-diffusion-2-1-base"
$env:RASTER_UPSCALE_PISASR_CHECKPOINT = "D:\models\pisa_sr.pkl"
```

Use `RASTER_UPSCALE_PISASR_CHECKPOINT` only as shell convenience when expanding
`--model-path "$RASTER_UPSCALE_PISASR_CHECKPOINT"`; it is deliberately not passed through to
the worker.

PiSA's upstream checkpoint uses pickle serialization. Raster_Upscale therefore refuses to
load it until the manifest records its exact SHA-256 and byte size. Once pinned, it runs only
through an external worker with OS-level network isolation (`sandbox-exec` on macOS or
Bubblewrap on Linux). Static opcode scanning is evidence, not proof that a pickle is safe.

Before loading several gigabytes of weights, probe the isolated environment:

```powershell
& $env:RASTER_UPSCALE_PISASR_PYTHON .\scripts\pisasr\probe.py
```

The probe checks Python 3.10, package versions, CUDA, the pinned Git revision and all configured paths without instantiating PiSA-SR.

## First smoke run

Start with a single case and fixed parameters:

```powershell
raster-upscale models list

raster-upscale benchmark run `
  --corpus corpus\smoke-v0.2\corpus.json `
  --model pisasr `
  --device cuda `
  --dtype fp16 `
  --limit 1 `
  --param mode=adjustable `
  --param lambda_pix=1.0 `
  --param lambda_sem=1.0 `
  --param color_fix=wavelet
```

PiSA-SR is fixed to ×4 in this benchmark slot. The worker rejects other target geometries rather than silently changing the protocol.

## Persistent-process evidence

For a multi-image benchmark, each run should record:

- the same `worker_pid`;
- increasing `persistent_request_index` values;
- `model_session_reused: true`;
- one `model_load_seconds` value in the session-ready metrics;
- zero per-image model-load time in the individual run timings.

## Deliberate limitations

The bridge preserves the official evaluation preprocessing, including its pre-upscale and divisible-by-eight handling. It does not yet modify the upstream CUDA-only implementation for MPS, modernize the research dependency stack, or claim deterministic bit-identical results across GPU generations.
