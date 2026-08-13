# RTX 4080 day (local only)

Do this **last**, on the owner's Windows PC. No cloud, no paid GPU, no new engines
"while we are there". Sessions live under `benchmarks/rtx-4080/`.

## Before you leave the Mac

```bash
git log -1 --oneline          # note the commit you clone on Windows
raster-upscale export nvidia  # optional pack + ZIP
```

Bring the commit hash (or the nvidia ZIP) plus this file.

## On the 4080

```powershell
git clone <repo>
cd ChatGPT-Upscale_Lab
git checkout <the-mac-commit>
python -m venv .venv
.\.venv\Scripts\python -m pip install -U pip
.\.venv\Scripts\python -m pip install -e ".[dev,spandrel,metrics]"

# One script:
.\scripts\rtx\rtx-4080-day.ps1
```

What it does:

1. `doctor --json > doctor-rtx-4080.json` — CUDA must be true.
2. Smoke corpus if missing.
3. Fetch Real-PLKSR (`--accept-license CC-BY-4.0`) unless `-SkipDownload`.
4. Full-frame + tiled `technical-seams` (and tiled alpha) → `benchmarks/rtx-4080/`.
5. Evidence ZIPs + blind A/B full vs tiled → `evidence/rtx-4080/`, `evaluations/rtx-4080/`.
6. Optional PiSA research smoke (`-SkipPiSA` to omit). No managed PiSA weights.

Or the older entry: `.\scripts\rtx\realplksr-smoke.ps1` (writes the legacy `benchmarks/realplksr-smoke/` paths).

## Bring back to the Mac

- `doctor-rtx-4080.json`
- `evidence/rtx-4080/*.zip`
- `evaluations/rtx-4080/` (optional, for the blind HTML)

Then:

```bash
raster-upscale bundle verify evidence/rtx-4080/realplksr-full-frame.zip
raster-upscale bundle verify evidence/rtx-4080/realplksr-tiled.zip
```

R5 (seam calibration) starts only after those tiled outputs exist. AuraSR smoke waits for an owner slot decision. Never rent.
