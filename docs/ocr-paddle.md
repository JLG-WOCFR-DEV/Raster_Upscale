# PaddleOCR text consistency metrics

> Correction historique (9 août 2026) : les runs et dossiers nommés `fp16` dans les
> résultats antérieurs au correctif dtype ont réellement utilisé le défaut MFLUX
> `bfloat16`. Les scores restent valides comme comparaison legacy unquantized/q8, mais ne
> prouvent pas une comparaison fp16/q8 contrôlée.

Upscale Lab can measure whether super-resolution preserves readable text by
running the **same OCR engine** on the reference image and the model output,
then computing:

- **CER** — character error rate (lower is better)
- **WER** — word error rate (lower is better)

Default backend: **PaddleOCR** (open source, Apache-2.0 ecosystem). The second
engine is **docTR** (`docs/ocr-doctr.md`); it is never selected by default.
Tesseract is only a packaging fallback if docTR cannot be installed.

## Install (isolated environment)

Validated dependency pair: **PaddlePaddle 3.3.1 + PaddleOCR 3.7.0**. PaddleX 3.7.x
currently pins PyYAML 6.0.2; the project metadata deliberately keeps that compatible.

```bash
chmod +x scripts/ocr/setup.sh scripts/ocr/probe.py
./scripts/ocr/setup.sh
export RASTER_UPSCALE_OCR_PYTHON="$PWD/.venvs/paddle-ocr/bin/python"
"$RASTER_UPSCALE_OCR_PYTHON" scripts/ocr/probe.py
```

Or into an existing env (may conflict with other torch/paddle stacks):

```bash
pip install -e ".[ocr]"
```

## Enable on live runs

```bash
export RASTER_UPSCALE_ENABLE_OCR=1
export RASTER_UPSCALE_OCR_LANG=en          # or fr
# export RASTER_UPSCALE_OCR_DEVICE=cpu     # default
raster-upscale benchmark run ... --model ...
```

OCR runs only when a reference image exists and the case family is
`text-ui-document` or `technical` (or when forced via recompute `--ocr --ocr-all`).

French:

```bash
export RASTER_UPSCALE_OCR_LANG=fr
"$RASTER_UPSCALE_OCR_PYTHON" scripts/metrics/recompute_session_metrics.py --ocr --ocr-all path/to/session
```

Mac multi-wave FR ranking: `evaluations/ocr-auto-rank-mac-wave1234-fr/`.  
French synthetic corpus: `scripts/corpus/generate_french_text.py` → ranking `evaluations/ocr-auto-rank-french-text/`.

Metric keys store both last-run generics (`ocr_cer`) and language suffixes (`ocr_cer_fr`, `ocr_cer_en`) so dual-language recomputes can coexist.

## Recompute on an existing session

```bash
"$RASTER_UPSCALE_OCR_PYTHON" scripts/metrics/recompute_session_metrics.py --ocr \
  benchmarks/mflux-seedvr2-expanded-q8/SESSION_ID
```

## Interpreting scores

| Metric | Meaning |
|--------|---------|
| `ocr_cer` | Edit distance / reference length (chars) — **lower better** |
| `ocr_wer` | Edit distance / reference length (words) — **lower better** |
| `ocr_reference_text` / `ocr_output_text` | Truncated transcripts (in `run.json` only) |

### Automatic OCR ranking (no human votes)

```bash
"$RASTER_UPSCALE_OCR_PYTHON" scripts/metrics/ocr_rank_sessions.py \
  --session path/to/session-a \
  --session path/to/session-b \
  --rois \
  --output evaluations/ocr-auto-rank
```

Reports: `evaluations/ocr-auto-rank-mac/`, `evaluations/ocr-auto-rank-mac-text/`.

### First Mac measurements (PaddleOCR 3.7, en, CPU)

| Case | SeedVR2 unquantized legacy CER | SeedVR2 q8 CER | Lanczos CER |
|------|--------------------------------:|---------------:|------------:|
| text-ui-document-01 | **0.109** | **0.109** | 0.198 |
| technical-orientation | **0.127** | **0.127** | 0.186 |

- SeedVR2 **beats Lanczos** on text CER (also **4–0** pairwise with ties on expanded q8 vs Lanczos).
- **Legacy unquantized ≡ q8** CER on these text cases (4 ties). This does not establish
  fp16/q8 parity; q8 remains the historical Mac lab default for measured speed/memory.
- Cases without readable text (many sentinels) are excluded from aggregates (&lt;8 OCR reference chars).

Caveats:

- OCR itself errs; use as a **relative** score (same engine on both images).
- First call downloads Paddle detection/recognition models into `~/.paddlex/`.
- Not a substitute for human reading of text UI cases.
- Licence of PaddleOCR models is generally Apache-2.0; re-check upstream if redistributing weights.
- Set `PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True` to skip slow host connectivity checks.
