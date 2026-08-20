# Mac M4 · SeedVR2 smoke comparison (no human ranking yet)

> Correction historique (9 août 2026) : les chemins `seedvr2-fp16` cités ci-dessous sont
> des noms legacy conservés pour retrouver les artefacts, mais ce run antérieur au correctif dtype a utilisé
> le défaut MFLUX `bfloat16`. Lire la comparaison comme « unquantized vs q8 », pas comme un
> test fp16/q8 contrôlé ; le replay fp16/bf16/q8 est planifié.

Measured on Apple M4, Upscale Lab 0.5.0, `mflux==0.18.0`.  
Same corpus cases: `clean-photo-01`, `technical-seams`.

## Configurations

| Id | Session | Parameters |
|----|---------|------------|
| seedvr2-unquantized-legacy | `benchmarks/mflux-seedvr2-smoke/20260803T235046Z_mflux-seedvr2-3b_5031b49f` | `quantize_bits=0`, `precision_unverified`, bf16 inféré |
| seedvr2-q8 | `benchmarks/mflux-seedvr2-smoke-q8/20260804T000251Z_mflux-seedvr2-3b_4ea4cce7` | `quantize_bits=8` |
| lanczos | `benchmarks/lanczos-smoke-mac/20260804T000543Z_lanczos_1d7230a6` | deterministic baseline |

## Metrics (encoded RGB reference, not human preference)

| Config | Case | PSNR (dB) | MAE | Infer (s) | MLX peak (MB) | Load (s) |
|--------|------|----------:|----:|----------:|--------------:|---------:|
| seedvr2-unquantized-legacy | clean-photo-01 | 30.681 | 2.133 | 54.0 | 10440 | ~65 |
| seedvr2-q8 | clean-photo-01 | 30.685 | 2.132 | 16.9 | 8240 | ~1.4* |
| lanczos | clean-photo-01 | 27.590 | 3.405 | ~0.01 | — | ~0 |
| seedvr2-unquantized-legacy | technical-seams | 10.050 | 47.147 | 158.8 | 10683 | ~65 |
| seedvr2-q8 | technical-seams | 10.036 | 47.222 | 137.0 | 8243 | ~1.4* |
| lanczos | technical-seams | 12.703 | 41.339 | ~0.01 | — | ~0 |

\* Q8 load time is much lower than the first unquantized session; assets were already warm in the MFLUX/HF cache after the legacy run. Treat load timing as non-comparable across the two SeedVR2 sessions.

## Observations (instrumentation only)

- On `clean-photo-01`, SeedVR2 PSNR is higher than Lanczos (~30.7 vs ~27.6). That is a known-reference pixel metric, not perceived quality.
- On `technical-seams`, Lanczos scores higher PSNR (~12.7 vs ~10.0). The sentinel is hostile to generative SR; do not over-read this.
- 8-bit vs unquantized SeedVR2 PSNR is essentially tied on these two cases; peak MLX memory dropped ~2.2–2.4 GB with Q8.
- Q8 inference was faster on both cases in this run (especially `clean-photo-01`).

## Blind evaluations (ready for human votes)

| Package | Path | Purpose |
|---------|------|---------|
| Legacy unquantized vs q8 | `evaluations/seedvr2-fp16-vs-q8/` | Legacy directory; descriptive only, not a controlled precision comparison |
| Legacy unquantized vs Lanczos | `evaluations/seedvr2-fp16-vs-lanczos/` | Legacy directory; neural vs deterministic baseline |

Open `index.html` or distribute `evaluator-package.zip` only.  
**Do not open `answer-key.json` before voting.**

After votes are exported:

```bash
raster-upscale evaluation summarize \
  --evaluation evaluations/seedvr2-fp16-vs-q8 \
  --votes path/to/votes.json \
  --output evaluations/seedvr2-fp16-vs-q8-summary
```

## Evidence ZIPs

- `evidence/mflux-seedvr2-smoke/mflux-seedvr2-3b.zip`
- `evidence/mflux-seedvr2-smoke-q8/mflux-seedvr2-3b-q8.zip`

## Explicitly deferred

- PiSA sur RTX (gate licence/provenance toujours ouvert)
- Comparaison qualité des sorties CUDA vs MLX sur corpus partagé ; performances par hôte séparées
- Controlled fp16/bf16/q8 replay with `actual_dtype` recorded
