# SeedVR2 / MFLUX licensing and provenance

This is a laboratory provenance note, **not legal advice**. Confirm current upstream text before redistribution or commercial packaging.

## Layers

| Layer | Identity | Licence (as of 2026-08 research) | Notes |
|-------|----------|-----------------------------------|--------|
| Upscale Lab core | this repo | Apache-2.0 | No weights shipped |
| MFLUX package | `mflux==0.18.0` | MIT | Apple Silicon runtime used by the worker |
| SeedVR / SeedVR2 research | [ByteDance-Seed/SeedVR](https://github.com/ByteDance-Seed/SeedVR) | **Apache-2.0** | Upstream research code + models stated Apache-2.0 |
| HF packaging used by MFLUX smokes | [numz/SeedVR2_comfyUI](https://huggingface.co/numz/SeedVR2_comfyUI) | Packaging code often MIT; weights inherit upstream | Base model card points at `ByteDance-Seed/SeedVR2-3B` |
| Local measured files | HF hub cache | — | See receipt below |

## Measured local assets (Mac M4 smoke host)

Recorded with `scripts/mflux/record-provenance.py` after MFLUX download:

| Logical file | Size | SHA-256 |
|--------------|-----:|---------|
| `seedvr2_ema_3b_fp16.safetensors` | 6 783 018 808 | `2fd0e03a3dad24e07086750360727ca437de4ecd456f769856e960ae93e2b304` |
| `ema_vae_fp16.safetensors` | 501 324 814 | `20678548f420d98d26f11442d3528f8b8c94e57ee046ef93dbb7633da8612ca1` |
| `seedvr2_ema_7b_fp16.safetensors` | 16 479 334 424 | `7b8241aa957606ab6cfb66edabc96d43234f9819c5392b44d2492d9f0b0bbe4a` (local 7B q8 smoke, matches HF LFS oid) |

- HF repo dir: `models--numz--SeedVR2_comfyUI`
- Ref `main` → revision `09ced71023636e9bc8cdf9cdecfb2625d1e691e8`
- Tree SHA-256 over logical names + content hashes: `fd0b4aeeb125b8f6cc1ff280c322d77daf7adf55de7a06c4c77f2276ddca1fe4`
- Receipt path: `evidence/mflux-seedvr2-smoke/provenance-seedvr2-assets.json`

Blob names in the HF cache equal content SHA-256 (standard hub layout).

## Managed-cache policy

Upscale Lab **does not** install these weights through `raster-upscale models fetch`. The MFLUX worker downloads them into the Hugging Face cache. Therefore the built-in manifest **must not** set managed `filename`+`sha256` on the checkpoint slot (that would force the core asset store to require a local managed install).

Hashes are recorded in the provenance receipt, the manifest's non-managed `assets` declarations,
and each v3 run/session provenance record. After model load, the worker hashes the resolved HF
snapshot and its MFLUX code tree and fingerprints the isolated Python environment. A missing or
mismatched file leaves the benchmark explicitly `unqualified`.

## Distribution checklist

Before bundling SeedVR2 into a product installer:

1. Re-read [ByteDance-Seed/SeedVR LICENSE](https://github.com/ByteDance-Seed/SeedVR/blob/main/LICENSE) (Apache-2.0).
2. Re-check the HF model card for `numz/SeedVR2_comfyUI` and/or official `ByteDance-Seed/SeedVR2-3B`.
3. Re-run `record-provenance.py` on the build machine and compare SHA-256 values.
4. Keep MFLUX MIT attribution and Upscale Lab Apache-2.0 notices.
5. Do **not** ship weights inside Upscale Lab evidence ZIPs (already excluded).

## Recompute provenance

```bash
export RASTER_UPSCALE_MFLUX_PYTHON="$PWD/.venvs/mflux-seedvr2/bin/python"
"$RASTER_UPSCALE_MFLUX_PYTHON" scripts/mflux/record-provenance.py \
  --output evidence/mflux-seedvr2-smoke/provenance-seedvr2-assets.json
```
