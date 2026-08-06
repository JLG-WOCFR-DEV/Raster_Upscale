# Code review · Upscale Lab 0.5.0

Full-codebase architecture and implementation review (not a git-diff review).  
Findings cite concrete locations under `src/raster_upscale/` and `tests/`.

## Summary

Upscale Lab is a carefully designed reproducibility laboratory: strict Pydantic schemas, hashed artifacts, shared model sessions, isolated external workers, portable evidence bundles, and a blind A/B evaluation path form a coherent vertical slice for super-resolution benchmarking. Security-conscious details (run-directory confinement for worker artifacts, archive path validation, licence gates, SHA-256 pins) are unusually strong for a research-adjacent package. The main residual risks are resource-exhaustion gaps (downloads and ZIP handling), a few status-consistency edge cases in the benchmark path, incomplete pinning for research engines (PiSA / MFLUX), and test coverage that is excellent for the deterministic core but necessarily shallow for real GPU engines.

## Strengths

- **Clear ownership boundaries.** CLI → corpus / benchmark / evaluation / bundles; orchestrator owns run lifecycle; adapters own load/infer/unload; workers stay isolated. Matches `docs/architecture.md` and is reflected in the code.
- **Reproducibility first-class.** Run and session records carry environment packages, seeds, resolved parameters, checkpoint SHA-256, image hashes, timings, and RSS/GPU peaks (`runs/schema.py`, `runs/environment.py`, `runs/orchestrator.py`).
- **Strict schemas everywhere.** `extra="forbid"` models across manifests, runs, corpus, workers, evaluation, and bundles reduce silent schema drift.
- **Model-session lifecycle done correctly.** One load per benchmark session, compatibility checks, reuse indices, and guaranteed `close()` in `finally` (`runs/session.py`, `benchmark/runner.py`, proven by `tests/test_model_session.py` and `tests/test_persistent_worker.py`).
- **Worker protocol is solid.** v1 one-shot and v2 persistent JSON-line transport, timeouts, stdout/stderr retention, request-id matching, and path confinement (`adapters/external.py`, `workers/protocol.py`).
- **Managed checkpoint cache.** HTTPS-only fetch, explicit licence acceptance, size + SHA-256 verification, atomic `os.replace`, and receipts (`models/cache.py`).
- **Context-crop tiling without feathering.** Exact non-overlapping cores with read-only context (`tiling/grid.py`) and boundary emission for seam diagnostics (`adapters/spandrel.py`).
- **Evidence bundles and blind evaluation are production-minded.** Audit + redact + hash manifest; evaluator package excludes answer key; vote aggregation is explicitly “descriptive only.”
- **Honest product status.** README / STATUS / ROADMAP correctly refuse to claim neural quality from the CPU-only release environment.
- **Test suite quality.** End-to-end lanczos benchmarks, seam residual logic, bundle tamper detection, evaluation blinding, parameter validation, and adapter session reuse are well covered.

## Issues

### Issue 1 -- Severity: bug
- File: `src/raster_upscale/benchmark/runner.py:114-197`
- Description: After a successful `orchestrator.run(...)` the case can still be recorded as `FAILED` if `attach_roi_artifacts` or `build_report` raises (`OSError` / `ValueError`). The per-run `run.json` remains `status: succeeded` with a complete output, while `session.json` marks the case failed (or omits metrics). Downstream evaluation and bundle audit treat session case status and run status inconsistently.
- Suggestion: Wrap post-run steps so ROI/report failures either (a) update the run record to failed with a clear error, or (b) keep the case succeeded and attach a session-level warning. Prefer (a) if ROI extraction is considered part of the case contract.
- Status: open

### Issue 2 -- Severity: bug
- File: `src/raster_upscale/models/cache.py:286-301`, `199-244`
- Description: `fetch` streams the entire HTTP body before enforcing `artifact.size_bytes`. A malicious or misconfigured host (or missing/wrong `Content-Length`) can fill disk with an arbitrarily large `.part` file. Hash verification only runs after the full download.
- Suggestion: When `size_bytes` is known, abort mid-stream if `downloaded > size_bytes` (and optionally if `Content-Length` disagrees). Cap downloads when size is unknown (or refuse unmanaged size).
- Status: open

### Issue 3 -- Severity: bug
- File: `src/raster_upscale/corpus/repository.py:31-66`, `src/raster_upscale/corpus/schema.py:49-53`
- Description: `CorpusCase.resolve_reference` / `resolve_input` join and `resolve()` relative paths with no confinement under the corpus root. `validate_corpus_files` checks existence, hash, and dimensions, but not that resolved paths stay inside the corpus directory. A hostile `corpus.json` can point at arbitrary readable files on the machine (hash matching is the only accidental barrier).
- Suggestion: After resolve, require `artifact.relative_to(manifest_path.parent.resolve())` (same pattern as `_safe_child` in bundles/evaluation). Reject absolute paths and `..` segments in the schema.
- Status: open

### Issue 4 -- Severity: suggestion
- File: `src/raster_upscale/bundles/archive.py:200-264`
- Description: ZIP verification and extraction read full member payloads into memory (`archive.read(name)`) with no cap on uncompressed size or total expanded bytes. Member-name path traversal is blocked (`_validate_archive_name`, `_safe_child`), which is good, but classic zip-bomb / memory-exhaustion vectors remain.
- Suggestion: Track cumulative uncompressed size while verifying; reject archives over a configurable limit; stream hash computation in chunks; optionally check zipfile data descriptor sizes before inflate.
- Status: open

### Issue 5 -- Severity: suggestion
- File: `src/raster_upscale/models/cache.py:322-338`
- Description: Install/fetch locking uses `O_CREAT|O_EXCL` lock files with no stale-lock recovery. A killed process leaves `*.lock` forever and blocks all future installs for that checkpoint until manual deletion.
- Suggestion: Record PID + start time; if the PID is dead (or lock older than N minutes), break the lock with a warning, or use `fcntl`/`msvcrt` advisory locks that the OS releases on process death.
- Status: open

### Issue 6 -- Severity: suggestion
- File: `src/raster_upscale/runs/orchestrator.py:394-405`, manifests `pisasr.yaml`, `mflux-seedvr2-3b.yaml`
- Description: Reproducibility for the two main research engines is weaker than for Real-PLKSR. PiSA checkpoint / SD 2.1 lack pinned SHA-256 in the managed-cache sense; MFLUX owns asset acquisition and only pins the Python package version (`EXPECTED_MFLUX_VERSION = "0.18.0"`). STATUS.md already admits this; it remains a material gap before cross-machine claims.
- Suggestion: Extend `ModelAssetStore` (or a sibling asset registry) to pin multi-file base models; record MFLUX-resolved asset revisions/hashes in worker metrics on first load; refuse benchmark completion without those hashes unless an explicit override is set.
- Status: open

### Issue 7 -- Severity: suggestion
- File: `src/raster_upscale/adapters/spandrel.py:209-221`, `231-266`
- Description: GPU cleanup is minimal. `unload` drops the descriptor reference and calls `empty_cache()`, but does not move weights to CPU, clear CUDA IPC, or force GC. Tiled inference allocates a full `H×W×3` float32 destination and per-tile tensors without explicit free; peak VRAM on large images can be higher than necessary and may not return to baseline between sessions in long-lived processes.
- Suggestion: After each tile, delete prediction tensors; on unload, move model to CPU (or `del` + `gc.collect()` + `empty_cache()`); optionally record pre/post free memory. For persistent Spandrel use inside the core process, consider process isolation similar to external workers.
- Status: open

### Issue 8 -- Severity: suggestion
- File: `src/raster_upscale/runs/memory.py:18-48`
- Description: Peak RSS sampling updates `self._peak` from a background thread and the main thread without synchronization. On CPython this is usually “good enough” for approximate peaks, but concurrent `max` updates can drop a sample under load. The sampler also only observes the host process, not external worker RSS/VRAM (workers report their own metrics separately).
- Suggestion: Protect peak updates with a lock, or sample only from the main thread around phase boundaries. Document that host RSS excludes worker processes; optionally sample `process.children()` when a persistent worker is active.
- Status: open

### Issue 9 -- Severity: suggestion
- File: `src/raster_upscale/reporting/html.py:54-74`, `src/raster_upscale/reporting/report.html.j2`
- Description: Jinja2 templates are rendered without autoescape. User-controlled strings (filesystem paths, warnings, model display names, full `run_json`) are interpolated into HTML. For local `file://` reports the practical XSS impact is limited, but malicious image metadata/paths can still break markup or surprise operators who open reports in a browser profile with extensions.
- Suggestion: Enable Jinja autoescape for HTML templates; keep the JSON dump in a properly escaped `<pre>` or load it via `json` in a script tag with the same `</` sanitization already used in evaluation.
- Status: open

### Issue 10 -- Severity: suggestion
- File: `src/raster_upscale/manifests/parameters.py:42-45`, `src/raster_upscale/manifests/schema.py:63-75`
- Description: Min/max checks apply to all parameter types after type validation. A malformed manifest (or future extension) with `minimum`/`maximum` on `string`/`boolean`/`enum` will raise `TypeError` instead of a clean validation error. ParameterSpec does not constrain which bounds apply to which types.
- Suggestion: Apply min/max only for `integer`/`number`, or validate in `ParameterSpec` that bounds are absent for non-numeric types.
- Status: open

### Issue 11 -- Severity: suggestion
- File: `src/raster_upscale/adapters/external.py:532-550`
- Description: Non-JSON stdout lines are silently ignored (logged only). That is intentional for third-party progress spam, but a worker that accidentally prints a slightly invalid ready/completed event will hang until timeout with a generic error. There is no counter of ignored lines or “near-miss” diagnostics.
- Suggestion: Count discarded lines; if no protocol event arrives and many non-JSON lines were seen, surface a hint in the timeout error. Optionally support a dedicated progress event type.
- Status: open

### Issue 12 -- Severity: suggestion
- File: `src/raster_upscale/runs/orchestrator.py:54-100`, `benchmark/runner.py:90-100`
- Description: `open_session` creates `model-session/` with `exist_ok=False` then loads the model. If `adapter.load` fails, the empty directory remains and the session is marked with an error, but there is no automatic cleanup of partial worker-session files. Not data-corrupt, but noisy on repeated failed CUDA startups.
- Suggestion: On load failure, best-effort rmtree of the session directory or mark it `failed-load/` with stderr retained.
- Status: open

### Issue 13 -- Severity: suggestion
- File: multiple `*/schema.py` (`StrictModel` duplicated 7 times)
- Description: Identical `StrictModel` bases are copy-pasted across modules. Harmless today; long-term it invites divergent `model_config` drift.
- Suggestion: Single `raster_upscale.schema.StrictModel` (or keep duplication consciously if you want zero cross-import for worker packaging—document that choice).
- Status: open

### Issue 14 -- Severity: nit
- File: `src/raster_upscale/cli.py:755-769`
- Description: `--param flag=true` works (JSON bool); `--param flag=True` or `flag=yes` becomes a string and fails boolean validation. Easy footgun for CLI users.
- Suggestion: Document JSON typing clearly in `--help`; optionally accept case-insensitive `true`/`false` for bare tokens.
- Status: open

### Issue 15 -- Severity: nit
- File: `src/raster_upscale/bundles/archive.py:231`
- Description: `import hashlib` is local inside the verification loop body (once per call, not per file, but still an odd placement).
- Suggestion: Module-level import next to the other stdlib imports.
- Status: open

### Issue 16 -- Severity: nit
- File: `src/raster_upscale/metrics/reference.py:25`
- Description: Perfect match PSNR is hard-coded to `120.0` rather than `inf` or a documented constant. Fine for aggregation, but surprising if someone treats it as IEEE PSNR.
- Suggestion: Named constant with a comment; mention in docs/metrics section.
- Status: open

### Issue 17 -- Severity: suggestion
- File: `src/raster_upscale/image/io.py:78-105`, adapters generally
- Description: No maximum image dimension or pixel budget. Benchmark/orchestrator will happily load multi-gigapixel inputs into Pillow/numpy and OOM the host. Acceptable for a lab tool, risky for a future desktop shell queue.
- Suggestion: Configurable soft limit (pixels and/or bytes) enforced in `prepare_input` / geometry resolution, with a clear error.
- Status: open

### Issue 18 -- Severity: suggestion
- File: `src/raster_upscale/evaluation/builder.py:465-485`
- Description: Relative asset path computation uses `destination.parents[2]`, which encodes the directory depth assumption `evaluation/assets/<item>/file.png`. Correct today; brittle if layout changes.
- Suggestion: Pass `evaluation_root` explicitly into `_copy_artifact`.
- Status: open

## Architecture assessment

**Layering.** The package has a real, enforceable layering:

1. **Contracts** — pydantic schemas for manifests, runs, corpus, workers, evaluation, bundles.
2. **Domain services** — image I/O/geometry, metrics, tiling, model cache, parameter resolution.
3. **Adapters** — pluggable backends behind `ModelAdapter`.
4. **Orchestration** — single-run orchestrator + session object + benchmark runner.
5. **Product surfaces** — CLI groups, HTML reports, evaluation viewer, evidence ZIP.

This is better than most research tooling, where inference, I/O, and ad-hoc JSON usually collapse into one script.

**Ownership.** Adapters correctly avoid owning run stores and metrics policy: seam analysis is orchestrator-owned once boundaries are declared; reference metrics are shared; workers only produce files + protocol metrics. That is the right extension point for new engines.

**Extension points.**
- New in-process engines: implement `ModelAdapter`, register in `AdapterRegistry`, add manifest YAML.
- Heavy research engines: external worker + protocol v2 (PiSA/MFLUX pattern).
- New metrics: pure functions under `metrics/` called from the orchestrator.
- New evaluation questions: data in `evaluation/questions.py`.

**Weak boundaries / debt.**
- CLI is a large façade (~770 lines) but mostly thin; acceptable until a library API is published.
- HTML reports mix presentation and aggregation (string-built HTML in `benchmark/report.py` vs Jinja elsewhere).
- `ExternalResultImporter` invents a pseudo-manifest dict that is not a valid `ModelManifest`—fine for import, but blurs schema authority.
- Core process still hosts Spandrel/torch when optional deps are installed; isolation is only half-applied (strong for PiSA/MFLUX, weaker for Spandrel).

**Concurrency model.** Explicitly sequential per session (one model, one image at a time). That is the correct default for VRAM-bound SR. No pretence of multi-GPU scheduling—good honesty. Persistent workers prove single-PID reuse.

**Security model (as designed).** Trusted local code and trusted manifests; not a sandbox. Within that threat model, confinement of worker *outputs* and evidence ZIP members is thoughtfully implemented. The gaps that matter most are resource exhaustion and untrusted corpus/manifest paths, not classic RCE through the default built-in path.

## Test coverage assessment

### Well tested
| Area | Evidence |
|------|----------|
| Geometry / parameters | `test_geometry.py`, `test_parameters.py`, `test_cli_parameters.py` |
| Lanczos end-to-end run + reference metrics | `test_lanczos_run.py`, `test_reference_run.py`, `test_reference_color_metrics.py` |
| Corpus generation/validation | `test_corpus.py` |
| Benchmark session + model reuse | `test_benchmark.py`, `test_model_session.py` |
| External + persistent workers | `test_external_worker.py`, `test_persistent_worker.py`, `test_worker_environment.py` |
| Model cache licence/hash | `test_model_cache.py` |
| Tiling + Spandrel tile math | `test_tiling.py`, `test_spandrel_tiled_inference.py` |
| Seam diagnostics | `test_seam_metrics.py`, `test_seam_run_integration.py` |
| Evidence bundles + tamper | `test_bundles.py` |
| Blind evaluation + labels | `test_evaluation.py` |
| MFLUX unit path (mocked) | `test_mflux_worker.py` |

### Missing or thin
- **Adversarial corpus paths** (Issue 3) and zip-bomb / huge-member extraction.
- **Download streaming abort** on size overrun; concurrent fetch lock races; stale locks.
- **Real Spandrel checkpoint** load (optional extra; understandably skipped without weights).
- **Real CUDA / MPS / MLX** integration—explicitly out of scope of the release environment, but still a coverage hole for M2/M3 exit criteria.
- **Benchmark post-success ROI/report failure** status consistency (Issue 1).
- **Importer edge cases** (alpha-only, mismatched colour modes) beyond happy path.
- **CLI surface** largely covered via modules, not many `CliRunner` tests for exit codes/flags.
- **Evaluation viewer JS behaviour** (localStorage votes, export) is not automated; only package construction/validation.

Overall test quality is high for what can be proven on CPU without weights. Gaps align with STATUS.md’s “not validated here” section rather than careless omission—except the adversarial archive/corpus cases, which are pure software issues independent of GPUs.

## Priority ranking

Top improvements ordered by impact (correctness, security, reproducibility, then maintainability):

1. **Fix benchmark case vs run status divergence** after ROI/report failures (Issue 1).
2. **Bound managed downloads by declared size mid-stream** (Issue 2).
3. **Confine corpus artifact paths** under the corpus root (Issue 3).
4. **Add ZIP bomb / total-size limits** to verify/extract (Issue 4).
5. **Pin or record research-engine asset hashes** for PiSA and MFLUX before claiming cross-machine parity (Issue 6 / roadmap M2–M3).
6. **Stale lock recovery** in the model cache (Issue 5).
7. **Hardening Spandrel / large-image memory** (Issues 7, 17)—matters as soon as Real-PLKSR full corpus runs land on RTX.
8. **Enable HTML autoescape** for local reports (Issue 9).
9. **ParameterSpec type/bounds consistency** (Issue 10) and clearer CLI bool parsing (Issue 14).
10. **Worker protocol observability** for ignored stdout lines and failed loads cleanup (Issues 11–12); execute hardware smokes from ROADMAP to close the largest *empirical* gap (not a code defect, but the project’s #1 risk).

---

*Reviewer note: No neural checkpoints or CUDA/MLX devices were required for this review; findings are from static reading of the 0.5.0 tree. STATUS.md’s honesty about unmeasured engines is correct and should remain until real hardware evidence bundles exist.*
