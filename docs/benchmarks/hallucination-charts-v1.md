# hallucination-charts v1

Frozen identifier: **`hallucination-charts-v1`**.

This is an exploratory, uncalibrated localisation protocol for two S6 chart
classes. It is not a product hallucination score, not a pass/fail badge, and
not a reason to run `best-of-n`.

Changing a chart geometry, a mask rule, or a measured fraction **increments**
the matching evaluation schema (`glyph-hallucination-evaluation-vN` or
`line-hallucination-evaluation-vN`). Do not silently reinterpret v1/v2 fields.

## Charts

| Class | Generator | GT | Protocol |
| --- | --- | --- | --- |
| Digits without a system font | `raster_upscale.hallucination.chart` | stroke / far-field / counter masks | `glyph-addition-deletion-v2` |
| H / V / diagonal strokes | `raster_upscale.hallucination.lines` | stroke, corridor, junction masks | `line-addition-break-v2` |

## Measured fractions (lower is not “better” without a human gate)

**Glyphs**

- `far_field_addition_fraction` — ink connected to the image border, away from glyphs
- `counter_fill_fraction` — ink inside closed counters (0, 4, 6, 8, 9)
- `stroke_deletion_fraction` — missing ink in the stroke core
- `near_field_addition_fraction` — ink next to a stroke (includes resample blur)

**Lines**

- far-field addition
- stroke break
- corridor addition
- shaft beading (block-mean luma vs shaft 90th percentile)
- junction halo

## Multi-seed

`scripts/evaluate_glyph_hallucination.py --seeds 0,1,2,…` writes a
`glyph-hallucination-seed-study-v1` summary: rate of seeds with far-field
addition > 0, and the observed maximum. That is not a calibrated probability.
Picking the best seed is forbidden.

HY-14 (`hallucination-charts-hy14-v1`) adds two extra charts (counters 8/0/6
at 12 px, French 1/7) and eleven declared seeds. It does **not** replace this
v1 latin chart and does not close S6. See
[hy14-s6-glyph-hardening.md](../hy14-s6-glyph-hardening.md).

## Output contracts

- `schemas/glyph-hallucination-evaluation-v2.schema.json`
- `schemas/glyph-hallucination-seed-study-v1.schema.json`
- `schemas/line-hallucination-evaluation-v2.schema.json`

Readers refuse unknown future versions.

## How to run

```bash
python scripts/evaluate_glyph_hallucination.py \
  --output-dir evaluations/glyph-hallucination-lanczos \
  --model lanczos --scale 2

python scripts/evaluate_line_hallucination.py \
  --output-dir evaluations/line-hallucination-lanczos \
  --model lanczos --scale 2
```

## How to cite

Upscale Lab, *hallucination-charts v1* (2026). Exploratory structural charts
for far-field addition, counter-fill, stroke deletion, corridor, beading, and
junction halo. Not human-calibrated.

## Limits

- Synthetic charts only; no faces, photos, or real documents.
- n small does not prove absence of hallucination.
- Near-field / corridor / halo include legitimate resample blur (especially Lanczos).
- Status remains `exploratory` / `uncalibrated`.

Details: [glyph-hallucination.md](../glyph-hallucination.md),
[line-hallucination.md](../line-hallucination.md).
