# Scanned French forms v1 (XFUND)

Real **French** scanned forms from the **XFUND** multilingual form benchmark.

## Source

| Field | Value |
|-------|--------|
| Dataset | XFUND fr.val |
| Paper | Xu et al., LayoutXLM / XFUND · Findings of ACL 2022 |
| Release | https://github.com/doc-analysis/XFUND/releases/tag/v1.0 |
| Files | `fr.val.zip` + `fr.val.json` |
| Licence | Research benchmark — see `LICENSE_NOTE.txt` |

## Import

```bash
# assets expected under .cache/external-datasets/
mkdir -p .cache/external-datasets/xfund-fr/val
# download fr.val.zip + fr.val.json from the XFUND v1.0 release, then:
unzip -qo .cache/external-datasets/xfund-fr.val.zip -d .cache/external-datasets/xfund-fr/val

raster-upscale corpus import-xfund-fr --overwrite --limit 8
raster-upscale corpus validate corpus/scanned-forms-fr-v1/corpus.json
```

Default: **8 pages** × scales {2,4} × JPEG 50 → **16 cases**.  
Reference long side capped at **1600px** for lab runtime.

## Campaign

```bash
export RASTER_UPSCALE_MFLUX_PYTHON="$PWD/.venvs/mflux-seedvr2/bin/python"
export RASTER_UPSCALE_OCR_PYTHON="$PWD/.venvs/paddle-ocr/bin/python"
export RASTER_UPSCALE_OCR_LANG=fr
export RASTER_UPSCALE_ENABLE_LPIPS=1
export PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True

raster-upscale campaign run campaigns/scanned-forms-fr-v1.yaml
```

Annotation GT OCR:

```bash
"$RASTER_UPSCALE_OCR_PYTHON" scripts/metrics/annotation_ocr_rank_sessions.py \
  --session path/seed --session path/lanczos \
  --annotations corpus/scanned-forms-fr-v1/source-annotations \
  --output evaluations/campaigns/scanned-forms-fr-v1/annotation-ocr
```

## Executed results (Mac M4)

| Judge | Outcome |
|-------|---------|
| LPIPS | Seed **16–0** |
| Redgradation | Lanczos **16–0** |
| OCR full / ann. GT ×2 | Lanczos **8–0** |
| OCR full / ann. GT ×4 | Seed **8–0** |

Reports: `evaluations/campaigns/scanned-forms-fr-v1/` · evidence ZIPs under `evidence/scanned-forms-fr-v1/`.
