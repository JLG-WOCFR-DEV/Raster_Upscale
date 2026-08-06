# Model licensing policy

A repository licence is not sufficient evidence for redistributing a complete model pipeline. Upscale Lab records separate provenance for:

- implementation source, exact Git revision and code licence;
- checkpoint source, revision, filename, byte size, SHA-256 and checkpoint licence;
- every required base or auxiliary model;
- redistribution and commercial-use status;
- attribution and licence URL where available.

## Managed checkpoint rule

The model manager only handles a checkpoint automatically when its manifest declares a safe filename and SHA-256. Installation additionally requires the user to pass the exact checkpoint licence identifier through `--accept-license`.

This interaction records acceptance for the local acquisition action; it is not legal advice, does not supersede the licence text and does not approve unrelated base models.

Downloaded or manually installed checkpoints are verified before an atomic move into the model cache. A receipt records source, licence, hash, size and acquisition time.

## Distribution rule

Application code may remain permissively licensed while a model slot is download-only. A future packaged distribution must refuse to bundle a pipeline while any required checkpoint or base-model field is:

- `review-required`;
- missing a verifiable source or hash;
- non-redistributable;
- incompatible with the intended commercial/non-commercial product terms.

The built-in PiSA-SR and OSEDiff manifests remain capability and integration records, not legal approval. The managed Real-PLKSR checkpoint has explicit metadata in its model card, but users should still inspect the linked licence before acquisition.

## SeedVR2 / MFLUX (Apple)

See [seedvr2-licensing.md](seedvr2-licensing.md) for the full note. Summary:

- Upstream SeedVR2 research assets are stated **Apache-2.0** by ByteDance-Seed.
- Runtime packaging used in Mac smokes: Hugging Face `numz/SeedVR2_comfyUI` via MFLUX 0.18.0 (MIT).
- Local content hashes for the 3B fp16 + VAE files are recorded after download; they are **not** installed through the managed model cache.
- Evidence ZIPs never include weight files.
