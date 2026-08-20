# Contributing

1. Keep benchmark-core dependencies small.
2. Do not import research repositories into the core environment.
3. Add or update a manifest before adding an adapter or worker.
4. Record code, checkpoint and base-model licences separately.
5. Pin repository revisions and hash downloaded artifacts.
6. Every adapter must preserve the run protocol and emit deterministic metadata even when the model itself is stochastic.
7. External worker outputs and artifacts must remain inside the run directory.
8. Quality changes require corpus evidence by family, not a single attractive image.
9. Keep best-of-n and output-altering safeguards out of baseline model comparisons.
10. Add a non-regression test for every schema or execution-contract change.
11. Never spend money on this project: no rented GPU, no paid cloud, no paid API.
    CUDA waits for the owner's local RTX 4080 and runs last.

## Local source gate

GitHub automation is intentionally disabled. On the primary macOS checkout, install
`.[dev,release]`, Node/npm, Rust, then install the pinned viewer dependencies with
`npm --prefix app ci`. Run the complete source gate before handing work over:

```bash
scripts/check-local.sh
```

The script checks Python, the React/Vite viewer and the minimal Tauri shell. It names every
accepted platform skip and never publishes, pushes, tags or downloads model weights. Release
artifacts are also local-only; see `docs/release-process.md`.

## Reproduce one evidence chain in 30 minutes

Use a fresh venv. Do not download neural weights. Lanczos only.

```bash
python3.12 -m venv .venv && source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"

raster-upscale version
raster-upscale doctor --json >/tmp/raster-doctor.json

raster-upscale corpus generate-smoke --output corpus/smoke-v0.2
raster-upscale benchmark run \
  --corpus corpus/smoke-v0.2/corpus.json \
  --model lanczos --device cpu --dtype uint8 \
  --case clean-photo-01 --case technical-seams \
  --output-root benchmarks/lanczos-contributing-smoke
```

Locate the session directory printed by the command (or the newest folder under
`benchmarks/lanczos-contributing-smoke/`), then:

```bash
SESSION=benchmarks/lanczos-contributing-smoke/<session-id>
raster-upscale bundle audit "$SESSION"
raster-upscale bundle create --session "$SESSION" \
  --output evidence/lanczos-contributing-smoke.zip
raster-upscale bundle verify evidence/lanczos-contributing-smoke.zip

python scripts/evaluate_glyph_hallucination.py \
  --output-dir evaluations/glyph-hallucination-contributing \
  --model lanczos --scale 2
```

Read `evaluations/glyph-hallucination-contributing/glyph-hallucination.json`. Far-field
addition and counter-fill on Lanczos are expected near 0; near-field addition is
resample blur, not a product score. See
[docs/benchmarks/hallucination-charts-v1.md](docs/benchmarks/hallucination-charts-v1.md).
