# Real-ESRGAN x4plus research control

S2 requires a Real-ESRGAN control on the same RTX corpus as Real-PLKSR. This
repository now declares a byte-pinned candidate, but does **not** admit it for
product use, redistribute it, download it automatically, or claim that it has
run successfully.

## Why the upstream `.pth` is not used on Windows

The official Real-ESRGAN project publishes `RealESRGAN_x4plus.pth`. PyTorch
`.pth` checkpoints use pickle-compatible deserialization. Raster_Upscale
therefore permits them only in an external worker with denied network access.
The current Windows host has no supported OS network-isolation backend, so an
official `.pth` cannot satisfy that trust boundary here.

The declared `realesrgan-x4plus-control` asset is instead a third-party
`safetensors` conversion. Its Hugging Face repository revision, byte size and
SHA-256 are frozen in the manifest. This reduces serialization risk; it does
not establish conversion fidelity or legal rights.

## Licence boundary

The upstream repository applies BSD-3-Clause to its code. It does not clearly
publish a separate licence statement for the model weights. The converter
labels its repository BSD-3-Clause, but that claim is not an upstream legal
clarification. The manifest consequently records
`BSD-3-Clause-claimed-by-converter-review-required`, `redistributable: false`
and an unknown commercial-use status.

The checked-in admission report is therefore intentionally
`research-external-only`. Passing `--accept-license` below is an explicit local
download acknowledgement required by the asset store; it is not legal review
and does not change that outcome.

## Explicit Windows preparation

Inspect the declaration and admission report first:

```powershell
.\.venv\Scripts\python -m raster_upscale models show realesrgan-x4plus-control --json
.\.venv\Scripts\python -m raster_upscale models admission realesrgan-x4plus-control `
  --assessment docs\examples\realesrgan-x4plus-control-admission-v1.yaml `
  --json
```

The admission command exits non-zero because the expected outcome is research
only. To run the control, the owner must make a separate explicit choice:

```powershell
.\scripts\rtx\realesrgan-control.ps1 -FetchWeights `
  -AcceptedWeightTerms "BSD-3-Clause-claimed-by-converter-review-required"
```

Without `-FetchWeights`, the script never accesses the checkpoint source and
requires the already-installed asset to verify by exact SHA-256.

## What execution would prove

The script requires CUDA, runs full-frame and tiled lanes over
`technical-seams` and `technical-alpha`, and requires repeated measurements
with warmup. It then creates and locally verifies structured-privacy bundles:

- `evidence/rtx-4080/realesrgan-control-full-frame.zip`;
- `evidence/rtx-4080/realesrgan-control-tiled.zip`.

A successful local run would establish only a smoke/performance receipt for
this exact conversion, runtime and machine. Local bundle verification does not
close the off-box gate. On the Mac, verify the untouched files before extraction:

```bash
raster-upscale bundle verify evidence/rtx-4080/realesrgan-control-full-frame.zip
raster-upscale bundle verify evidence/rtx-4080/realesrgan-control-tiled.zip
```

S2 remains open until all of the following exist:

- successful full-frame and tiled RTX sessions with exact hardware/source receipts;
- common-corpus evidence bundles verified off-box on the Mac;
- frozen quality floors and blind human comparison where required;
- conversion-fidelity and legal review appropriate to the intended use.

No timing from this lane is an S10 Pareto result or a quality claim.

## Sources frozen by the declaration

- upstream code and original checkpoint publication: <https://github.com/xinntao/Real-ESRGAN>
- upstream code licence: <https://github.com/xinntao/Real-ESRGAN/blob/master/LICENSE>
- third-party conversion/model card: <https://huggingface.co/wkrettek/real-esrgan-models>
