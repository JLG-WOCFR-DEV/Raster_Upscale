---
name: raster-upscale-protocol
description: >
  Enforce Upscale Lab's non-negotiable engineering protocol: measured quality first,
  isolated engines, licence/hash provenance, evidence bundles, and blind evaluation.
  Use when working on Upscale Lab (raster-upscale, super-resolution lab, benchmark runners,
  workers, PiSA, SeedVR2, Real-PLKSR, evidence bundles, A/B evaluation), the existing
  Tauri/React/Python macOS app, or when the user runs /raster-upscale-protocol.
---

# Upscale Lab protocol

You are working on **Upscale Lab**, a reproducible local laboratory for image super-resolution
and an existing macOS desktop alpha. It is not a Topaz clone.

## Order of truth (never invert)

```text
measured quality
→ engine selection
→ hardware port / optimisation
→ hybridisation and safeguards
→ product UI
```

Hard rules:

- The macOS Tauri/React/Python shell already exists. Maintain it; do not rebuild it and do
  not treat “no desktop until rankings” as an active prohibition.
- CUDA ranking and Mac packaging are distinct hosts. Do not delay Mac app work until a
  CUDA bakeoff, and do not treat a Mac duration as a CUDA result.
- No multi-model MLX/Core ML ports before CUDA selection of *new* winners.
- No best-of-n until a scorer is proven not to reward seductive hallucination.
- No new model only because it is new or popular.
- Never claim “better than Topaz” without a named protocol, locked corpus, and stable human preference.
- Licences of code, checkpoints, base models, and external assets are **separate**. Never infer one from another.

Active execution order: [ROADMAP.md](../../../ROADMAP.md) (single active plan since
16 October 2026). Constraints and hand-off format: [HANDOFF_GROK.md](../../../HANDOFF_GROK.md).
Documentation index: [docs/INDEX.md](../../../docs/INDEX.md).

## What the lab answers

1. Which engine is most faithful to the source?
2. Which produces the best perceived detail?
3. What artifacts / hallucinations does it introduce?
4. What hardware, time, and legal cost does it impose?

Positioning line:

> Local, reproducible, controllable upscaling — fidelity measurement, reconstructed vs plausible information, offline execution.

## Architecture boundaries

| Layer | Owns |
|-------|------|
| Core | corpus, manifests, geometry, run/session records, metrics, reports, cache, bundles, evaluation |
| Adapter | availability → load → infer → unload only |
| External worker | isolated Python env; protocol v1 one-shot or v2 persistent JSON-lines |
| Desktop | Tauri/React UI and Rust bridge over the same core contracts |

Do **not** merge PiSA, MFLUX, and core dependencies into one environment.

Key entry points:

- `src/raster_upscale/runs/orchestrator.py` — single run
- `src/raster_upscale/benchmark/runner.py` — session + model reuse
- `src/raster_upscale/adapters/external.py` — worker transport
- `src/raster_upscale/evaluation/builder.py` — blind A/B
- `src/raster_upscale/bundles/archive.py` — evidence ZIP
- `app/` — existing macOS shell; `app/src-tauri/src/upscale.rs` — desktop bridge

## Reproducibility checklist (every neural claim)

Before treating a result as comparable evidence:

1. Same corpus id + `corpus.json` SHA-256
2. Same case ids (or declared subset) and target geometry
3. Resolved parameters recorded in `session.json` / `run.json`
4. Checkpoint or worker asset hash recorded (or explicit exception documented)
5. Environment packages + device recorded via `doctor` / run env
6. Session audited: `raster-upscale bundle audit <session>`
7. Weight-free evidence ZIP verified: `raster-upscale bundle verify <zip>`
8. Human preference only through blind evaluation (answer key unopened)

## Blind evaluation rules

- Compare **completed sessions**, never call models from the evaluator.
- Keep `answer-key.json` out of `evaluator-package.zip`.
- Questions stay separate: fidelity, detail, artifacts, overall preference — no single automatic product score.
- Inspect full-frame vs tiled seams **before** opening the answer key when that is the study.

## Security / robustness defaults

- Confine corpus paths under the corpus root.
- Confine worker output paths under the run directory.
- Managed downloads: HTTPS, licence acceptance, mid-stream size cap, SHA-256.
- Evidence ZIP: path safety, size limits, per-file SHA-256, structured path redaction.
- Workers are trusted local code, not an OS sandbox.

## Allowed work by phase

| Phase | Do | Do not |
|-------|----|--------|
| Hardening | schemas, tests, path safety, cache locks, zip limits | new engines |
| Hardware smokes | Real-PLKSR RTX, SeedVR2 Mac, PiSA CUDA; evidence ZIPs | OSEDiff “for curiosity”; treat smokes as product rankings |
| Metrics | calibrate seams on real tiles; LPIPS after real outputs exist | claim calibrated pass/fail without human check |
| Product shell | maintain and qualify the existing Mac app on admitted paths | rebuild the app; invent engines or an Advisor without proofs |

Historical note: earlier instructions forbade Tauri/React and required CUDA ranking before any Mac UI. Those sequencing locks are **obsolete**. They remain in archived handoffs as history. Engine-admission smokes in `references/hardware-smokes.md` stay the scientific order for *new* engines, not a ban on the desktop already shipped.

## Hardware smoke sequence (canonical, engine admission)

See `references/hardware-smokes.md` in this skill.

1. RTX: `scripts/rtx/realplksr-smoke.ps1` → two bundles + full-vs-tiled blind eval
2. Mac: `scripts/mflux/run-smoke.sh` → SeedVR2 bundle
3. RTX: PiSA after licence/path resolution → bundle
4. Cross-engine blind A/B on **common successful cases only**
5. Fix target failures before adding engines

This sequence does not postpone maintenance of the existing Mac app.

## Response style for agents

- Prefer measured claims; say “not validated on this machine” when true.
- Prefer fixing protocol bugs over adding models.
- When asked for features, map them to ROADMAP.md and its R16 sub-lots, model/effort assignments, and dependencies; refuse silent reordering.
- Keep STATUS.md / ROADMAP honesty: no fabricated neural quality.
- Do not edit the generated STATUS block by hand; change `docs/roadmap-state.yaml` then regenerate.

## Quick commands

```bash
raster-upscale version
raster-upscale doctor --json
raster-upscale models list
raster-upscale corpus generate-smoke --output corpus/smoke-v0.2
raster-upscale benchmark run --corpus corpus/smoke-v0.2/corpus.json --model lanczos --device cpu --dtype uint8
raster-upscale bundle audit benchmarks/.../SESSION
raster-upscale evaluation create --session A --session B --output evaluations/...
```
