## 1. Product purpose

Raster Upscale lets a Mac user turn a local image into a larger image through a direct drag-and-drop workflow, then inspect the locally recorded evidence without sending images or metadata to a remote service.

## 2. Primary user

A Mac user who wants a dependable upscale without learning the CLI, while retaining the evidence and reproducibility controls expected by a technically confident operator.

## 3. Principles

1. **Direct manipulation first.** Dropping an image must immediately turn the empty surface into a prepared upscale, without navigation or hidden setup.
2. **Local means legible.** The interface must make offline operation, the destination and the active local runtime obvious.
3. **Content before machinery.** The first workflow exposes an explicit content profile, scale and destination; the exact engine remains visible in progressive disclosure and recorded in the result.
4. **Proof remains available.** Recorded status, provenance and raw axes stay inspectable after the practical workflow.
5. **Platform differences stay visible.** CUDA and MLX outputs may share a quality view, but hardware timing and memory remain separate host facts.
6. **Restraint earns trust.** Color communicates selection and state; it never decorates uncertain science.

## 4. Success metric for the surface

Within 30 seconds, the user can drop or choose an image, select 2× or 4×, choose a local destination, produce an upscaled file and compare the input/output previews without using the terminal.

## 5. Out of scope

- Does not download models implicitly or accept a licence without explicit local confirmation.
- Does not recommend an engine or collapse evidence into a global score.
- Does not compare RTX and Mac performance.
- Does not use network services or telemetry.
- Does not silently substitute Lanczos when an experimental Photo engine is unavailable.

## 6. Learned constraints

- **2026-08-20** — Never imply that an RTX 4080 workload can be replayed fairly on macOS. *Why:* CUDA and MLX are different host lanes; only locked-corpus output quality can be compared across them.
- **2026-08-20** — GitHub jobs are not part of the product workflow. *Why:* validation and release must remain fully local.
- **2026-08-29** — Upscale is the default surface; evidence inspection is a secondary workspace. *Why:* the product must complete the user’s image-to-image task before exposing operational records.
- **2026-08-29** — Content profiles are explicit recipes, not recommendations. *Why:* `Fidèle` and `Texte / illustration` resolve to the deterministic Lanczos lane, while `Photo` is available only when the verified experimental MLX lane is actually present; no profile may hide a fallback.
- **2026-08-29** — Memory preflight states a measurable floor, never a guessed engine peak. *Why:* macOS unified memory, MLX model residency and Metal caches cannot be equated with NVIDIA VRAM; the UI may compare three RGBA surfaces with the current Mac capacity while naming everything excluded.
- **2026-08-30** — Use « file d’attente » in all French-facing copy, never « queue ». *Why:* « file d’attente » is the neutral and idiomatic French term, while « queue » carries unwanted connotations.
- **2026-08-30** — Every image comparator must expose direct drag-to-pan and Photoshop-style `Space + drag`, with a visible hint. *Why:* zoom without a discoverable spatial navigation gesture makes close inspection feel incomplete.
- **2026-08-30** — Batch intake is capped at 200 images and four concurrent local inspections. *Why:* large drops must remain deterministic and responsive; valid images stay available when individual files fail, with exact per-file feedback and targeted retry.
