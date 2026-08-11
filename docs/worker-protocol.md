# External worker protocols

Research engines run in isolated Python environments. The core retains a file-based request/response record for every image, even when the model process is persistent.

## Version 1 — one-shot process

```text
core writes request.json
        ↓
core launches one worker process
        ↓
worker writes output + response.json
        ↓
core validates status, request id, paths and dimensions
        ↓
process exits; stdout/stderr remain with the run
```

This mode is appropriate for small utilities, protocol tests and engines whose startup cost is negligible.

## Version 2 — persistent process

```text
benchmark opens model session
        ↓
core launches worker once
        ↓
stdin:  load event + model/session configuration
stdout: ready event after model loading
        ↓
for every image:
  core writes request.json
  stdin:  run event with request/response paths
  worker writes output + response.json
  stdout: completed event
        ↓
stdin: shutdown event
stdout: stopped event
process exits
```

The process is sequential in version 2: one active image request at a time. This gives deterministic model ownership, straightforward CUDA-memory accounting and an unambiguous per-image log. Parallel worker pools are deferred until cancellation and memory budgets are specified.

The load/run/shutdown/error loop is shared by the reference, MFLUX and PiSA processes. Each
engine supplies functional callbacks (`load`, `infer`, ready metrics, `close`, request index)
instead of inheriting a worker base class. A malformed per-image `request.json` produces a
durable `FAILED` response and a `completed` event; it does not terminate the loaded engine.
Invalid control messages, duplicate load, run-before-load and load/readiness failures emit
`fatal`. If readiness fails after allocation, the shared loop closes the candidate engine.

## JSON-lines control channel

Version 2 reserves newline-delimited JSON messages on stdin/stdout for lifecycle control. Third-party libraries sometimes print progress text to stdout; the core records those lines but ignores anything that does not validate as a protocol event.

Control commands:

- `load` — model id, manifest snapshot, device, dtype, seed, resolved parameters and optional checkpoint;
- `run` — request id plus absolute `request.json` and `response.json` paths;
- `shutdown` — graceful model release.

Worker events:

- `ready` — model loaded, with load metrics and the resolved runtime contract;
- `completed` — one request finished, with matching id and status;
- `fatal` — session-level failure;
- `stopped` — graceful shutdown completed.

## Per-image request

Both protocol versions store:

- protocol and request identifiers;
- model id and full manifest snapshot;
- normalized input and required output paths;
- run directory;
- source and target geometry;
- device, dtype and seed;
- resolved model parameters;
- optional checkpoint path.

A response contains the matching request id, status, output path, optional warnings, artifacts and model-specific metrics. A one-shot worker reports its resolved runtime in these metrics; a persistent worker does so in `ready`. The core validates runtime, framework, provider, device, dtype, conversion and cache against the manifest snapshot. Failures contain a structured error and traceback. The shared loop remains compatible with the isolated Python 3.10 PiSA environment.

## Command placeholders

Manifest commands may contain:

- `{python}` — current core interpreter, mainly for fixtures;
- `{run_directory}` — absolute run or model-session directory;
- `{request}` and `{response}` — version-1 file paths;
- `{env:VARIABLE_NAME}` — required machine-specific value, such as an isolated Python executable.

An unresolved environment placeholder makes the model unavailable with an explicit diagnostic.
Resolving `{env:NAME}` for a command does not automatically expose `NAME` inside the child.

## Worker environment

Workers receive a minimal environment rather than a copy of the core process environment.
The default allow-list covers process discovery and temporary directories, locale, public
cache locations, certificate bundles, CUDA/HIP device selection and allocator settings,
common thread controls, and the stable MLX Metal cache/prewarm controls. `PYTHONPATH`,
dynamic-loader paths, proxy URLs and credentials are intentionally not inherited.

A worker that genuinely needs another host value declares its name in
`external_worker.environment_passthrough`. PiSA and MFLUX manifests do this for their
project-specific repository, model-path and explicit unsafe-development overrides.
`environment_variables` remains available for non-secret literal values owned by the
manifest. Both mechanisms are recorded in the manifest snapshot.

Credential variables such as `AWS_*`, `GITHUB_TOKEN`, `GH_TOKEN`, `HF_TOKEN` and
`HUGGING_FACE_HUB_TOKEN` stay absent unless a manifest deliberately names them. Proxy and
loader variables that may contain credentials or inject code are also opt-in. CUDA/MLX
installations that require `LD_LIBRARY_PATH`, `DYLD_LIBRARY_PATH`, an HTTP proxy or a
runtime-specific `MLX_*` switch must add that exact name to the manifest instead of widening
the global policy.

## Timeouts and diagnostics

Each manifest independently declares:

- per-request timeout;
- persistent startup/model-load timeout;
- graceful shutdown timeout.
- maximum retained stdout and stderr bytes (`max_stdout_bytes`, `max_stderr_bytes`, 8 MiB
  each by default).

Both transports drain stdout and stderr concurrently in fixed-size binary blocks, so a
large line or a verbose process cannot accumulate unbounded output in core memory. Version
1 stores a capped prefix per run. Version 2 keeps a two-segment rotating session log under
`model-session/worker-session/` and a separately capped snapshot for the current request.
Run metrics report retained bytes, whether each stream was truncated and its exact dropped
byte count. The JSON-lines decoder also rejects protocol lines above 1 MiB without retaining
the line in memory; subsequent valid events remain readable.

A persistent session has an explicit lifecycle: `healthy`, `poisoned`, then `closed`.
A structured request failure leaves it `healthy`; a timeout, process exit, unreadable or
mismatched response, control-channel failure, or invalid output contract makes it
`poisoned`. Poisoning captures the available per-request logs, terminates the process and
rejects every later inference attempt.

There is no implicit restart: callers must close the poisoned session and open a new model
session. This keeps process identity, load cost and request ordering explicit in the proof.

## Path policy

The output and every worker-declared artifact must resolve inside the current run directory. Request ids and response schemas are validated. This prevents accidental outside paths from being accepted as benchmark artifacts and keeps run archives self-contained.

This is a provenance and containment boundary, not a sandbox against malicious model code.
The child can still access files and the network allowed to the user account, including
credentials stored in files. Model repositories and checkpoints remain executable
third-party inputs and must be revision-pinned and reviewed.
