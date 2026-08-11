# Ranking contract

The automatic ranking scripts remain thin command-line wrappers over
`raster_upscale.metrics.ranking`. This keeps their existing report formats while giving all seven
judges the same evidence and aggregation rules.

## Sources of truth

- `session.json` is a typed, backward-compatible index. Ranking needs only its session id, model
  id, parameters and case results; newer provenance fields may be present but are not copied into
  scores. Known historical versions and versionless legacy indexes are accepted; unknown future
  schema versions are rejected.
- `run.json` is the canonical source of metrics, artifacts and benchmark context. A successful
  session result must name a successful run with the same run id, model id, case id and family.
- Run directories and declared artifact paths must resolve inside the session and run directories.
  A disagreement or path escape aborts the ranking instead of silently mixing evidence.

## Missing data and pairwise comparisons

No metric is imputed. A missing value is excluded from the mean for that metric. Rankers that
require a primary metric exclude rows without it from their ranking; other recorded metrics remain
available in per-case output.

Pairwise wins use only identities shared by both labels and containing the selected metric. The
identity is declared by the wrapper: for example `(case_id)` for full-frame LPIPS,
`(case_id, view)` for OCR, or `(case_id, roi_id)` for ROI metrics. A tie is an exact equality of the
stored numeric values. The report records `n = a_wins + b_wins + ties` so missing overlap is visible.

## Compatibility and publication

OCR, annotation OCR, face, face-artifact, redgradation, ROI and LPIPS keep their existing script
names, CLI arguments and JSON report schema version. Golden fixtures exercise all seven aggregate
contracts. JSON, CSV and Markdown outputs are written through the durable atomic storage helper,
so an interrupted judge cannot expose a partially written report.
