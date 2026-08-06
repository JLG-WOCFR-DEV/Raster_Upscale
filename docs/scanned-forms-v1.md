# Scanned forms corpus v1 (FUNSD)

Real **noisy scanned office forms** imported for Upscale Lab OCR / SR evaluation.

## Source

| Field | Value |
|-------|--------|
| Dataset | **FUNSD** — Form Understanding in Noisy Scanned Documents |
| Paper | Jaume, Ekenel, Thiran · ICDAR-OST 2019 |
| URL | https://guillaumejaume.github.io/FUNSD/ |
| Zip | `dataset.zip` (cached under `.cache/external-datasets/funsd.zip`) |
| Licence | **Research / educational / non-commercial** (see `corpus/scanned-forms-v1/LICENSE_NOTE.txt`) |
| Origin | Subset of RVL-CDIP noisy scans |

Always keep `PROVENANCE.json` and cite the paper if you publish results.

## Lab packaging

```bash
raster-upscale corpus import-funsd --overwrite --limit 12
# default: 12 training pages × scales {2,4} × JPEG 50 → 24 cases
raster-upscale corpus validate corpus/scanned-forms-v1/corpus.json
```

| Item | Path |
|------|------|
| Corpus | `corpus/scanned-forms-v1/` |
| Manifest | `corpus/scanned-forms-v1/corpus.json` |
| Provenance | `corpus/scanned-forms-v1/PROVENANCE.json` |
| Annotations | `corpus/scanned-forms-v1/source-annotations/` |
| Campaign | `campaigns/scanned-forms-v1.yaml` |

Case ids: `funsd-{page}-s{scale}-j{quality}` (compatible with `matrix_slice`).

## Campaign

```bash
export RASTER_UPSCALE_MFLUX_PYTHON="$PWD/.venvs/mflux-seedvr2/bin/python"
export RASTER_UPSCALE_OCR_PYTHON="$PWD/.venvs/paddle-ocr/bin/python"
export RASTER_UPSCALE_ENABLE_LPIPS=1
export PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True

raster-upscale campaign validate campaigns/scanned-forms-v1.yaml
raster-upscale campaign run campaigns/scanned-forms-v1.yaml --only lanczos --skip-judges
raster-upscale campaign run campaigns/scanned-forms-v1.yaml --only seedvr2-q8 --skip-judges
raster-upscale campaign judge campaigns/scanned-forms-v1.yaml
```

## Notes for the lab protocol

- **Reference** = original FUNSD scan (already degraded office scan).
- **Input** = further lab downsample + JPEG (extra controlled stress).
- Known-reference metrics compare upscaled output to the **FUNSD page**, not a clean digital original.
- Do **not** ship commercial products on this subset without clearing licence.

## Executed results (Mac M4)

| Judge | Outcome |
|-------|---------|
| LPIPS | Seed **24–0** |
| Redgradation | Lanczos **24–0** |
| OCR full-frame ×2 | Lanczos **12–0** |
| OCR full-frame ×4 | Seed **12–0** |

Confirms the synthetic matrix finding on **real** noisy scans: OCR preference is **scale-gated**.

Reports: `evaluations/campaigns/scanned-forms-v1/` (`SUMMARY.md`, `matrix-slice/`, …).
