# Hardware smoke execution plan

Canonical checklist for M2/M3 target machines. Agent skill copy lives under
`.grok/skills/raster-upscale-protocol/references/hardware-smokes.md`.

## Machines

| Role | Hardware | Engines |
|------|----------|---------|
| CUDA lab | Windows 11 + RTX 4080 | Real-PLKSR, PiSA-SR |
| Apple lab | Mac mini M4 24 GB | MFLUX SeedVR2 3B |
| Review | Any | `bundle verify`, blind evaluation, summarize |

## Executed RTX smoke · 14 August 2026

| Field | Observed value |
|------|----------------|
| Host | Windows 11 · NVIDIA GeForce RTX 4080 (16,376 MiB reported) |
| Captured software | PyTorch 2.13.0+cu130 · Spandrel 0.4.2; session CUDA fingerprint incomplete |
| Separate live reading | `nvidia-smi` driver 610.62 on 15 August; not embedded in the session receipt |
| Precision | BF16 requested and resolved; FP16 is unsupported by this PLKSR descriptor |
| Full-frame | 1/1 succeeded · run total 1.003 s · 30.824 MB PyTorch peak allocation |
| Tiled | 2/2 succeeded · run totals 0.858–1.168 s · 27.521 MB PyTorch peak allocation |
| Evidence | `evidence/rtx-4080/realplksr-{full-frame,tiled}.zip`, verified locally |

These are smoke measurements, not warm p50/p95, total VRAM, Pareto, quality, seam
calibration or off-box verification evidence.

## Order

1. ~~Real-PLKSR full-frame + tiled on RTX → evidence ZIPs + blind package~~ **executed; votes/off-box verification open**
2. SeedVR2 on Mac → evidence ZIP  
3. PiSA-SR on RTX (after licence/path resolution) → evidence ZIP  
4. Cross-engine blind A/B on common successful cases  
5. Fix runtime failures **before** OSEDiff, extra metrics, or GUI  

## Commands (short form)

### RTX Real-PLKSR

```powershell
pip install -e ".[dev,spandrel,metrics]"
.\scripts\rtx\install-pytorch-cuda.ps1  # replace the PyPI CPU wheel
.\scripts\rtx\rtx-4080-day.ps1          # preferred: writes benchmarks/rtx-4080/
# or the older path:
.\scripts\rtx\realplksr-smoke.ps1
```

See `docs/rtx-4080-day.md`. Never rent a GPU.

### Mac SeedVR2

```bash
./scripts/mflux/setup.sh   # PYTHON_BIN=python3.12 if needed
export RASTER_UPSCALE_MFLUX_PYTHON="$PWD/.venvs/mflux-seedvr2/bin/python"
./scripts/mflux/run-smoke.sh              # 2-case unquantized
# after first download:
python scripts/mflux/record-provenance.py \
  --output evidence/mflux-seedvr2-smoke/provenance-seedvr2-assets.json
./scripts/mflux/run-expanded-q8.sh        # 11-case 8-bit multi-family
```

### PiSA-SR

```powershell
.\scripts\pisasr\setup.ps1
# set RASTER_UPSCALE_PISASR_* paths after licence review
.\scripts\pisasr\run-smoke.ps1
```

### Verify on another machine

```bash
raster-upscale bundle verify evidence/ENGINE-SESSION.zip
```

## Definition of done for this slice

- [x] Two Real-PLKSR bundles verify on the RTX host
- [ ] Two Real-PLKSR bundles verify off-box  
- [ ] One SeedVR2 bundle verifies off-box  
- [ ] Human full-vs-tiled votes recorded without answer-key peek  
- [x] `doctor-*.json` + session timings stored with evidence notes
- [x] STATUS.md updated with measured facts only

Do not mark neural quality as “good” without the blind summary.
