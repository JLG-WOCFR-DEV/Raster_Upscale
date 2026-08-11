# Evaluator manifests

Metric values are reproducible only when the evaluator itself is evidence. The versioned catalog
`src/raster_upscale/metrics/builtin/evaluators-v1.yaml` maps every registered metric and protocol to
exactly one evaluator manifest.

Each manifest records:

- source module and Raster_Upscale revision;
- package constraints, upstream repository/revision, and code licence;
- required model/feature weights, source, revision, size, SHA-256, and separate licence;
- weight serialization format, including the Torch-pickle risk of current LPIPS/DISTS/FaceNet assets;
- EXIF handling, encoded or linear colour space, transfer, channels, range, resizing, crop/alignment,
  and normalization;
- dtype, device, determinism statement, aggregation, and missing-data policy;
- upstream reference, wrapper-parity status, development fixtures, frozen final fixtures, and human
  calibration evidence.

The catalog and runtime snapshot have generated JSON Schemas:

- `schemas/evaluator-catalog-v1.schema.json`;
- `schemas/evaluator-snapshot-v1.schema.json`.

## Status is a gate

Evaluator status is one of `exploratory`, `human-calibrated`, or `rejected`. A manifest cannot claim
`human-calibrated` without a disjoint frozen-test partition, calibration evidence, and completed or
non-applicable upstream parity. Development and final fixture lists cannot overlap.

At 0.5.0 all nine evaluators remain `exploratory`. This is intentional:

| Evaluator | Reproducibility | Main open condition |
| --- | --- | --- |
| Encoded RGB/alpha | declared pins | no product acceptance threshold or scene-linear colour path |
| LPIPS AlexNet | declared pins | official-wrapper parity and frozen test set pending |
| DISTS | declared pins | official-wrapper parity and frozen test set pending |
| PaddleOCR CER/WER | incomplete | detector/recognizer/classifier assets selected dynamically, without SHA-256 pins |
| FaceNet VGGFace2 ROI | declared pins | no biometric or human-preference calibration |
| Face artifact proxy | declared pins | composite weights not calibrated against multi-rater labels |
| Source redgradation | declared pins | no calibrated relation to hallucination severity |
| Seam residual | declared pins | thresholds not calibrated against blinded inspection |
| Wall time | declared pins | hardware-specific and inherently variable |

Known LPIPS, DISTS, TorchVision AlexNet/VGG16, and FaceNet weights are pinned in the catalog. A pin
is a declaration, not proof that a particular run loaded that file; evaluator status therefore stays
exploratory until the execution path verifies and records those assets.

## Inspection and evidence propagation

```bash
raster-upscale judge evaluators
raster-upscale judge evaluators --json
```

The snapshot resolves installed package versions and hashes the local evaluator source module. A
missing optional package is retained as a qualification reason rather than hiding the evaluator.

Benchmark and ranking metadata include only the evaluator manifests relevant to their profile, plus
the catalog hash and runtime records. A report can therefore be compared against the exact evaluator
contract that produced or interpreted its metrics. This metadata does not upgrade old metric values
whose weights were never verified at execution time.
