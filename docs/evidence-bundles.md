# Benchmark evidence bundles

A hardware benchmark is not useful if only screenshots are transferred. Upscale Lab 0.5 creates portable ZIP evidence bundles containing the complete benchmark session, run manifests, images, reports, metrics and logs required for review.

Model weights are explicitly excluded.

## Audit a session

```bash
raster-upscale bundle audit benchmarks/ENGINE/SESSION_ID
```

The audit checks:

- `session.json` schema and completion state;
- successful and failed case records;
- `run.json` schema and status;
- run/session model-id consistency;
- artifact path confinement;
- existence of every declared artifact;
- recorded input, reference and output SHA-256 values where available.

Machine-readable form:

```bash
raster-upscale bundle audit benchmarks/ENGINE/SESSION_ID --json
```

## Create a bundle

```bash
raster-upscale bundle create \
  --session benchmarks/ENGINE/SESSION_ID \
  --output evidence/ENGINE-SESSION_ID.zip
```

The command:

1. audits the source session;
2. copies only the artifacts declared by `session.json` and each `run.json` into isolated
   staging;
3. removes files with common model-weight extensions;
4. redacts absolute filesystem paths in structured JSON/JSONL/YAML values by default;
5. records every file size, role and SHA-256;
6. writes `bundle-manifest.json`;
7. verifies the temporary archive before atomically publishing it.

Declared source paths containing a symlink or special file are rejected. Undeclared files
left in a session directory are not evidence and are not copied into the archive.

Use `--keep-paths` only when exact local paths are necessary. Structured redaction does not guarantee that arbitrary free-form logs contain no local path; the bundle manifest states this explicitly.

A failed session can be bundled for debugging with `--allow-incomplete`, but the audit errors remain embedded in the manifest.

## Verify a received bundle

```bash
raster-upscale bundle verify evidence/ENGINE-SESSION_ID.zip
```

Verification rejects:

- invalid ZIP files;
- duplicate archive member names;
- absolute paths or `..` traversal;
- symlink and special-file members;
- missing or undeclared members;
- file-size mismatches;
- SHA-256 mismatches;
- missing or invalid `session/session.json`.

## Extract safely

```bash
raster-upscale bundle extract \
  --bundle evidence/ENGINE-SESSION_ID.zip \
  --output imported/ENGINE-SESSION_ID
```

The archive is fully verified and extracted into sibling staging before publication. Every
destination path is confined to staging. With `--overwrite`, the complete staged tree
replaces the previous destination; stale files cannot survive. If extraction or the swap
fails, the previous destination is restored and no partial tree is published.

## Bundle contents

```text
ENGINE-SESSION_ID.zip
├── bundle-manifest.json
└── session/
    ├── session.json
    ├── report.html
    ├── summary.json
    ├── results.csv
    ├── model-session/
    └── runs/
        └── RUN_ID/
            ├── run.json
            ├── model-manifest.yaml
            ├── report.html
            └── artifacts/
```

The archive is evidence, not a runtime environment. Python environments, repositories, caches and checkpoints remain separate and must be reconstructed from the recorded versions, revisions and model provenance.
