# Session debugging tools

Upscale Lab includes lightweight debug tools for benchmark sessions. They do **not**
re-run inference; they audit what is already on disk.

## Environment + judges

```bash
raster-upscale doctor
raster-upscale doctor --json
```

`doctor` now reports automatic-judge readiness (LPIPS, DISTS, FaceNet, PaddleOCR env,
built-in redgradation / face-artifacts / scoreboard / session inspect).

## Inspect one session

```bash
raster-upscale session inspect benchmarks/mflux-seedvr2-expanded-q8/<session_id>
raster-upscale session inspect PATH --json -o /tmp/inspect.json
raster-upscale session inspect PATH --case clean-photo-01
raster-upscale session inspect PATH --no-logs   # skip worker log tails
```

Reports:

- success/fail counts;
- per-case missing artifacts (`output`, `input_normalized`, reference…);
- metric coverage (PSNR, LPIPS, OCR, redgrad, face, …);
- worker stderr/stdout tails for failed or noisy runs;
- **suggestions** (e.g. recompute `--lpips`, set `RASTER_UPSCALE_OCR_PYTHON`).

Exit code `1` if structural errors or failed cases.

## Compare two sessions

```bash
raster-upscale session compare SESSION_A SESSION_B
raster-upscale session compare A B --metric reference_lpips_alex --metric ocr_cer
raster-upscale session compare A B --json -o /tmp/compare.json
```

Diffs shared `case_id`s. `Δ` is **right − left** for each metric.

## Related scripts

| Script | Role |
|--------|------|
| `scripts/metrics/recompute_session_metrics.py` | Fill missing PSNR/LPIPS/OCR/text/redgrad (multi-session) |
| `scripts/metrics/*_rank_sessions.py` | Auto judges (OCR, LPIPS, ROI, face, redgrad) |
| `scripts/metrics/lab_scoreboard.py` | Roll-up all rank JSON |
| `raster-upscale bundle audit` | Evidence package integrity |

### Batch recompute (persist optional metrics into run.json)

Does not re-run models. Prefer `--additive` to leave existing PSNR/LPIPS alone:

```bash
.venvs/mflux-seedvr2/bin/python scripts/metrics/recompute_session_metrics.py \
  --additive --redgradation --text \
  benchmarks/mflux-seedvr2-expanded-q8/<session> \
  benchmarks/lanczos-expanded-mac/<session>
```

Flags: `--lpips` · `--text` · `--ocr` / `--ocr-all` · `--redgradation` · `--additive`.

## When to use what

| Symptom | Tool |
|---------|------|
| “Did this session finish cleanly?” | `session inspect` |
| “Why is LPIPS missing?” | `session inspect` coverage + suggestions |
| “Worker crashed?” | `session inspect` stderr tails / run directory |
| “Is Seed better than Lanczos on PSNR?” | `session compare` or rank scripts |
| “Environment ready for OCR/face?” | `doctor` |
