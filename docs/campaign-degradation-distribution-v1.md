# Campaign · degradation distribution v1

Versioned **composed** degradation distribution for S7. Complements the scale × JPEG matrix; it does not replace FUNSD/XFUND or the frozen holdout.

## Spec

| Field | Value |
|-------|--------|
| YAML | `src/raster_upscale/corpus/builtin/degradation-distribution-v1.yaml` |
| Schema | `schemas/degradation-distribution-spec-v1.schema.json` |
| Seed | `20260813` (frozen) |
| `created_at` | `2026-08-13T00:00:00+00:00` (frozen; not `now()`) |
| Axes | scale `{2,4}` × severity `{mild,moderate,severe}` × 8 smoke families |
| Medoids | 1 nearest-to-centroid source per family |
| Cases | **48** (`{source}-s{scale}-sev{severity}-m{n}`) |
| Holdout | reserved empty, `final-test-only`, never consumed |

Chains sample blur (Gaussian / anisotropic), noise (Gaussian / Poisson), compression (JPEG 20–90 / double JPEG), and resample (`bicubic` / `bilinear` / `box` ↓, optional resize cycle). Template order is sampled from a fixed list. Same spec + seed ⇒ same file hashes.

Real scanned corpora stay separate: `scanned-forms-v1` (FUNSD), `scanned-forms-fr-v1` (XFUND).

## Generator

```bash
raster-upscale corpus generate-degradation-distribution --overwrite
raster-upscale corpus validate corpus/degradation-distribution-v1/corpus.json
```

Sidecars next to `corpus.json`: `distribution-spec.yaml`, `holdout.json` (`consumed: false`).

Generated pixels live under `/corpus/` (gitignored). Do not commit them.

## Campaign manifest

`campaigns/degradation-distribution-v1.yaml`

| Benchmark | Model | Output root |
|-----------|-------|-------------|
| `lanczos` | lanczos | `benchmarks/lanczos-degradation-distribution/` |
| `seedvr2-q8` | mflux-seedvr2-3b q8 | `benchmarks/mflux-seedvr2-degradation-distribution-q8/` |

SeedVR2 is listed for the Mac lane. It is not required to land the spec. Do not rent a GPU.

```bash
raster-upscale campaign validate campaigns/degradation-distribution-v1.yaml
raster-upscale campaign run campaigns/degradation-distribution-v1.yaml --only lanczos --skip-judges
```

## Executed (this machine)

| Engine | Session | Status |
|--------|---------|--------|
| Lanczos | `benchmarks/lanczos-degradation-distribution/20260813T182552Z_lanczos_b35f0930` | **48/48** |
| SeedVR2 q8 | — | listed, not executed |

Judges (once a SeedVR2 session exists): LPIPS, redgradation, OCR, face-artifact, scoreboard, `matrix_slice` (scale × severity × family + worst decile).

## Holdout

`holdout.usage` is `final-test-only`. v1 lists no sources. The generator refuses any source id that appears on that list. Do not tune the distribution, a scorer, or a ranking on holdout captures.

## Reading

Report strata separately. Do not average mild and severe, or text and portrait, into one product score. Worst decile is the worst 10% of paired cases (at least one) per stratum.
