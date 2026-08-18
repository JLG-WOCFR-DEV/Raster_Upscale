# seam-calibration v1

Frozen identifier: **`seam-calibration-v1`**.

This is an exploratory instrument protocol for the declared-boundary residual
seam detector. It is not a product seam score, not a pass/fail badge, and not
a `deterministic` claim about tiled neural inference.

Changing a chart geometry, split, or instrument constant **increments** the
protocol id. Do not silently reinterpret v1 fields.

## Instrument (pre-registered)

| Constant | Value | Meaning |
| --- | --- | --- |
| residual | reference-residual | `output − reference` |
| `comparison_window` | 6 | local gradient neighbourhood |
| `absolute_threshold` | 3.0 luma | used only to form `suspicious_fraction` |
| `ratio_threshold` | 1.5 | used only to form `suspicious_fraction` |

Those thresholds describe the current detector. They are not a quality floor
and must not be copied into a product badge.

## Split

- **Calibration** — known amplitudes/offsets used to record detector response.
- **Holdout** — reserved. A study is invalid as a calibration source if
  `holdout_used_for_threshold` is ever true. v1 forbids selecting a threshold.

## Chart kinds

| Kind | Expected instrument behaviour |
| --- | --- |
| `absent` | smooth field, declared boundary, residual excess 0 |
| `injected` | known luma step at `declared_boundary + offset` |
| `crossing-edge` | the same step in reference and output; residual excess 0 |

Scale changes move declared output boundaries with `core * scale`. Overlap
changes context read boxes; core boundaries stay exact and non-overlapping.

## Replay

The only bit-exact statement is: identical PNG bytes replayed through
`compute_seam_metrics` yield an identical canonical metrics digest. That is
detector stability, not tiled-engine determinism.

## Output contract

- `schemas/seam-calibration-study-v1.schema.json`
- `decision_status` is always `not-a-gate`
- `deterministic_claim` is always `not-claimed`
- `selected_threshold` is always `null`

Confront real RTX tiled outputs in a separate observation directory. Do not
fit thresholds on those outputs or on the holdout.

```bash
python scripts/evaluate_seam_calibration.py --output evaluations/seam-calibration-v1
```
