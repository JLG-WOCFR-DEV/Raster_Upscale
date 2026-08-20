# RTX 4080 day (local only)

This runbook was executed successfully on 14 August 2026 for the Real-PLKSR BF16
full-frame/tiled smoke. Reuse it for controlled reruns on the owner's Windows PC.
No cloud, no paid GPU, no new engines "while we are there". Sessions live under
`benchmarks/rtx-4080/`.

## Before you leave the Mac

```bash
git log -1 --oneline          # note the commit you clone on Windows
raster-upscale export nvidia  # optional pack + ZIP
```

Bring the commit hash (or the nvidia ZIP) plus this file.

## On the 4080

```powershell
git clone <repo>
cd Raster_Upscale
git checkout <the-mac-commit>
python -m venv .venv
.\.venv\Scripts\python -m pip install -U pip
.\.venv\Scripts\python -m pip install -e ".[dev,spandrel,metrics]"
# PyPI fournit la roue torch CPU ; installer ensuite la variante CUDA officielle.
.\scripts\rtx\install-pytorch-cuda.ps1

# Default pip torch is CPU-only. Prefer the lab installer, or a CUDA wheel:
.\scripts\rtx\install-pytorch-cuda.ps1
# Fallback:
# .\.venv\Scripts\python -m pip uninstall -y torch torchvision
# .\.venv\Scripts\python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126

# Confirm the driver and the wheel before the smoke:
nvidia-smi
.\.venv\Scripts\python -c "import torch; print(torch.__version__, torch.version.cuda, torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'NO CUDA')"

# One script (stop if doctor still says cuda_available=false):
.\scripts\rtx\rtx-4080-day.ps1 -SkipPiSA
```

If `nvidia-smi` fails, install a current NVIDIA Game Ready / Studio driver first, reboot, then retry. Do not run the smoke on a CPU torch.

What it does:

1. `doctor --json --require-cuda > doctor-rtx-4080.json` — CUDA must be true, sinon le script s'arrête avant tout téléchargement.
2. Smoke corpus if missing.
3. Fetch Real-PLKSR (`--accept-license CC-BY-4.0`) unless `-SkipDownload`.
4. Full-frame + tiled en `bf16` (le checkpoint PLKSR refuse `fp16`) sur `technical-seams` et tiled alpha → `benchmarks/rtx-4080/`.
5. Evidence ZIPs + blind A/B full vs tiled → `evidence/rtx-4080/`, `evaluations/rtx-4080/`.
6. Optional PiSA research smoke (`-SkipPiSA` to omit). No managed PiSA weights.

Repeated timings (warmup + measured samples, same cases full-frame and tiled) are a
separate lane:

```powershell
.\scripts\rtx\realplksr-repeated.ps1
```

Output: `benchmarks/rtx-4080/realplksr-repeated/`. Publish only values from
`machine-summary.json`. This is not an S10 Pareto and not a quality claim.

The required S2 Real-ESRGAN control is a separate, research-only lane. It never
downloads weights by default. Read `docs/realesrgan-control.md` and inspect the
admission report before making the explicit local-download choice:

```powershell
.\scripts\rtx\realesrgan-control.ps1 -FetchWeights `
  -AcceptedWeightTerms "BSD-3-Clause-claimed-by-converter-review-required"
```

This acknowledgement is not legal review. Until that script has actually run,
no RTX or conversion-fidelity evidence exists for the candidate. A successful
run writes locally verified `realesrgan-control-full-frame.zip` and
`realesrgan-control-tiled.zip` under `evidence/rtx-4080/`; they still require
untouched off-box verification on the Mac.

Executed 18 August 2026 on this PC. See `docs/rtx-4080-transfer-v1.md`.

Or the older entry: `.\scripts\rtx\realplksr-smoke.ps1` (writes the legacy `benchmarks/realplksr-smoke/` paths).

## Bring back to the Mac

- `doctor-rtx-4080.json`
- `evidence/rtx-4080/*.zip`
- `evaluations/rtx-4080/realplksr-full-vs-tiled/evaluator-package.zip` (optional)

Do not copy or open `answer-key.json` before the votes are exported. The evaluator package is
the blind transfer artifact; keep the answer key separate.

Then:

```bash
raster-upscale bundle verify evidence/rtx-4080/realplksr-full-frame.zip
raster-upscale bundle verify evidence/rtx-4080/realplksr-tiled.zip
```

R5 (seam calibration) starts only after those tiled outputs exist. AuraSR smoke waits for an owner slot decision. Never rent.
