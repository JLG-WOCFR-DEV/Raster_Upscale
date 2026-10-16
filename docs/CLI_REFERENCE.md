# CLI reference

This file is generated from the Typer command tree. Do not edit it manually; run
`python scripts/generate_cli_reference.py` after changing the public CLI.

## Command index

| Command | Description |
| --- | --- |
| `raster-upscale version` | Print the Raster_Upscale version. |
| `raster-upscale doctor` | Inspect the local Python, accelerators, and automatic-judge readiness. |
| `raster-upscale run` | Execute one reproducible model run. |
| `raster-upscale import-session` | Import a folder of commercial upscaler outputs as one benchmark session. |
| `raster-upscale import-challenge` | Validate and import a complete commercial challenge with a replay receipt. |
| `raster-upscale import-result` | Import an output created by Topaz or another external application. |
| `raster-upscale report` | Regenerate the standalone report for an existing successful run. |
| `raster-upscale models` | — |
| `raster-upscale models list` | List built-in model slots, runtime availability, and managed assets. |
| `raster-upscale models backends` | Probe declared inference backends without treating availability as qualification. |
| `raster-upscale models admission` | Evaluate evidence required before a model may enter product review. |
| `raster-upscale models validate` | Validate every built-in model manifest. |
| `raster-upscale models show` | Print a model manifest as JSON. |
| `raster-upscale models fetch` | Download one pinned checkpoint and verify its SHA-256 before installation. |
| `raster-upscale models fetch-asset` | Download one pinned multi-asset file and verify it before publication. |
| `raster-upscale models install` | Install a local checkpoint only after size and SHA-256 verification. |
| `raster-upscale models install-asset` | Install one declared multi-asset file after integrity verification. |
| `raster-upscale models verify` | Verify the installed checkpoint size and SHA-256. |
| `raster-upscale models path` | Print the verified path of an installed managed checkpoint. |
| `raster-upscale models remove` | Delete a managed checkpoint and its local receipt. |
| `raster-upscale audition` | — |
| `raster-upscale audition run` | Compare 2–4 distinct local treatments on one bounded image region. |
| `raster-upscale corpus` | — |
| `raster-upscale corpus generate-smoke` | Generate the deterministic synthetic smoke corpus. |
| `raster-upscale corpus import-funsd` | Import FUNSD scanned forms into a lab corpus (research / non-commercial). |
| `raster-upscale corpus import-xfund-fr` | Import XFUND French validation forms into a lab corpus (research). |
| `raster-upscale corpus generate-degradation-matrix` | Generate a controlled scale × JPEG degradation matrix corpus. |
| `raster-upscale corpus generate-degradation-distribution` | Generate the versioned composed degradation-distribution corpus. |
| `raster-upscale corpus validate` | Validate corpus schema, file hashes, dimensions and ROIs. |
| `raster-upscale benchmark` | — |
| `raster-upscale benchmark run` | Run one model over a validated corpus and create an aggregate report. |
| `raster-upscale benchmark measure` | Time first/warmup/measured inferences. Does not publish a quality floor or Pareto. |
| `raster-upscale batch` | — |
| `raster-upscale batch inventory` | List supported images in a folder without hashing, planning, or execution. |
| `raster-upscale batch item-ids` | Assign canonical batch item ids without planning or hashing sources. |
| `raster-upscale batch run` | Upscale files, directories, or globs with one bounded model session. |
| `raster-upscale recipe` | — |
| `raster-upscale recipe export` | Export an explicit, unhashed-by-path processing recipe. |
| `raster-upscale recipe validate` | Validate the recipe schema, digest, model manifest, domain and parameters. |
| `raster-upscale evaluation` | — |
| `raster-upscale evaluation preregister` | Freeze an exploratory voting protocol locally before collecting blind submissions. |
| `raster-upscale evaluation create` | Create a portable, deterministic blind A/B evaluation from benchmark sessions. |
| `raster-upscale evaluation validate` | Validate evaluation schemas, candidate mappings, images, hashes, and dimensions. |
| `raster-upscale evaluation summarize` | Reveal the answer key and aggregate exported blind-evaluation votes. |
| `raster-upscale bundle` | — |
| `raster-upscale bundle audit` | Audit one benchmark session before transfer or archival. |
| `raster-upscale bundle create` | Create a portable benchmark evidence ZIP without model weights. |
| `raster-upscale bundle verify` | Verify archive safety, schema, declared members, sizes, and SHA-256 hashes. |
| `raster-upscale bundle verify-transfer` | Verify a blind RTX transfer pack on macOS and retain a receipt. |
| `raster-upscale bundle extract` | Verify and safely extract a benchmark evidence bundle. |
| `raster-upscale session` | — |
| `raster-upscale session workspace` | Create a portable, static workspace for two to four benchmark sessions. |
| `raster-upscale session inspect` | Debug a benchmark session: health, artifacts, metric coverage, suggestions. |
| `raster-upscale session compare` | Diff quality metrics on shared cases between two sessions (debug A/B). |
| `raster-upscale campaign` | — |
| `raster-upscale campaign validate` | Validate a campaign YAML/JSON manifest and corpus path. |
| `raster-upscale campaign run` | Run campaign benchmarks (and judges unless --skip-judges). |
| `raster-upscale campaign judge` | Run automatic judges on latest sessions for a campaign. |
| `raster-upscale judge` | — |
| `raster-upscale judge evaluators` | List versioned evaluator protocols, pins, and qualification status. |
| `raster-upscale judge run` | Unified automatic judge runner over completed sessions. |
| `raster-upscale export` | — |
| `raster-upscale export native16` | Experimentally convert/resample native16 pixels without an AI engine. |
| `raster-upscale export deliveries` | Export 1–8 deliveries from a verified run master, without inference. |
| `raster-upscale export inspect-deliveries` | Inspect a delivery journal and verify completed files and source snapshots. |
| `raster-upscale export commercial-challenge` | Export corpus inputs for Topaz/Adobe/Upscayl; re-import with import-session. |
| `raster-upscale export nvidia` | Build a portable NVIDIA RTX pack (RUN_ME.ps1 + START.html button). |
| `raster-upscale export rtx-transfer` | Build the Mac-bound RTX evidence pack. No answer key, no winner. |
| `raster-upscale runtime` | — |
| `raster-upscale runtime seedvr2` | — |
| `raster-upscale runtime seedvr2 plan` | Présenter tailles et notices sans installer ni accepter les licences. |
| `raster-upscale runtime seedvr2 prepare` | Télécharger et vérifier les archives, sans exécuter le nouveau Python. |
| `raster-upscale runtime seedvr2 install` | Installer hors ligne après l’acceptation explicite des notices présentées. |
| `raster-upscale runtime seedvr2 status` | Vérifier le reçu du runtime géré indépendamment des poids. |
| `raster-upscale runtime seedvr2 remove` | Retirer uniquement les instances gérées ; conserver les poids séparés. |

## `raster-upscale version`

Print the Raster_Upscale version.

Usage: `raster-upscale version [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |

## `raster-upscale doctor`

Inspect the local Python, accelerators, and automatic-judge readiness.

Usage: `raster-upscale doctor [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--json` | boolean | default: `false` | Emit machine-readable JSON. |
| `--require-cuda` | boolean | default: `false` | Exit with code 2 when PyTorch cannot use CUDA. |

## `raster-upscale run`

Execute one reproducible model run.

Usage: `raster-upscale run [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--model, -m` | str | required | Model manifest id. |
| `--input, -i` | file | required | — |
| `--output-root, -o` | path | default: `runs` | — |
| `--scale` | float range (>= 0.01) | optional | — |
| `--target-width` | int range (>= 1) | optional | — |
| `--target-height` | int range (>= 1) | optional | — |
| `--reference` | file | optional | Optional target-resolution ground truth image. |
| `--device` | str | default: `auto` | — |
| `--dtype` | str | default: `auto` | — |
| `--seed` | int | default: `42` | — |
| `--model-path` | file | optional | — |
| `--param` | str, repeatable | optional | Repeatable model parameter in key=value form. JSON values are accepted. |
| `--report, --no-report` | boolean | default: `true` | — |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |
| `--dry-run` | boolean | default: `false` | Validate and hash without mutation. |
| `--progress` | choice: auto \| plain \| jsonl \| off | default: `auto` | Progress display: auto, plain, jsonl, or off. |

## `raster-upscale import-session`

Import a folder of commercial upscaler outputs as one benchmark session.

Usage: `raster-upscale import-session [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--corpus` | file | required | Corpus manifest used to produce the external outputs |
| `--results` | directory | required | Directory of upscaled images named {case_id}.png |
| `--label` | str | required | e.g. 'Topaz Photo AI · Standard' |
| `--output-root, -o` | path | default: `benchmarks/external-imports` | — |
| `--application` | str | optional | — |
| `--application-version` | str | optional | — |
| `--model-name` | str | optional | — |
| `--case` | str, repeatable | optional | Restrict to case ids |
| `--require-all` | boolean | default: `false` | Fail if any case is missing an output |
| `--param` | str, repeatable | optional | — |

## `raster-upscale import-challenge`

Validate and import a complete commercial challenge with a replay receipt.

Usage: `raster-upscale import-challenge [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--challenge` | directory | required | Commercial challenge directory containing challenge.json and outputs/ |
| `--application` | str | required | — |
| `--application-version` | str | required | — |
| `--model-name` | str | required | — |
| `--preset` | str | required | — |
| `--execution-mode` | str | required | Where inference ran: local or cloud |
| `--output-color-space` | str | required | Declared output color space, e.g. sRGB IEC61966-2.1 |
| `--output-root, -o` | path | default: `benchmarks/external-imports` | — |
| `--param` | str, repeatable | optional | — |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |

## `raster-upscale import-result`

Import an output created by Topaz or another external application.

Usage: `raster-upscale import-result [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--input, -i` | file | required | — |
| `--result` | file | required | — |
| `--label` | str | required | Display label for the external result. |
| `--output-root, -o` | path | default: `runs` | — |
| `--reference` | file | optional | — |
| `--application` | str | optional | — |
| `--application-version` | str | optional | — |
| `--model-name` | str | optional | — |
| `--param` | str, repeatable | optional | — |

## `raster-upscale report`

Regenerate the standalone report for an existing successful run.

Usage: `raster-upscale report RUN_DIRECTORY`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `run_directory` | directory | required | — |

## `raster-upscale models`

No description.

Usage: `raster-upscale models COMMAND`

Subcommands: `list`, `backends`, `admission`, `validate`, `show`, `fetch`, `fetch-asset`, `install`, `install-asset`, `verify`, `path`, `remove`

## `raster-upscale models list`

List built-in model slots, runtime availability, and managed assets.

Usage: `raster-upscale models list [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--cache-dir` | path | optional | — |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |

## `raster-upscale models backends`

Probe declared inference backends without treating availability as qualification.

Usage: `raster-upscale models backends [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |

## `raster-upscale models admission`

Evaluate evidence required before a model may enter product review.

Usage: `raster-upscale models admission [OPTIONS] MODEL_ID`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `model_id` | str | required | Built-in manifest model id. |
| `--assessment` | file | required | Strict YAML/JSON admission assessment. |
| `--output` | path | optional | Optional JSON report path. |
| `--overwrite` | boolean | default: `false` | — |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |

## `raster-upscale models validate`

Validate every built-in model manifest.

Usage: `raster-upscale models validate`

## `raster-upscale models show`

Print a model manifest as JSON.

Usage: `raster-upscale models show [OPTIONS] MODEL_ID`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `model_id` | str | required | Manifest model id. |
| `--cache-dir` | path | optional | — |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |

## `raster-upscale models fetch`

Download one pinned checkpoint and verify its SHA-256 before installation.

Usage: `raster-upscale models fetch [OPTIONS] MODEL_ID`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `model_id` | str | required | Manifest model id. |
| `--accept-license` | str | optional | Exact checkpoint licence identifier from the manifest. |
| `--cache-dir` | path | optional | — |
| `--force` | boolean | default: `false` | — |
| `--resume, --restart` | boolean | default: `true` | Resume a matching partial download or restart it from byte zero. |

## `raster-upscale models fetch-asset`

Download one pinned multi-asset file and verify it before publication.

Usage: `raster-upscale models fetch-asset [OPTIONS] MODEL_ID ASSET_ID`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `model_id` | str | required | Manifest model id. |
| `asset_id` | str | required | Declared model asset id. |
| `--accept-license` | str | optional | Exact asset licence identifier from the manifest. |
| `--cache-dir` | path | optional | — |
| `--force` | boolean | default: `false` | — |
| `--resume, --restart` | boolean | default: `true` | Resume a matching partial download or restart it from byte zero. |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |
| `--progress` | choice: auto \| plain \| jsonl \| off | default: `auto` | Progress output: auto, plain, jsonl, or off. |

## `raster-upscale models install`

Install a local checkpoint only after size and SHA-256 verification.

Usage: `raster-upscale models install [OPTIONS] MODEL_ID`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `model_id` | str | required | Manifest model id. |
| `--file` | file | required | Checkpoint already downloaded by the user. |
| `--accept-license` | str | optional | — |
| `--cache-dir` | path | optional | — |
| `--force` | boolean | default: `false` | — |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |

## `raster-upscale models install-asset`

Install one declared multi-asset file after integrity verification.

Usage: `raster-upscale models install-asset [OPTIONS] MODEL_ID ASSET_ID`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `model_id` | str | required | Manifest model id. |
| `asset_id` | str | required | Declared model asset id. |
| `--file` | file | required | — |
| `--accept-license` | str | optional | — |
| `--cache-dir` | path | optional | — |
| `--force` | boolean | default: `false` | — |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |

## `raster-upscale models verify`

Verify the installed checkpoint size and SHA-256.

Usage: `raster-upscale models verify [OPTIONS] MODEL_ID`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `model_id` | str | required | Manifest model id. |
| `--cache-dir` | path | optional | — |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |

## `raster-upscale models path`

Print the verified path of an installed managed checkpoint.

Usage: `raster-upscale models path [OPTIONS] MODEL_ID`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `model_id` | str | required | Manifest model id. |
| `--cache-dir` | path | optional | — |

## `raster-upscale models remove`

Delete a managed checkpoint and its local receipt.

Usage: `raster-upscale models remove [OPTIONS] MODEL_ID`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `model_id` | str | required | Manifest model id. |
| `--cache-dir` | path | optional | — |
| `--yes` | boolean | default: `false` | Confirm checkpoint deletion. |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |

## `raster-upscale audition`

No description.

Usage: `raster-upscale audition COMMAND`

Subcommands: `run`

## `raster-upscale audition run`

Compare 2–4 distinct local treatments on one bounded image region.

Usage: `raster-upscale audition run [OPTIONS] INPUT_PATH`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `input_path` | file | required | Source image used for every candidate. |
| `--cache-root` | path | required | Private local cache for crops, candidate outputs, and evidence. |
| `--scale` | int | required | Output scale: 2 or 4. |
| `--roi` | str | required | Source-pixel comparison region, with edges between 32 and 1024 px. |
| `--candidate` | str, repeatable | required | Repeat 2–4 times with one AuditionExecutionCandidate JSON object. |
| `--context-pixels` | int range (>= 16, <= 128) | optional | Source pixels rendered around the selected region. |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |
| `--progress` | choice: auto \| plain \| jsonl \| off | default: `auto` | Progress display: auto, plain, jsonl, or off. |

## `raster-upscale corpus`

No description.

Usage: `raster-upscale corpus COMMAND`

Subcommands: `generate-smoke`, `import-funsd`, `import-xfund-fr`, `generate-degradation-matrix`, `generate-degradation-distribution`, `validate`

## `raster-upscale corpus generate-smoke`

Generate the deterministic synthetic smoke corpus.

Usage: `raster-upscale corpus generate-smoke [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--output, -o` | path | default: `corpus/smoke-v0.2` | — |
| `--seed` | int | default: `20260802` | — |
| `--cases-per-family` | int range (>= 1) | default: `4` | — |
| `--technical, --no-technical` | boolean | default: `true` | — |
| `--overwrite` | boolean | default: `false` | — |
| `--on-conflict` | choice: fail \| skip \| rename \| overwrite | default: `fail` | — |

## `raster-upscale corpus import-funsd`

Import FUNSD scanned forms into a lab corpus (research / non-commercial).

Usage: `raster-upscale corpus import-funsd [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--output, -o` | path | default: `corpus/scanned-forms-v1` | — |
| `--cache` | path | default: `.cache/external-datasets` | FUNSD zip / extract cache |
| `--funsd-root` | path | optional | Existing FUNSD extract (skip download) |
| `--limit` | int range (>= 1) | default: `12` | Number of FUNSD pages |
| `--scale` | int, repeatable | optional | Repeatable; default 2 4 |
| `--jpeg` | int, repeatable | optional | Repeatable; default 50 |
| `--seed` | int | default: `20260805` | — |
| `--overwrite` | boolean | default: `false` | — |
| `--on-conflict` | choice: fail \| skip \| rename \| overwrite | default: `fail` | — |
| `--download, --no-download` | boolean | default: `true` | — |

## `raster-upscale corpus import-xfund-fr`

Import XFUND French validation forms into a lab corpus (research).

Usage: `raster-upscale corpus import-xfund-fr [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--output, -o` | path | default: `corpus/scanned-forms-fr-v1` | — |
| `--images-dir` | path | default: `.cache/external-datasets/xfund-fr/val` | Directory of fr_val_*.jpg |
| `--annotations` | path | default: `.cache/external-datasets/xfund-fr.val.json` | XFUND fr.val.json |
| `--limit` | int range (>= 1) | default: `8` | — |
| `--scale` | int, repeatable | optional | — |
| `--jpeg` | int, repeatable | optional | — |
| `--seed` | int | default: `20260805` | — |
| `--overwrite` | boolean | default: `false` | — |
| `--on-conflict` | choice: fail \| skip \| rename \| overwrite | default: `fail` | — |

## `raster-upscale corpus generate-degradation-matrix`

Generate a controlled scale × JPEG degradation matrix corpus.

Usage: `raster-upscale corpus generate-degradation-matrix [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--output, -o` | path | default: `corpus/degradation-matrix-v1` | — |
| `--source-corpus` | file | default: `corpus/smoke-v0.2/corpus.json` | — |
| `--case` | str, repeatable | optional | Source case id from the smoke corpus (repeatable). Default: 4 text + 2 portrait. |
| `--scale` | int, repeatable | optional | Downsample factor (repeatable). Default: 2 4. |
| `--jpeg` | int, repeatable | optional | JPEG quality (repeatable). Default: 30 50 70. |
| `--seed` | int | default: `20260804` | — |
| `--overwrite` | boolean | default: `false` | — |
| `--on-conflict` | choice: fail \| skip \| rename \| overwrite | default: `fail` | — |

## `raster-upscale corpus generate-degradation-distribution`

Generate the versioned composed degradation-distribution corpus.

Usage: `raster-upscale corpus generate-degradation-distribution [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--output, -o` | path | default: `corpus/degradation-distribution-v1` | — |
| `--spec` | file | default: `src/raster_upscale/corpus/builtin/degradation-distribution-v1.yaml` | Versioned distribution spec YAML. |
| `--source-corpus` | file | default: `corpus/smoke-v0.2/corpus.json` | — |
| `--seed` | int | optional | Override the spec seed. Omit to use the frozen spec seed. |
| `--overwrite` | boolean | default: `false` | — |
| `--on-conflict` | choice: fail \| skip \| rename \| overwrite | default: `fail` | — |

## `raster-upscale corpus validate`

Validate corpus schema, file hashes, dimensions and ROIs.

Usage: `raster-upscale corpus validate MANIFEST_PATH`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `manifest_path` | file | required | — |

## `raster-upscale benchmark`

No description.

Usage: `raster-upscale benchmark COMMAND`

Subcommands: `run`, `measure`

## `raster-upscale benchmark run`

Run one model over a validated corpus and create an aggregate report.

Usage: `raster-upscale benchmark run [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--corpus` | file | required | — |
| `--model, -m` | str | required | — |
| `--output-root, -o` | path | default: `benchmarks` | — |
| `--device` | str | default: `auto` | — |
| `--dtype` | str | default: `auto` | — |
| `--seed` | int | default: `42` | — |
| `--model-path` | file | optional | — |
| `--family` | str, repeatable | optional | Repeatable family filter. Defaults to every family. |
| `--case` | str, repeatable | optional | Repeatable exact corpus case id filter. |
| `--limit` | int range (>= 1) | optional | — |
| `--param` | str, repeatable | optional | — |
| `--continue-on-error, --fail-fast` | boolean | default: `true` | — |
| `--resume` | directory | optional | Resume this benchmark session after exact fingerprint verification. |
| `--rerun-failed` | boolean | default: `false` | On resume, run failed cases again instead of retaining their result. |
| `--retry` | int range (>= 0) | default: `0` | Retry failed benchmark cases up to N additional job attempts. |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |
| `--dry-run` | boolean | default: `false` | Validate and hash without mutation. |
| `--progress` | choice: auto \| plain \| jsonl \| off | default: `auto` | Progress display: auto, plain, jsonl, or off. |
| `--require-qualified` | boolean | default: `false` | Fail after model load unless resolved provenance is reproducibility-qualified. |

## `raster-upscale benchmark measure`

Time first/warmup/measured inferences. Does not publish a quality floor or Pareto.

Usage: `raster-upscale benchmark measure [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--corpus` | file | required | — |
| `--model, -m` | str | required | — |
| `--output-root, -o` | path | default: `benchmarks` | Dedicated root for repeated-measurement sessions. |
| `--device` | str | default: `auto` | — |
| `--dtype` | str | default: `auto` | — |
| `--seed` | int | default: `42` | — |
| `--model-path` | file | optional | — |
| `--case` | str, repeatable | optional | Repeatable exact corpus case id. Same cases for each lane. |
| `--param` | str, repeatable | optional | — |
| `--warmup` | int range (>= 0) | default: `2` | Warmup inferences discarded after the first timed sample. |
| `--repeats` | int range (>= 3) | default: `5` | Measured warm repetitions used for p50/p95. Minimum 3. |
| `--resume` | directory | optional | Resume this measurement session after exact identity verification. |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |

## `raster-upscale batch`

No description.

Usage: `raster-upscale batch COMMAND`

Subcommands: `inventory`, `item-ids`, `run`

## `raster-upscale batch inventory`

List supported images in a folder without hashing, planning, or execution.

Usage: `raster-upscale batch inventory [OPTIONS] SPECIFICATION`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `specification` | str | required | Image file or directory to list without hashing or executing. |
| `--recursive, --no-recursive` | boolean | default: `false` | Include images in subfolders. Default: the chosen folder only. |
| `--preserve-tree, --flatten` | boolean | default: `true` | Keep relative paths. Flattening can collide on equal names. |
| `--limit` | int range (>= 1) | default: `200` | Maximum accepted images. Extra matches are rejected, not scanned unboundedly. |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |

## `raster-upscale batch item-ids`

Assign canonical batch item ids without planning or hashing sources.

Usage: `raster-upscale batch item-ids [OPTIONS] PATHS`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `paths` | str | required | Source path strings. Files need not exist; identity is the path key. |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |

## `raster-upscale batch run`

Upscale files, directories, or globs with one bounded model session.

Usage: `raster-upscale batch run [OPTIONS] INPUT_SPECIFICATIONS`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `input_specifications` | str | required | Image files, directories, or glob patterns. |
| `--model, -m` | str | optional | Model manifest id. |
| `--intent` | choice: faithful \| restore \| creative-experimental | optional | faithful, restore, or creative-experimental. Default: restore. |
| `--domain` | choice: photo \| portrait \| document-text \| illustration-screen \| archive | optional | Explicit content domain. Default: photo. |
| `--recipe` | file | optional | Import an exact versioned processing recipe. |
| `--output-root` | path | default: `batch-runs` | Canonical evidence store containing batch.json and run records. |
| `--output-dir` | path | default: `outputs` | Explicit destination for derived delivery files. |
| `--scale` | float range (>= 0.01) | optional | — |
| `--width` | int range (>= 1) | optional | — |
| `--height` | int range (>= 1) | optional | — |
| `--long-edge` | int range (>= 1) | optional | — |
| `--megapixels` | float range (>= 1e-06) | optional | — |
| `--physical-width` | float range (>= 1e-06) | optional | — |
| `--physical-height` | float range (>= 1e-06) | optional | — |
| `--physical-unit` | choice: in \| cm \| mm | optional | Physical unit: in, cm, or mm. Default for physical sizing: cm. |
| `--ppi` | float range (>= 1e-06) | optional | — |
| `--restore-1x` | boolean | default: `false` | Run restoration at the source pixel dimensions without upscaling. |
| `--device` | str | default: `auto` | — |
| `--dtype` | str | default: `auto` | — |
| `--seed` | int | default: `42` | — |
| `--model-path` | file | optional | — |
| `--param` | str, repeatable | optional | — |
| `--item-param` | str, repeatable | optional | Per-item parameter overlay as item-000001:key=value. Repeatable. Does not change the batch plan hash; changing an item invalidates only that item. |
| `--item-geometry` | str, repeatable | optional | Per-item geometry overlay as item-000001:scale=4. Repeatable. Admits scale=2 or scale=4. Does not change the batch plan hash; changing an item invalidates only that item. |
| `--item-format` | str, repeatable | optional | Per-item delivery overlay as item-000001:format=jpeg. Repeatable. Admits png, jpeg, webp, or tiff. Optional quality=1-100 for jpeg/webp. Does not change the batch plan hash; changing an item invalidates only that item. |
| `--item-model` | str, repeatable | optional | Per-item model overlay as item-000001:model=lanczos. Repeatable. Loads a distinct session when the session key changes; one heavy session at a time. Does not change the batch plan hash; changing an item invalidates only that item. |
| `--item-order` | str, repeatable | optional | Execution order as item-000002,item-000001. Repeatable or comma-separated. Does not change item ids or the batch plan hash. Desktop sends the visual order. |
| `--item-contract` | file | optional | Private bounded JSON with item_order and overlay flags. Exclusive with repeated --item-* flags. Desktop uses this when argv would overflow. |
| `--preserve-tree, --flatten` | boolean | default: `false` | Preserve paths relative to each input directory or glob root. |
| `--name-suffix` | str | default: `-upscaled` | Suffix inserted before the delivery format extension. |
| `--name-template` | str | optional | Filename stem with {name}, {width}, {height}, {index}; overrides --name-suffix. Extension is automatic. |
| `--output-format` | choice: png \| jpeg \| webp \| tiff | default: `png` | Derived delivery format: png, jpeg, webp, or tiff. |
| `--quality` | int range (>= 1, <= 100) | optional | JPEG/WebP quality; defaults to 95 and is rejected for lossless formats. |
| `--bit-depth` | int | default: `8` | Delivery bit depth. 8-bit is the default. 16 is Lanczos PNG/TIFF from one 16-bit source. |
| `--on-conflict` | choice: fail \| skip \| rename \| overwrite | default: `fail` | Destination policy: fail, skip, rename, or overwrite. |
| `--continue-on-error, --fail-fast` | boolean | default: `true` | — |
| `--resume` | directory | optional | Resume a batch evidence directory after exact fingerprint verification. |
| `--rerun-failed` | boolean | default: `false` | — |
| `--rerun-item` | str, repeatable | optional | Retry only the named failed batch item id; repeat for multiple items. |
| `--retry` | int range (>= 0) | default: `0` | — |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |
| `--dry-run` | boolean | default: `false` | Resolve and hash without mutation. |
| `--expected-plan-hash` | str | optional | Require the exact SHA-256 from a previous dry-run before any execution mutation. |
| `--progress` | choice: auto \| plain \| jsonl \| off | default: `auto` | Progress display: auto, plain, jsonl, or off. |

## `raster-upscale recipe`

No description.

Usage: `raster-upscale recipe COMMAND`

Subcommands: `export`, `validate`

## `raster-upscale recipe export`

Export an explicit, unhashed-by-path processing recipe.

Usage: `raster-upscale recipe export [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--model, -m` | str | required | — |
| `--intent` | choice: faithful \| restore \| creative-experimental | default: `restore` | — |
| `--domain` | choice: photo \| portrait \| document-text \| illustration-screen \| archive | default: `photo` | — |
| `--param` | str, repeatable | optional | — |
| `--output, -o` | path | required | — |
| `--on-conflict` | choice: fail \| skip \| rename \| overwrite | default: `fail` | — |
| `--dry-run` | boolean | default: `false` | — |
| `--json` | boolean | default: `false` | — |

## `raster-upscale recipe validate`

Validate the recipe schema, digest, model manifest, domain and parameters.

Usage: `raster-upscale recipe validate [OPTIONS] RECIPE_PATH`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `recipe_path` | file | required | — |
| `--json` | boolean | default: `false` | — |

## `raster-upscale evaluation`

No description.

Usage: `raster-upscale evaluation COMMAND`

Subcommands: `preregister`, `create`, `validate`, `summarize`

## `raster-upscale evaluation preregister`

Freeze an exploratory voting protocol locally before collecting blind submissions.

Usage: `raster-upscale evaluation preregister [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--evaluation` | directory | required | — |
| `--output, -o` | path | required | New content-bound local protocol JSON; never overwritten. |
| `--evaluator` | str, repeatable | required | Repeat for at least three distinct evaluator pseudonyms. |
| `--recruitment` | str | required | Recruitment, independence and attention-check instructions. |
| `--display` | str | required | Display, zoom and viewing conditions supplied to every evaluator. |
| `--primary-question` | str | default: `fidelity` | — |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |

## `raster-upscale evaluation create`

Create a portable, deterministic blind A/B evaluation from benchmark sessions.

Usage: `raster-upscale evaluation create [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--session` | directory, repeatable | required | Repeat for each completed benchmark session to compare. |
| `--output, -o` | path | default: `evaluations/blind-ab` | — |
| `--seed` | int | default: `20260803` | — |
| `--locale` | str | default: `fr` | Viewer language: fr or en. |
| `--question` | str, repeatable | optional | Repeatable question id: fidelity, detail, artifacts, overall. |
| `--family` | str, repeatable | optional | — |
| `--case` | str, repeatable | optional | — |
| `--full, --no-full` | boolean | default: `true` | — |
| `--rois, --no-rois` | boolean | default: `true` | — |
| `--max-pairs-per-case` | int range (>= 1) | optional | — |
| `--overwrite` | boolean | default: `false` | — |
| `--on-conflict` | choice: fail \| skip \| rename \| overwrite | default: `fail` | — |

## `raster-upscale evaluation validate`

Validate evaluation schemas, candidate mappings, images, hashes, and dimensions.

Usage: `raster-upscale evaluation validate DIRECTORY`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `directory` | directory | required | — |

## `raster-upscale evaluation summarize`

Reveal the answer key and aggregate exported blind-evaluation votes.

Usage: `raster-upscale evaluation summarize [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--evaluation` | directory | required | — |
| `--votes` | file, repeatable | required | Repeat for every exported evaluator JSON file. |
| `--output, -o` | path | default: `evaluation-summary` | — |
| `--overwrite` | boolean | default: `false` | — |
| `--on-conflict` | choice: fail \| skip \| rename \| overwrite | default: `fail` | — |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |
| `--protocol` | file | optional | Require the frozen protocol, declared evaluators and unchanged evaluation artifacts. |

## `raster-upscale bundle`

No description.

Usage: `raster-upscale bundle COMMAND`

Subcommands: `audit`, `create`, `verify`, `verify-transfer`, `extract`

## `raster-upscale bundle audit`

Audit one benchmark session before transfer or archival.

Usage: `raster-upscale bundle audit [OPTIONS] SESSION`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `session` | directory | required | — |
| `--json` | boolean | default: `false` | — |

## `raster-upscale bundle create`

Create a portable benchmark evidence ZIP without model weights.

Usage: `raster-upscale bundle create [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--session` | directory | required | — |
| `--output, -o` | path | required | — |
| `--privacy` | choice: strict \| structured \| none | default: `structured` | Privacy profile: strict, structured, or none. |
| `--redact-paths, --keep-paths` | boolean | optional | — |
| `--allow-incomplete` | boolean | default: `false` | — |
| `--overwrite` | boolean | default: `false` | — |
| `--on-conflict` | choice: fail \| skip \| rename \| overwrite | default: `fail` | — |

## `raster-upscale bundle verify`

Verify archive safety, schema, declared members, sizes, and SHA-256 hashes.

Usage: `raster-upscale bundle verify BUNDLE`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `bundle` | file | required | — |

## `raster-upscale bundle verify-transfer`

Verify a blind RTX transfer pack on macOS and retain a receipt.

Usage: `raster-upscale bundle verify-transfer [OPTIONS] PACK`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `pack` | directory | required | — |
| `--receipt` | path | default: `evaluations/rtx-4080/transfer-verification.json` | Write the retained macOS verification receipt outside the transferred pack. |

## `raster-upscale bundle extract`

Verify and safely extract a benchmark evidence bundle.

Usage: `raster-upscale bundle extract [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--bundle` | file | required | — |
| `--output, -o` | path | required | — |
| `--overwrite` | boolean | default: `false` | — |
| `--on-conflict` | choice: fail \| skip \| rename \| overwrite | default: `fail` | — |

## `raster-upscale session`

No description.

Usage: `raster-upscale session COMMAND`

Subcommands: `workspace`, `inspect`, `compare`

## `raster-upscale session workspace`

Create a portable, static workspace for two to four benchmark sessions.

Usage: `raster-upscale session workspace [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--session` | directory, repeatable | required | Repeat for two to four completed benchmark sessions. |
| `--output, -o` | path | default: `comparison-workspace` | Portable workspace directory. |
| `--family` | str, repeatable | optional | Keep a family (repeatable). |
| `--case` | str, repeatable | optional | Keep an exact case id (repeatable). |
| `--dry-run` | boolean | default: `false` | Validate and print the plan without writing files. |
| `--overwrite` | boolean | default: `false` | Legacy overwrite alias. |
| `--on-conflict` | choice: fail \| skip \| rename \| overwrite | default: `fail` | Destination policy: fail, skip, rename, or overwrite. |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |

## `raster-upscale session inspect`

Debug a benchmark session: health, artifacts, metric coverage, suggestions.

Usage: `raster-upscale session inspect [OPTIONS] SESSION_DIRECTORY`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `session_directory` | directory | required | Benchmark session directory containing session.json |
| `--case` | str | optional | Restrict to one case_id |
| `--json` | boolean | default: `false` | Emit full JSON report |
| `--output, -o` | path | optional | Write JSON report to this path (in addition to stdout summary) |
| `--no-logs` | boolean | default: `false` | Skip worker stdout/stderr tails |

## `raster-upscale session compare`

Diff quality metrics on shared cases between two sessions (debug A/B).

Usage: `raster-upscale session compare [OPTIONS] LEFT RIGHT`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `left` | directory | required | — |
| `right` | directory | required | — |
| `--metric` | str, repeatable | optional | Quality metric key to diff (repeatable). Defaults to PSNR/SSIM/LPIPS/OCR/redgrad. |
| `--json` | boolean | default: `false` | Emit full JSON report |
| `--output, -o` | path | optional | Write JSON to path |

## `raster-upscale campaign`

No description.

Usage: `raster-upscale campaign COMMAND`

Subcommands: `validate`, `run`, `judge`

## `raster-upscale campaign validate`

Validate a campaign YAML/JSON manifest and corpus path.

Usage: `raster-upscale campaign validate CAMPAIGN`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `campaign` | file | required | — |

## `raster-upscale campaign run`

Run campaign benchmarks (and judges unless --skip-judges).

Usage: `raster-upscale campaign run [OPTIONS] CAMPAIGN`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `campaign` | file | required | — |
| `--only` | str, repeatable | optional | Run only these benchmark ids (repeatable) |
| `--skip-judges` | boolean | default: `false` | Only run benchmarks, do not auto-judge |
| `--fail-fast` | boolean | default: `false` | Stop on first failed run |
| `--resume` | file | optional | Resume from a campaign job.json after exact fingerprint verification. |
| `--rerun-failed` | boolean | default: `false` | Run failed campaign benchmarks and failed cases again. |
| `--retry` | int range (>= 0) | default: `0` | Retry failed benchmark cases up to N additional attempts. |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |
| `--dry-run` | boolean | default: `false` | Validate and hash without mutation. |
| `--progress` | choice: auto \| plain \| jsonl \| off | default: `auto` | Progress display: auto, plain, jsonl, or off. |

## `raster-upscale campaign judge`

Run automatic judges on latest sessions for a campaign.

Usage: `raster-upscale campaign judge [OPTIONS] CAMPAIGN`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `campaign` | file | required | — |
| `--judge` | str, repeatable | optional | Subset of judges (default: campaign list) |
| `--resume` | file | optional | Resume from a campaign judge job.json after fingerprint verification. |
| `--rerun-failed` | boolean | default: `false` | — |
| `--retry` | int range (>= 0) | default: `0` | — |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |
| `--dry-run` | boolean | default: `false` | Validate and hash without mutation. |
| `--progress` | choice: auto \| plain \| jsonl \| off | default: `auto` | Progress display: auto, plain, jsonl, or off. |

## `raster-upscale judge`

No description.

Usage: `raster-upscale judge COMMAND`

Subcommands: `evaluators`, `run`

## `raster-upscale judge evaluators`

List versioned evaluator protocols, pins, and qualification status.

Usage: `raster-upscale judge evaluators [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |

## `raster-upscale judge run`

Unified automatic judge runner over completed sessions.

Usage: `raster-upscale judge run [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--session` | directory, repeatable | required | Benchmark session directory (repeatable) |
| `--output, -o` | path | default: `evaluations/judge-run` | — |
| `--lpips` | boolean | default: `false` | — |
| `--redgradation` | boolean | default: `false` | — |
| `--ocr` | boolean | default: `false` | — |
| `--roi` | boolean | default: `false` | — |
| `--face` | boolean | default: `false` | — |
| `--face-artifact` | boolean | default: `false` | — |
| `--scoreboard, --no-scoreboard` | boolean | default: `true` | — |
| `--matrix-slice, --no-matrix-slice` | boolean | default: `true` | Slice ranks by scale×JPEG or scale×severity cells (*-sN-jN / *-sN-sev*-mN) |
| `--summary, --no-summary` | boolean | default: `true` | Write SUMMARY.md |
| `--all` | boolean | default: `false` | Enable all automatic judges |
| `--resume` | file | optional | Resume from a judge job.json after exact fingerprint verification. |
| `--rerun-failed` | boolean | default: `false` | — |
| `--retry` | int range (>= 0) | default: `0` | — |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |
| `--dry-run` | boolean | default: `false` | Validate and hash without mutation. |
| `--progress` | choice: auto \| plain \| jsonl \| off | default: `auto` | Progress display: auto, plain, jsonl, or off. |

## `raster-upscale export`

No description.

Usage: `raster-upscale export COMMAND`

Subcommands: `native16`, `deliveries`, `inspect-deliveries`, `commercial-challenge`, `nvidia`, `rtx-transfer`

## `raster-upscale export native16`

Experimentally convert/resample native16 pixels without an AI engine.

Usage: `raster-upscale export native16 [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--input` | path | required | Native 16-bit PNG or ordinary TIFF/BigTIFF source. |
| `--output-dir` | path | required | New directory for verified PNG/TIFF and a conversion receipt; never overwritten. |
| `--width` | int range (>= 1) | required | Exact target width in pixels. |
| `--height` | int range (>= 1) | required | Exact target height in pixels. |
| `--working-space` | choice: profile-encoded \| profile-linear-rgb | default: `profile-encoded` | Experimental encoded or admitted same-profile linear RGB resampling. |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |

## `raster-upscale export deliveries`

Export 1–8 deliveries from a verified run master, without inference.

Usage: `raster-upscale export deliveries [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--request` | path | required | Local delivery-set-request-v1 (8-bit) or v2 (native16) JSON document. |
| `--dry-run` | boolean | default: `false` | Preview exact outputs without writing files. |
| `--expected-plan-hash` | str | optional | Required to execute the previously previewed plan. |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |
| `--progress` | choice: auto \| plain \| jsonl \| off | default: `auto` | Progress display: auto, plain, jsonl, or off. |

## `raster-upscale export inspect-deliveries`

Inspect a delivery journal and verify completed files and source snapshots.

Usage: `raster-upscale export inspect-deliveries [OPTIONS] DIRECTORY`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `directory` | path | required | Directory containing delivery-set.json. |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |

## `raster-upscale export commercial-challenge`

Export corpus inputs for Topaz/Adobe/Upscayl; re-import with import-session.

Usage: `raster-upscale export commercial-challenge [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--corpus` | file | default: `corpus/smoke-v0.2/corpus.json` | — |
| `--output, -o` | path | default: `exports/commercial-challenge` | — |
| `--case` | str, repeatable | optional | Case ids (default: a compact photo+text+portrait set if present) |
| `--overwrite` | boolean | default: `false` | — |
| `--on-conflict` | choice: fail \| skip \| rename \| overwrite | default: `fail` | — |
| `--json` | boolean | default: `false` | Emit a machine-result envelope. |

## `raster-upscale export nvidia`

Build a portable NVIDIA RTX pack (RUN_ME.ps1 + START.html button).

Usage: `raster-upscale export nvidia [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--output, -o` | path | default: `exports` | Parent directory for the pack folder/ZIP |
| `--corpus, --no-corpus` | boolean | default: `true` | Include corpus/smoke-v0.2 if present |
| `--mac-context, --no-mac-context` | boolean | default: `true` | Include Mac ranking rollup docs for comparison context |
| `--zip, --no-zip` | boolean | default: `true` | Also write a .zip archive |
| `--on-conflict` | choice: fail \| skip \| rename \| overwrite | default: `fail` | — |

## `raster-upscale export rtx-transfer`

Build the Mac-bound RTX evidence pack. No answer key, no winner.

Usage: `raster-upscale export rtx-transfer [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--full-frame-bundle` | file | required | — |
| `--tiled-bundle` | file | required | — |
| `--evaluator-package` | file | required | Blind evaluator ZIP. Must not contain answer-key.json. |
| `--output, -o` | path | default: `exports/rtx-4080-transfer-v1` | — |
| `--hardware-receipt` | file | optional | — |
| `--machine-summary` | file | optional | — |
| `--case` | str, repeatable | optional | Common case ids for a later cross-device output-quality comparison. Timings remain per host. Default: technical-seams. |
| `--verify-bundles, --skip-verify` | boolean | default: `true` | Verify evidence ZIPs before copy. Default: verify. |

## `raster-upscale runtime`

No description.

Usage: `raster-upscale runtime COMMAND`

Subcommands: `seedvr2`

## `raster-upscale runtime seedvr2`

No description.

Usage: `raster-upscale runtime seedvr2 COMMAND`

Subcommands: `plan`, `prepare`, `install`, `status`, `remove`

## `raster-upscale runtime seedvr2 plan`

Présenter tailles et notices sans installer ni accepter les licences.

Usage: `raster-upscale runtime seedvr2 plan [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--root` | path | required | — |
| `--payload` | path | optional | Dossier de roue embarquée pour le développement local. |
| `--json` | boolean | default: `false` | — |

## `raster-upscale runtime seedvr2 prepare`

Télécharger et vérifier les archives, sans exécuter le nouveau Python.

Usage: `raster-upscale runtime seedvr2 prepare [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--root` | path | required | — |
| `--payload` | path | optional | — |
| `--json` | boolean | default: `false` | — |
| `--progress` | choice: auto \| plain \| jsonl \| off | default: `auto` | — |

## `raster-upscale runtime seedvr2 install`

Installer hors ligne après l’acceptation explicite des notices présentées.

Usage: `raster-upscale runtime seedvr2 install [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--root` | path | required | — |
| `--accept-license-set` | str | required | — |
| `--payload` | path | optional | — |
| `--json` | boolean | default: `false` | — |
| `--progress` | choice: auto \| plain \| jsonl \| off | default: `auto` | — |

## `raster-upscale runtime seedvr2 status`

Vérifier le reçu du runtime géré indépendamment des poids.

Usage: `raster-upscale runtime seedvr2 status [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--root` | path | required | — |
| `--json` | boolean | default: `false` | — |

## `raster-upscale runtime seedvr2 remove`

Retirer uniquement les instances gérées ; conserver les poids séparés.

Usage: `raster-upscale runtime seedvr2 remove [OPTIONS]`

| Parameter | Type | Requirement | Description |
| --- | --- | --- | --- |
| `--root` | path | required | — |
| `--remove-downloads` | boolean | default: `false` | — |
| `--json` | boolean | default: `false` | — |
