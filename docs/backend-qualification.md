# Backend qualification

Raster_Upscale separates three facts that must not be collapsed into one badge:

1. a backend is integrated or merely a candidate;
2. a package and one of its providers are available on the current machine;
3. a backend has passed a frozen, cross-platform quality, safety, memory, and performance protocol.

Package discovery proves only the second fact. It never qualifies a runtime and never authorizes a
silent provider fallback.

## Versioned catalog

`raster_upscale.backends/builtin-v1.yaml` is validated by strict Pydantic models and exported as
`schemas/backend-catalog-v1.schema.json`. It records upstream repositories, code licences, model
formats, risky serialization paths, declared providers, platforms, dtypes, conversion formats, and
qualification status.

The initial catalog is deliberately small:

| Backend | Role | Current qualification |
| --- | --- | --- |
| Pillow CPU | deterministic baseline | `reference` |
| Spandrel / PyTorch | integrated neural path | `probe-only` |
| MFLUX / MLX | integrated isolated Mac research path | `probe-only` |
| ONNX Runtime | portable-runtime candidate | `probe-only` |
| Windows ML | Windows 11 24H2+ ORT + vendor EP; `pending-hardware` | `probe-only` |
| ncnn | portable-runtime candidate | `probe-only` |

`reference` means a comparison anchor, not best quality. `probe-only` means that detection or a
contract test exists but cross-platform qualification does not.

## Local probe

```bash
raster-upscale models backends
raster-upscale models backends --json
```

The JSON result contains the catalog plus a versioned `backend-probe-report-v1` record. For every
declared provider it retains the requested device, status, and the provider name actually reported
by the runtime. The report includes exact installed package versions and an environment SHA-256.

PyTorch reports CPU, CUDA, and MPS capabilities. ONNX Runtime reports its exact execution-provider
list. ncnn remains `unverified` even when its package exists because package discovery cannot attest
a Vulkan device. MFLUX normally runs in another Python environment; a core-interpreter probe does
not replace the `runtime_resolution` emitted by its loaded worker.

## Portable-runtime bakeoff

The catalog embeds `portable-runtime-v1`, comparing ncnn and ONNX Runtime against the same pinned
Real-PLKSR fixture and Spandrel/PyTorch reference. The following targets are mandatory before a
selection:

- Windows NVIDIA: Windows ML / constructor EP, ORT/CUDA, ncnn/Vulkan, CPU;
- Windows AMD: Windows ML / constructor EP and Vulkan;
- Windows Intel: Windows ML / OpenVINO and Vulkan;
- Windows DirectML: legacy control measurement only (sustained engineering;
  not a final target — see [ADR 0002](adr/0002-two-tier-engine-runtime.md));
- Apple Silicon: CoreML, Vulkan where supported, and CPU;
- Linux CPU.

Every lane must retain requested and actual provider, converted-artifact hash, dimensions and
output hash, pixel-parity measurements, warm and steady timings, peak host/device memory, runtime,
driver and device fingerprints, and licence review. Inputs, source checkpoint, conversion recipe,
geometry, tiling, dtype, and seed remain identical. Precompiled artifacts are rebuilt locally and
bound to those fingerprints.

Acceptance thresholds intentionally remain `calibration-required`. They must be frozen on a held-
out fixture set before the bakeoff starts; choosing thresholds after seeing candidate results would
invalidate the comparison. Until every target is complete, `selection` must stay null and the app
must retain the existing specialized PyTorch/MLX paths.
