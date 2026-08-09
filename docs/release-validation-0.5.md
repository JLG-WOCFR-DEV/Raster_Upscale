# Release validation 0.5.0

> Historical local validation snapshot. It is not a current release attestation. New release
> records are generated from the exact wheel/sdist by the immutable workflow documented in
> [release-process.md](release-process.md).

## Environment

```text
Platform: Linux x86-64
Python: 3.13.5
CUDA: unavailable
Apple MLX hardware: unavailable
```

The release environment validates the benchmark core, transport, evaluation and archival paths. It cannot validate neural quality or target-hardware performance.

## Source-tree validation

```text
Automated tests: 39 passed
Measured coverage: 72%
Python compileall: passed
Built-in model manifests: 8 valid
```

New 0.5 tests cover:

- blind evaluation creation from common completed sessions;
- absence of model ids from the evaluator HTML;
- evaluator ZIP exclusion of `answer-key.json`;
- image-path, dimension and SHA-256 validation;
- exported vote-schema validation and summary generation;
- distinct labels for two configurations of the same model;
- session audit and recorded image-hash checks;
- structured path redaction;
- evidence-bundle creation, verification and extraction;
- rejection of a deliberately tampered archive.

All previous tests for corpus generation, benchmark runs, persistent workers, model sessions, checkpoint cache, tiling, seams, colour diagnostics, MFLUX bridge logic and reports continue to pass.

## Historical wheel validation

```text
Artifact: raster_upscale-0.5.0-py3-none-any.whl
Publication status: not published and no longer retained in this repository
```

The former local checksum has been retired: `dist/` is intentionally ignored and the
repository has no GitHub release containing that exact artifact. This section is therefore
a historical validation record, not a downloadable release attestation. A new checksum must
only be published together with its immutable artifact.

The wheel was installed into a separate target directory and executed from `/tmp`, outside the source tree.

Validated from the installed wheel:

- `raster-upscale version` returned `0.5.0`;
- all eight built-in manifests validated;
- an eight-case smoke corpus was generated;
- a two-case Lanczos benchmark completed with zero failures;
- a two-case persistent-worker benchmark completed with zero failures;
- a blind evaluation with eight full/ROI items was generated;
- `evaluation validate` passed;
- `evaluator-package.zip` excluded the answer key;
- two synthetic evaluator submissions were accepted and summarized;
- a 50-file session evidence bundle was created;
- structured local paths were redacted;
- the bundle verified and extracted safely;
- 12 generated HTML files exposed 196 local references with zero missing targets.

The machine-readable validation record is shipped separately as `release-validation.json` in the validation archive.

## Hardware scripts

Validated in this environment:

- Bash syntax for the MFLUX scripts;
- CLI commands referenced by the RTX, MFLUX and PiSA-SR runners;
- CPU-testable orchestration and packaging logic.

Not executed here:

- PowerShell scripts on Windows;
- Real-PLKSR on CUDA;
- PiSA-SR on CUDA;
- MFLUX SeedVR2 on Apple Silicon.

## Claims intentionally not made

This release contains no evidence that:

- Real-PLKSR is seamless on the target tiling settings;
- PiSA-SR works unchanged on the user's CUDA environment;
- SeedVR2 fits or performs acceptably on the 24 GB M4;
- one neural engine is preferable to another;
- Upscale Lab exceeds Topaz or another proprietary application.

Those claims require the target-machine sessions and verified evidence bundles described in `HANDOFF_GROK.md`.
