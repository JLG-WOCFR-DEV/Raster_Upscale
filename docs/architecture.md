# Architecture

```text
CLI / Tauri controller (portable control plane and execution bridge)
          |
          +---------------- corpus generator / validator
          |                         |
          |                         v
          |                    corpus.json
          |
          +---------------- benchmark runner
          |                         |
          |                         +---- opens one ModelSession
          |                         +---- reuses model across cases
          |                         +---- closes model once
          |
          +---------------- user batch runner
          |                         |
          |                         +---- resolves files / directories / globs
          |                         +---- bounded sequential pipeline
          |                         +---- one ModelSession + one run per image
          |                         +---- batch.json + atomic delivery copies
          |                         +---- explicit alpha / depth / ICC / EXIF / GPS policy
          |
          +---------------- recipe resolver
          |                         +---- explicit intent + content domain
          |                         +---- model family/domain validation
          |                         +---- hashed passes, risks and qualification state
          v
   Run orchestrator -------- one self-contained run per case
          |
          +---- manifest repository ---- provenance / capabilities / licences
          |
          +---- managed model cache ---- SHA-256 / atomic install / receipt
          |
          +---- image normalization ---- EXIF / ICC record / geometry
          |
          +---- adapter registry
          |       |
          |       +---- Lanczos baseline
          |       +---- Spandrel checkpoint adapter
          |       |          +---- full-frame or context-crop pixel tiling
          |       |
          |       +---- external process adapter
          |                  |
          |                  +---- protocol v1 one-shot
          |                  +---- protocol v2 persistent
          |                              |
          |                              +---- isolated PiSA environment
          |                              +---- future OSEDiff / MFLUX
          |
          +---- reference metrics / ROI artifacts
          +---- run.json + report.html
                              |
                              v
                    session.json + aggregate report
```

The macOS app under `app/` now spans the read-only evidence viewer and explicit local execution.
Its U1 control plane launches one fixed Python module, validates a versioned bounded handshake,
pings the live generation and recovers it after an unexpected exit. Mono-image and batch upscale
run through that persistent controller; model inventory and asset actions remain fixed short CLI
commands. A PyInstaller executable built for the host architecture is bundled as a Tauri external
binary. At startup, the app resolves this sibling binary before development runtimes, so core
Lanczos, catalog and managed-model actions do not depend on the repository `.venv`. The sidecar
dispatches only `raster_upscale` and `raster_upscale.desktop.controller`; it embeds neither
PyTorch nor the optional MLX research environment. The viewer parser remains outside business
logic and no controller command accepts an arbitrary module or shell fragment.

## Desktop controller

`raster_upscale.desktop.controller` emits a `hello` event before reading stdin and accepts only
`ping`, `execute`, `pause`, `cancel` and `shutdown`; command, event, execution-request and
execution-response JSON Schemas are checked into `schemas/`. Every UTF-8 JSONL line is capped at
64 Kio. Large path lists never cross JSONL: Tauri writes a private, 1 Mio request file and the
controller writes an atomic, 8 Mio response file under the app-local state directory. The request
validator admits only the exact `batch run` grammar, explicit absolute paths, allowlisted options
and offline MFLUX variables. One child execution may exist at a time.

The Tauri owner clears the inherited environment, restores only `PATH` plus fixed Python runtime
flags, bounds the handshake and short control replies to three seconds, and keeps at most eight
unread lines buffered. Execution itself has no arbitrary wall-clock timeout: controller exit,
malformed/oversized output, a typed terminal event, pause or cancellation ends the wait.

The Rust registry serializes access to one process, correlates every pong, and records generation
and restart counts. A dead process, broken pipe, malformed response or timeout is discarded before
one recovery attempt; the replacement must pass a fresh handshake and ping before the frontend can
display `Relancé automatiquement`. No process identifier, controller UUID, path or environment is
serialized into the runtime surface or support diagnostic.
On Unix the controller leads a dedicated process group inherited by its worker. When the last
Tauri owner is released, Rust first requests the typed `shutdown` event, waits at most 500 ms, then
kills and reaps that group if necessary; the app cannot leave an orphaned controller or upscale
worker behind.

## Application services

Typer is an input/output adapter, not the owner of application state. Reusable orchestration lives
under `raster_upscale.services` and returns typed records without importing Typer or writing to
stdout. The first migrated services own environment diagnostics, model catalog/readiness queries,
and every managed-model asset mutation (fetch, install, verify, path resolution, and removal); both
the CLI and the future desktop controller consume the same records. Recipe export, conflict
resolution, persistence, and canonical validation follow the same boundary.

CLI handlers retain option declarations and human rendering. Machine envelopes, exit codes and
error rendering remain at the CLI boundary and share the centralized `cli_support` adapter rather
than duplicating protocol logic in commands. Domain and service exceptions cross that boundary
without being converted into presentation-specific errors inside the service.

All Typer sub-apps live under `raster_upscale.cli_commands`: models, recipes, evidence bundles,
blind evaluations, session diagnostics, exports, corpus operations, user batches, benchmarks,
campaigns, and judges. Their public help is held by golden snapshots while human output, machine
envelopes, and exit codes continue to be exercised through the root application. The root module
only wires those sub-apps and owns the remaining root-level commands.

Each extracted adapter keeps one coherent public contract. Corpus commands do not move their
deterministic generators; batch and benchmark commands keep their selection, qualification,
fingerprint, resume, cancellation, progress, and result rendering together while execution remains
in their runners. Campaign and judge commands use the same rule. Their generic durable-job CLI
operations live in `cli_job_support`, while campaign planning and evaluation stay in their domain
modules.

The delivery boundary is versioned independently from model inference. `batch.json` v4 freezes
encoded and orientation-normalized input geometry, records metadata presence, and verifies the
derived artifact after encoding. The optional Pillow/libvips benchmark runs out of process and
can produce evidence without making libvips a runtime dependency or selecting a winner.

The exploratory color boundary is separate again: it requires embedded matrix ICC profiles, binds
their hashes, transforms encoded RGB to CIELAB D50 in float64, and records CIEDE2000 plus XYZ D50
and a separately named linearized-sRGB diagnostic. It accepts 8-bit and native 16-bit RGB PNG.
A Lanczos engine roundtrip measures ICC/bit-depth transport and patch-interior Delta-E without
a product threshold. 16-bit sources are refused on the execution path. 16-bit delivery and
`--color` remain disabled.

Exploratory S6 charts stay outside the product judges: a font-free digit mask records
far-field addition, counter-fill and stroke deletion; a Bresenham H/V/diagonal mask
records far-field addition, stroke breaks, corridor ink, shaft beading and
junction halo. Neither emits a score or best-of-n ranking.

The backend-schema, machine-contract, migration, worker-protocol, and application-service boundary is
checked with strict mypy settings on Python 3.12. This deliberately narrow scope is a ratchet: new
typed boundaries join it only after they pass without blanket ignores. The public command tree and
parameter metadata generate [CLI_REFERENCE.md](CLI_REFERENCE.md); the local source gate fails if
that checked-in reference no longer matches the application.

Inference-backend discovery follows a separate, versioned qualification boundary. The backend
catalog records licences, serialization risk, declared providers, platforms, dtypes, and conversion
formats. A local probe records package versions and actual providers into a fingerprinted report,
but cannot promote a backend. Promotion requires the frozen cross-platform protocol described in
[backend-qualification.md](backend-qualification.md); the schema rejects selecting a portable
runtime while that bakeoff is incomplete.

Automatic evaluators have the same separation between declaration, readiness, and qualification.
Their catalog maps every metric protocol exactly once and records packages, weights, preprocessing,
colour/transfer assumptions, alignment, dtype/device, aggregation, licences, and disjoint
development/frozen evidence. Reports retain the relevant manifest and runtime source/package hashes.
An available evaluator remains exploratory until its upstream parity, frozen evidence, and any
required human calibration are complete; see [evaluator-manifests.md](evaluator-manifests.md).

Model admission has an equivalent read-only boundary. A strict assessment supplies product need,
training-data, platform, resource, tiling, determinism, hallucination and distribution evidence;
the evaluator combines it with the current manifest's code and asset provenance. The resulting
hash-bound report can only mark a candidate eligible for human review or external research. It
never mutates the manifest, installs an asset or automatically admits an engine; see
[model-admission.md](model-admission.md).

## Ownership boundaries

The core owns:

- corpus, manifest, run and worker schemas;
- input normalization and target geometry;
- checkpoint lookup, hashes and provenance records;
- model-session lifecycle;
- process launch and protocol validation;
- output-dimension checks;
- common metrics and reports;
- batch orchestration and failure retention.

A model adapter owns only:

- runtime availability;
- model loading and release;
- conversion between normalized image files and tensors;
- inference;
- model-specific tiling or post-processing declared in its manifest;
- model-specific metrics and artifacts.

## Model sessions

A benchmark calls `load` once and reuses the returned opaque model handle. Individual runs retain zero per-image load/unload durations and link to a shared session id, load duration and use index. The session records final reuse count and unload duration.

This is required for large diffusion pipelines: reloading SD 2.1, its VAE and LoRA state for every corpus image would make timing results meaningless.

The user batch follows the same lifecycle outside a benchmark corpus. Its deterministic
preflight freezes hashes and destinations, then one bounded lane feeds the shared session.
Canonical PNGs remain inside individual run directories while separately encoded delivery
artifacts are published under the explicit output directory. `batch.json` records format,
quality, bit depth, ICC/EXIF policy, transformations and per-file hashes. Its versioned
geometry contract resolves scale, exact/single dimensions, long edge, megapixels, physical
size/PPI or restoration 1x per source, and records effective X/Y scales plus rounding. The job
journal makes interruptions resumable.

## Recipes and intent

A recipe never auto-detects content or silently selects a model. The user supplies an intent,
a domain and a model; the resolver checks the manifest domain and an explicit family-to-risk
table, resolves model parameters, then hashes the complete pass list. `faithful` accepts only
the deterministic class, `restore` accepts deterministic and convolutional restoration, and
diffusion/unverified engines require `creative-experimental`.

For a generative or unverified recipe, the run retains a target-size Lanczos intermediate as
`artifacts/faithful-intermediate.png`; the selected engine output remains a distinct canonical
artifact and the product delivery remains separately derived. Such recipes are always marked
`experimental` and `not-evaluated`, never recommended.

## Spandrel path

Spandrel detects architecture and native scale from a checkpoint. Upscale Lab records that metadata and currently accepts RGB→RGB image descriptors.

Pixel tiling uses non-overlapping core regions with clipped read-only context:

```text
expanded source tile → model → discard context prediction → copy core prediction
```

Every source pixel belongs to exactly one core. There is no feathered average of two independent predictions. The seam sentinel remains mandatory because finite context can still expose model receptive-field discontinuities.

## Persistent research workers

The core and research repositories do not share dependency resolution. PiSA-SR uses a Python 3.10 environment while the benchmark core uses Python 3.11+. Protocol v2 keeps the external process alive but preserves one `request.json`/`response.json` pair per run.

`workers/persistent.py` owns the protocol state machine and durable per-request error response.
Reference, MFLUX and PiSA provide plain callbacks for load, infer, ready metrics, close and
request indexing; engine-specific dependency loading and image processing stay in their own
modules. This is composition rather than inheritance, so one protocol correction has one
implementation and one direct contract suite.

## Storage model

A normal run remains self-contained:

```text
runs/<run-id>/
├── run.json
├── model-manifest.yaml
├── report.html
├── traceback.txt                 # failures only
├── worker/                       # external adapters only
│   ├── request.json
│   ├── response.json
│   ├── stdout.txt
│   └── stderr.txt
└── artifacts/
    ├── input-normalized.png
    ├── output.png
    ├── reference-normalized.png  # optional
    └── previews / ROI artifacts
```

A benchmark adds shared model state without changing the run format:

```text
benchmarks/<session-id>/
├── session.json
├── report.html
├── summary.json
├── results.csv
├── model-session/
│   └── worker-session/           # persistent-worker logs/load command
└── runs/<run-id>/...
```

Managed checkpoints live outside run archives in the platform model cache. Runs record the resolved path and SHA-256; model weights are never copied into every run.

## Ranking evidence

Automatic rankers treat `session.json` as an index and `run.json` as the canonical source for
metrics and artifacts. The shared loader accepts the minimal session projection used by older
evidence, then validates every successful result against its typed run record: run id, status,
model id, case id and family must agree. Run directories and resolved artifact paths are confined
before any evaluator opens them.

The seven script entry points keep their historical command lines and report schemas, but share
label construction, metric means, pairwise joins and atomic JSON/CSV/Markdown publication. A
missing metric is not imputed: it is excluded from that mean, and a pairwise observation exists
only when both configurations provide the metric for the same case/view/ROI identity. See
[ranking-contract.md](ranking-contract.md).

Metric meaning is owned by the versioned catalog described in
[metric-registry.md](metric-registry.md), not inferred from field or judge names. Named profiles
select metrics and strata, add deterministic descriptive confidence intervals, and expose a
non-dominated Pareto front without implicit weighting. The only current composite,
`face_art_index`, is declared by `portrait-artifact-v1` and retains every input contribution.

Canonical JSON state is published through one durable writer: a sibling temporary file is
fully written and `fsync`ed, atomically replaced, then the parent directory is `fsync`ed on
POSIX. This covers run/session records, corpus manifests, worker requests/responses and load
commands, model receipts, campaign state and evaluation proof JSON. A crash before replace
keeps the previous document; a crash after replace leaves the complete new document.

Canonical run, benchmark-session and evidence-bundle documents are written as schema v2 with
an explicit `document_type`. Version-aware readers migrate v1 evidence in memory and reject
unknown future versions. Checked-in JSON Schemas and golden legacy fixtures prevent contract
drift; see [schema-versioning.md](schema-versioning.md).

## Security boundary

Worker outputs and declared artifacts must stay inside the run directory. Request ids match,
JSON documents are strict, timeouts are enforced, checkpoint hashes and sizes are verified
before loading, and stdout/stderr are retained. Data-only safetensors headers are scanned in the
core. Pickle-like weights are refused in-process and require a pinned, network-isolated external
worker; the run records the scanner, isolation backend and trust decision.

Network denial is an OS process policy, not a complete sandbox: workers retain the local file and
device permissions of the user. Arbitrary model code is therefore never considered safe, and
`trust_remote_code` cannot be enabled by a manifest.

## 0.4 diagnostics and Apple worker

Spandrel tiled inference now emits core-boundary coordinates after any native-scale and exact-target transformation. The orchestrator owns seam analysis so every tiled Spandrel model is evaluated by the same detector rather than by model-specific code.

```text
Spandrel adapter
  └─ tile boundaries in final-output pixels
        ↓
Run orchestrator
  ├─ output − reference residual, when available
  ├─ output − bicubic(source) fallback
  ├─ seam metrics
  └─ annotated seam artifact
```

The MFLUX SeedVR2 integration remains a separate persistent process:

```text
benchmark core (Python 3.11)
  ↓ JSON-lines protocol v2
isolated MFLUX 0.18.0 environment
  ├─ native MLX model load once
  ├─ sequential SeedVR2 inference
  ├─ exact target-size normalization
  └─ MLX memory diagnostics
```

The isolation prevents MFLUX/MLX dependencies from constraining CUDA research environments or the lightweight benchmark core.

Every successful new run also derives a reference-free post-processing sidecar before publishing
`run.json`. Geometry and transport metadata remain factual; clipping, redégradation and source-only
seam residuals remain uncalibrated observations. The sidecar schema has no verdict or aggregate
field, and `run.json` records its SHA-256. Reports and comparison workspaces consume this same
sidecar instead of reinterpreting metric names in presentation code.

## 0.5 blind-evaluation boundary

Human evaluation consumes completed benchmark sessions; it never calls a model directly.

```text
session A ─┐
session B ─┼─ common corpus/source/geometry validation
session C ─┘
                 ↓
      deterministic pair schedule
                 ↓
   copied source/reference/candidate assets
                 ↓
 public evaluation.json + private answer-key.json
                 ↓
 static index.html → exported vote JSON
                 ↓
 answer-key reveal → summary HTML/JSON/CSV
```

The evaluator HTML receives blinded candidate ids only. Session and model identities remain in the separate answer key. This is protocol blindness, not cryptographic secrecy; evaluators must not inspect the answer-key file.

Human questions remain separate. Fidelity, detail, artifact absence and overall preference are not automatically reduced to a single product score.

## 0.5 evidence-bundle boundary

A hardware session can be transferred without transferring its runtime or model weights:

```text
completed benchmark session
          ↓
 schema/artifact/hash audit
          ↓
 isolated staging copy
          ↓
 remove checkpoint-like files
          ↓
 redact structured absolute paths
          ↓
 per-file size/SHA-256 manifest
          ↓
 ZIP creation → full self-verification → atomic publish
```

Verification rejects traversal, duplicate members, undeclared files, missing files, size changes and hash changes. Extraction occurs only after full verification and confines every member to the selected destination.

Evidence bundles are not environment snapshots. Repositories, virtual environments, package caches and weights remain external; their versions and provenance must be reconstructed from the run/session records.
