# Upscale Lab 0.5.0

Version 0.5 closes the handoff gap between benchmark execution and evidence review.

## Blind human evaluation

- deterministic A/B schedules from two or more completed benchmark sessions;
- strict common-corpus, source-hash and geometry validation;
- full-image and post-inference ROI comparisons;
- separate fidelity, perceived-detail, artifact and overall-preference questions;
- candidate-side randomization with a recorded seed;
- model/session identities removed from the evaluator HTML;
- separate `answer-key.json`;
- local browser persistence and JSON vote export;
- vote validation and aggregation by question, model variant and content family;
- descriptive HTML, JSON and CSV summaries.

## Portable evidence bundles

- benchmark-session audit before archival;
- artifact path-confinement and existence checks;
- recorded image-hash verification;
- ZIP member safety checks and duplicate-name rejection;
- per-file size, SHA-256 and role manifest;
- structured local-path redaction by default;
- explicit removal of common checkpoint formats;
- archive self-verification before publication;
- safe verified extraction.

## Hardware scripts

- RTX Real-PLKSR script now packages full-frame and tiled sessions and generates a blind comparison;
- MFLUX SeedVR2 script now emits a verified evidence bundle;
- new PiSA-SR CUDA smoke runner packages its result for transfer.

## Boundaries

0.5 still contains no claimed neural-quality result from the release environment. Real-PLKSR, PiSA-SR and SeedVR2 must be executed on the target RTX 4080 and Mac mini M4 machines. The A/B tools validate the protocol; they do not make a model superior by themselves.
