# docTR second OCR engine

docTR (Mindee, Apache-2.0) is the **second** OCR required by S8 for any generic
document claim. It does not replace PaddleOCR. Default ranking remains Paddle.

Pinned architectures: detection `db_resnet50`, recognition `crnn_vgg16_bn`.

## Isolated install

```bash
chmod +x scripts/ocr/setup-doctr.sh scripts/ocr/probe-doctr.py
./scripts/ocr/setup-doctr.sh
export RASTER_UPSCALE_OCR2_PYTHON="$PWD/.venvs/doctr-ocr/bin/python"
"$RASTER_UPSCALE_OCR2_PYTHON" scripts/ocr/probe-doctr.py
```

Probe records resolved package versions and, after the first model download,
weight paths / sizes / SHA-256. Copy those hashes into
`src/raster_upscale/metrics/builtin/evaluators-v1.yaml` (`doctr-text-v1` assets)
when they are known. Until then the evaluator stays `incomplete`.

## Keys

| Paddle (default) | docTR |
| --- | --- |
| `ocr_cer` / `ocr_wer` | `doctr_cer` / `doctr_wer` |
| `ocr_cer_en` / `ocr_cer_fr` | `doctr_cer_en` / `doctr_cer_fr` |
| `ocr_cer_gt` | `doctr_cer_gt` |
| `ocr_digit_cer` | `doctr_digit_cer` |
| `ocr_field_exact_rate` | `doctr_field_exact_rate` |

Same Levenshtein implementation. Language suffix is unchanged.

## Rankers

Default `--engine paddle`. Always write docTR results to a **different** output
directory.

```bash
"$RASTER_UPSCALE_OCR2_PYTHON" scripts/metrics/ocr_rank_sessions.py \
  --engine doctr \
  --output evaluations/ocr-doctr-rank-... \
  --session path/to/lanczos --session path/to/seedvr2

"$RASTER_UPSCALE_OCR2_PYTHON" scripts/metrics/annotation_ocr_rank_sessions.py \
  --engine doctr \
  --annotations corpus/scanned-forms-v1/source-annotations \
  --output evaluations/annotation-ocr-doctr-en-... \
  --session path/to/lanczos --session path/to/seedvr2
```

A generic document claim still requires the full S8 grid on **both** engines.
This package only adds the second engine.

## Control ranking (13 August 2026)

Annotation-GT ranker, same sessions as the Paddle FUNSD/XFUND campaigns.
Exploratory, not an S8 gate.

| Language | ×2 | ×4 |
| --- | --- | --- |
| EN FUNSD (n=12 pairs) | Lanczos 12–0 | SeedVR2 q8 12–0 |
| FR XFUND (n=8 pairs) | Lanczos 8–0 | SeedVR2 q8 8–0 |

Reports: `evaluations/annotation-ocr-doctr-en/`, `evaluations/annotation-ocr-doctr-fr/`.
Same scale-gate *sense* as Paddle. Absolute CER is not comparable across OCR engines.
