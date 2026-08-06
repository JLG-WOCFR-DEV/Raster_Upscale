# Campaign · degradation matrix v1

Controlled **scale × JPEG** stress matrix to complement the clean smoke corpus.

## Corpus

| Field | Value |
|-------|--------|
| Path | `corpus/degradation-matrix-v1/` |
| Generator | `raster-upscale corpus generate-degradation-matrix` |
| Sources | smoke `text-ui-document-01…04` + `portrait-01…02` |
| Scales | 2, 4 |
| JPEG | 30, 50, 70 |
| Cases | **36** (`{source}-s{scale}-j{quality}`) |
| Families | `deg-text-ui-document`, `deg-portrait` |

Recipe per case: Lanczos downsample ×scale → JPEG roundtrip q=quality. LR stored as PNG of the degraded pixels (stable hashes).

## Campaign manifest

`campaigns/degradation-matrix-v1.yaml`

| Benchmark | Model | Output root |
|-----------|-------|-------------|
| `lanczos` | lanczos | `benchmarks/lanczos-degradation-matrix/` |
| `seedvr2-q8` | mflux-seedvr2-3b q8 | `benchmarks/mflux-seedvr2-degradation-q8/` |

Judges: LPIPS, redgradation, OCR, face-artifact, scoreboard.

## Commands

```bash
# 1) Corpus (from smoke references)
raster-upscale corpus generate-degradation-matrix --overwrite
raster-upscale corpus validate corpus/degradation-matrix-v1/corpus.json

# 2) Benchmarks
export RASTER_UPSCALE_MFLUX_PYTHON="$PWD/.venvs/mflux-seedvr2/bin/python"
export RASTER_UPSCALE_ENABLE_LPIPS=1
raster-upscale campaign validate campaigns/degradation-matrix-v1.yaml
raster-upscale campaign run campaigns/degradation-matrix-v1.yaml --only lanczos --skip-judges
raster-upscale campaign run campaigns/degradation-matrix-v1.yaml --only seedvr2-q8 --skip-judges

# 3) Judges (latest sessions under each output_root)
export RASTER_UPSCALE_OCR_PYTHON="$PWD/.venvs/paddle-ocr/bin/python"   # optional
raster-upscale campaign judge campaigns/degradation-matrix-v1.yaml

# Or ad-hoc unified judge:
raster-upscale judge run \
  --session benchmarks/lanczos-degradation-matrix/<session> \
  --session benchmarks/mflux-seedvr2-degradation-q8/<session> \
  --lpips --redgradation --ocr --face-artifact \
  --output evaluations/campaigns/degradation-matrix-v1
```

## Unified CLI (B)

| Command | Role |
|---------|------|
| `raster-upscale judge run --session A --session B --lpips --ocr …` | One-shot multi-judge |
| `raster-upscale campaign validate PATH.yaml` | Schema + corpus check |
| `raster-upscale campaign run PATH.yaml` | Benchmarks + judges |
| `raster-upscale campaign judge PATH.yaml` | Judges only |

## Executed results (Mac M4)

| Engine | Session | Status |
|--------|---------|--------|
| Lanczos | `…/20260804T224643Z_lanczos_8acc5494` | 36/36 |
| SeedVR2 q8 | `…/20260804T234946Z_mflux-seedvr2-3b_0969ffd2` | 36/36 |

| Judge | Outcome |
|-------|---------|
| LPIPS | Seed **36–0** |
| Face-artifact | Seed **36–0** |
| OCR CER (all views) | Seed **16–12** (+20 ties) |
| OCR CER full-frame **by scale** | **×2 Lanczos 12–0** · **×4 Seed 12–0** (JPEG does not flip) |
| Redgradation | Lanczos **36–0** (every cell) |

Reports: `evaluations/campaigns/degradation-matrix-v1/` (+ `NOTES.md`, `scoreboard/`, `matrix-slice/`).

## Reading

Harder JPEG/scale stress **does not** overturn Seed on LPIPS/face. OCR is **scale-gated**: mild ×2 favours Lanczos CER; heavy ×4 favours Seed. JPEG quality alone is not the switch. Redgradation stays Lanczos-only on every cell.

```bash
# Re-slice ranks after a new judge run
python scripts/metrics/matrix_slice_report.py \
  --rank evaluations/campaigns/degradation-matrix-v1/ocr/ocr-rank.json \
  --rank evaluations/campaigns/degradation-matrix-v1/lpips/lpips-rank.json \
  --rank evaluations/campaigns/degradation-matrix-v1/redgradation/redgradation-rank.json \
  --full-view-only \
  --output evaluations/campaigns/degradation-matrix-v1/matrix-slice
```
