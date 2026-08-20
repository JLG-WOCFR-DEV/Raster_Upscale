## 1. Product purpose

Raster Upscale lets an operator inspect locally produced upscaling evidence and understand exactly what a run proves without sending images or metadata to a remote service.

## 2. Primary user

A technically confident Mac user reviewing repeated image-upscaling sessions on an Apple Silicon desktop, usually for several minutes at a time with keyboard and pointer.

## 3. Principles

1. **Proof before polish.** Recorded status, provenance and raw axes outrank visual summaries or recommendations.
2. **Local means legible.** The interface must make offline operation and the selected filesystem boundary obvious.
3. **Reveal detail in place.** Keep the evidence list dense, then expose raw metrics and artifacts without sending the user through modal stacks.
4. **Platform differences stay visible.** CUDA and MLX outputs may share a quality view, but hardware timing and memory remain separate host facts.
5. **Restraint earns trust.** Color communicates selection and state; it never decorates uncertain science.

## 4. Success metric for the surface

Within 30 seconds, the user can choose a local evidence root, identify a failed or incomplete record, and inspect its recorded metrics or artifacts without modifying the source directory.

## 5. Out of scope

- Does not execute, cancel, resume or retry a job.
- Does not install models or accept licences.
- Does not recommend an engine or collapse evidence into a global score.
- Does not compare RTX and Mac performance.
- Does not use network services or telemetry.

## 6. Learned constraints

- **2026-08-20** — Never imply that an RTX 4080 workload can be replayed fairly on macOS. *Why:* CUDA and MLX are different host lanes; only locked-corpus output quality can be compared across them.
- **2026-08-20** — GitHub jobs are not part of the product workflow. *Why:* validation and release must remain fully local.
