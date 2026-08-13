# Metric registry and benchmark profiles

Upscale Lab separates metric meaning from metric values. The versioned catalog in
`src/raster_upscale/metrics/builtin/registry-v1.yaml` declares every metric used by a benchmark
profile and is validated by the `MetricCatalog` schema. Its generated JSON Schema is
`schemas/metric-catalog-v1.schema.json`.

Metric semantics are paired with the separate, versioned evaluator manifests documented in
[evaluator-manifests.md](evaluator-manifests.md). The registry refuses to load if a metric or
protocol is missing, duplicated, or assigned to more than one evaluator. Profile metadata retains
the relevant manifests, resolved package versions, source hashes, and catalog hash.

## Metric definitions

Each definition records:

- a stable id, human label and unit;
- one axis: `fidelity`, `perception`, `task`, `risk` or `cost`;
- whether lower, higher or distance to an explicit target is better;
- applicable content domains;
- a calibration status and protocol id;
- display precision.

`uncalibrated` means that a diagnostic may be useful for inspection but cannot support a
pass/fail badge or product recommendation. `descriptive` means that the calculation has a stable
interpretation, not that it predicts human preference. `human-calibrated` is reserved for a
future metric whose operating point has been validated against the frozen multi-rater protocol.

Benchmark summaries list definitions for observed registered metrics and explicitly list unknown
numeric fields under `unregistered`. Unknown fields remain in the raw evidence; they are not
silently assigned a direction or axis.

## Named profiles

Profiles select one explicit primary metric, required coverage, strata and Pareto participation
for a specific use.
The built-in catalog currently contains profiles for the core benchmark, full-reference quality,
ROI quality, OCR consistency, annotation-ground-truth OCR, portrait identity, portrait artifacts,
source redgradation, and the research-only `ntire-2026-perceptual-partial-v1` profile
(LPIPS+DISTS only; omitted NTIRE terms are listed, never guessed).

Judge ids map to one profile. The scoreboard and degradation-matrix slicer resolve the primary
metric and its direction through this mapping. They fail closed for an unknown judge instead of
guessing from words such as `cosine`, `face` or `ocr`.

## Confidence intervals, strata and Pareto fronts

Rank JSON retains every raw row. For each label and configured stratum, the profile analysis adds
count, coverage, mean, median, extrema and a deterministic 95% percentile-bootstrap interval for
the mean. Intersections of multiple strata are also retained, for example
`family=document-text|scale=4|jpeg=30`.

These intervals describe variation among recorded cases. They do not model evaluator variation,
paired campaign design or generalization to an unseen population, and therefore do not authorize
a commercial claim.

The Pareto view uses only metrics with complete comparable coverage across eligible labels. A
configuration is dominated when another is at least as good on every active metric and strictly
better on one. The output records active and inactive metrics, excluded labels and every
`dominated_by` relation. It never invents weights or a global winner.

## Composite rule

A composite is legal only inside a named profile. Its input metrics, scaling, clamps and weights
must be declared, and weights must sum to one. The current `face_art_index` is owned by
`portrait-artifact-v1`; every run preserves the raw component, scale, clamped value, weight and
contribution alongside the result.

No default profile combines fidelity, perception, task, risk and cost into one score. Adding such
a profile would require an explicit product decision and validation of its operating domain.
