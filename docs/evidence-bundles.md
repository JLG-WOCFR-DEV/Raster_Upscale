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
4. applies the selected versioned privacy profile;
5. records every file size, role, SHA-256 and per-file privacy receipt;
6. writes `bundle-manifest.json`;
7. verifies the temporary archive before atomically publishing it.

Declared source paths containing a symlink or special file are rejected. Undeclared files
left in a session directory are not evidence and are not copied into the archive.

The default is `--privacy structured`. The profiles are deliberately distinct:

- `strict`: redacts absolute paths and credential-like values in JSON, JSONL, YAML, YML,
  TXT, LOG, HTML and CSV, then scans those files and fails closed. Binary files are marked
  `not-applicable`, not silently described as scanned;
- `structured`: redacts and rescans paths only in JSON, JSONL, YAML and YML. Free-form text
  and secrets remain explicitly `not-scanned`;
- `none`: performs no redaction or privacy scan. Use it only when exact local evidence is
  intentionally required.

`bundle-manifest.json` stores `privacy_profile_version`, the profile, a summary and a receipt
for every file (`redacted`, `scanned-clean`, `not-scanned` or `not-applicable`). Verification
recomputes receipt consistency and independently rescans content covered by `strict` or
`structured`; it does not trust a sender-provided `passed` flag.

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
- missing or invalid `session/session.json`;
- a session id inconsistent with the outer manifest;
- a successful `run.json` inconsistent with its session, model or declared artifacts;
- recorded input, reference, output or diagnostics hashes inconsistent with the files received.

This verification proves structural and hash consistency of the received archive. The manifest
is not signed: an attacker able to rewrite an artifact, `run.json` and `bundle-manifest.json`
together can create a different self-consistent archive. Origin and publisher authenticity need
an independently transferred SHA-256, a detached signature or a release attestation.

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
