# Hardware smoke runbook

This runbook is the scientific order for **admitting a new engine**. It is not a lock that
forbids maintaining the existing macOS desktop, and it does not require CUDA results before
Mac app work.

Execute in order. Stop on failure; fix target-specific issues before the next engine.

## 0. Shared prep (every machine)

```bash
# macOS/Linux core
python3.12 -m venv .venv
source .venv/bin/activate
pip install -U pip setuptools wheel
pip install -e ".[dev]"

raster-upscale doctor --json | tee doctor-$(hostname).json
raster-upscale corpus generate-smoke --output corpus/smoke-v0.2
```

Windows: `scripts/bootstrap.ps1` then the same doctor/corpus commands.

Transfer rule: ship **evidence ZIPs only** (no weights, no venv). Verify on the other machine:

```bash
raster-upscale bundle verify evidence/....zip
raster-upscale bundle extract --bundle evidence/....zip --output imported/...
```

## 1. Real-PLKSR on RTX 4080 (Windows)

```powershell
Set-ExecutionPolicy -Scope Process Bypass
pip install -e ".[dev,spandrel]"
.\scripts\rtx\realplksr-smoke.ps1
```

Produces:

- `evidence/realplksr-smoke/realplksr-full-frame.zip`
- `evidence/realplksr-smoke/realplksr-tiled.zip`
- `evaluations/realplksr-full-vs-tiled/` (blind package)

**Before opening answer-key:** complete the full-vs-tiled evaluation as a human.

Record: peak VRAM, wall time, seam diagnostics from the tiled session.

## 2. MFLUX SeedVR2 on Mac mini M4

```bash
chmod +x scripts/mflux/setup.sh scripts/mflux/run-smoke.sh
# Prefer python3.11 if present; otherwise PYTHON_BIN=python3.12
./scripts/mflux/setup.sh
export RASTER_UPSCALE_MFLUX_PYTHON="$PWD/.venvs/mflux-seedvr2/bin/python"
"$RASTER_UPSCALE_MFLUX_PYTHON" scripts/mflux/probe.py
./scripts/mflux/run-smoke.sh
```

Produces: `evidence/mflux-seedvr2-smoke/mflux-seedvr2-3b.zip`

Notes:

- First run may download HF/MFLUX assets (not managed by Upscale Lab hashes yet).
- Keep MFLUX package version `0.18.0` and any cache provenance with the evidence notes.
- Optional second pass: `quantize_bits=8` for memory comparison.

## 3. PiSA-SR on RTX (after provenance)

```powershell
.\scripts\pisasr\setup.ps1
# Set after reviewing licences:
# RASTER_UPSCALE_PISASR_PYTHON, _REPO, _SD21, _CHECKPOINT
& $env:RASTER_UPSCALE_PISASR_PYTHON .\scripts\pisasr\probe.py
.\scripts\pisasr\run-smoke.ps1
```

Do not claim commercial redistributability until checkpoint + SD 2.1 licences and hashes are recorded.

## 4. Cross-engine blind A/B

Only after ≥2 neural sessions share successful cases:

```bash
raster-upscale evaluation create \
  --session path/to/session-a \
  --session path/to/session-b \
  --output evaluations/cross-engine-v0

raster-upscale evaluation validate evaluations/cross-engine-v0
# distribute evaluator-package.zip only
raster-upscale evaluation summarize \
  --evaluation evaluations/cross-engine-v0 \
  --votes votes/*.json \
  --output evaluations/cross-engine-v0-summary
```

## Exit criteria (M2 + M3 partial)

- [ ] Real-PLKSR full + tiled bundles verify on a second machine  
- [ ] SeedVR2 bundle verifies on a second machine  
- [ ] At least one human full-vs-tiled preference recorded  
- [ ] Cross-engine package possible on common cases  
- [ ] No GUI work started as a substitute for missing evidence  

## Failure playbook

| Symptom | First checks |
|---------|----------------|
| Worker timeout | `worker/stderr.txt`, startup_timeout, VRAM |
| Hash mismatch | re-fetch with `--force`, check licence acceptance |
| Geometry mismatch | case reference size vs model native scale / exact resize |
| Seam false positive | residual mode needs reference or bicubic baseline |
| Bundle audit fail | run status vs session status, missing artifacts |
