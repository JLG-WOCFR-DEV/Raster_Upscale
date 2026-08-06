# Output diagnostics introduced in 0.4

## Declared tile-boundary analysis

Spandrel tiled inference now reports every vertical and horizontal core boundary in final-output pixel coordinates. The run orchestrator analyses discontinuities at those declared positions.

The detector operates on a residual:

- `output − ground truth` when a reference image exists;
- otherwise `output − bicubic(source)`.

Using a residual suppresses legitimate scene edges that happen to cross a tile boundary. The report records mean and percentile excess gradients, suspicious-pixel fractions and signed coherence, plus an annotated preview.

These values are diagnostics, not a calibrated perceptual score. No fixed pass/fail threshold is claimed until real neural outputs have been inspected and compared with untiled controls.

## Encoded-RGB colour transport diagnostics

Runs with ground truth now include:

- mean bias per RGB channel;
- RGB bias magnitude;
- luma bias and luma MAE;
- chroma MAE;
- output clipping fraction and clipping delta.

The current calculations are performed in normalized encoded RGB. They are useful for detecting obvious channel drift, clipping and transport regressions, but they are not a substitute for a scene-linear, ICC-aware colour pipeline or Delta-E evaluation.

## Exact case selection

`benchmark run` accepts repeatable exact case filters:

```bash
raster-upscale benchmark run ... \
  --case technical-seams \
  --case technical-alpha
```

Unknown ids fail before a model is loaded, preventing expensive sessions started with a misspelled selector.
