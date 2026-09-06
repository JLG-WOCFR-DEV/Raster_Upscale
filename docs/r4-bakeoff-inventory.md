# R4 / AE6 — Inventaire local, 6 septembre 2026

Inventaire d’admission **avant** toute mesure de bakeoff. Aucun poids n’a été
téléchargé pour ce document. Aucun moteur n’est retenu pour le produit.

Hôte : Darwin arm64, Python 3.12.13. Commandes :

```bash
.venv/bin/python -m raster_upscale models list
.venv/bin/python -m raster_upscale models backends --json
.venv/bin/python -m raster_upscale models verify mflux-seedvr2-3b --json
```

Le probe `models backends` lit le venv **cœur**. MLX/MFLUX vivent dans
`.venvs/mflux-seedvr2` (`mlx 0.31.2`, `mflux 0.18.0`). Un `0/1` mlx-metal dans
le cœur n’infirme pas le worker isolé. Sans
`RASTER_UPSCALE_MFLUX_PYTHON`, SeedVR2 est `runtime-unavailable`. Avec cette
variable pointant vers `.venvs/mflux-seedvr2/bin/python`, les slots 3B/7B
passent `ready` **côté runtime** ; cela ne vérifie pas les poids 7B.

`bakeoff_status` du catalogue portable : `pending-hardware`. ONNX Runtime,
Windows ML et ncnn : 0 fournisseur dans le cœur. Spandrel/PyTorch 0.4.2 / 2.13.0 :
CPU et MPS disponibles, CUDA absent (attendu sur ce Mac).

## Slots

| Slot | Licence checkpoint | Poids locaux | Runtime | Candidat R4 |
| --- | --- | --- | --- | --- |
| `lanczos` | n/a (Pillow HPND) | aucun | prêt | **ancre obligatoire** |
| `mflux-seedvr2-3b` | Apache-2.0 | hash vérifié, 6,3 GiB + VAE 478 MiB | prêt si `RASTER_UPSCALE_MFLUX_PYTHON` | **seul neural déjà présent** ; statut experimental / voie créative |
| `mflux-seedvr2-7b` | Apache-2.0 | **absent** (`models.verify` `valid: false`) | prêt si env | non : pas d’actif ; `list` affiche `verified` parce que les assets sont `required: false` |
| `realplksr-nomos-webphoto-4x` | CC-BY-4.0 | manquant (~28 MiB déclaré) | Spandrel MPS/CPU prêt | **second candidat possible** seulement après fetch explicite |
| `realplksr-spandrel` | `review-required` | user-supplied | — | non |
| `realesrgan-x4plus-control` | `BSD-3-Clause-claimed-by-converter-review-required`, non redistribuable | manquant | Spandrel CPU ; pas de MPS déclaré | non |
| `pisasr` | `review-required` + OpenRAIL | manquant | CUDA / env PiSA absent | non (Mac ≠ RTX) |
| `aurasr-v2`, `osediff`, `vosr` | unresolved | manquant | planned | non |
| `worker-reference*` | n/a | aucun | prêt | fixtures, pas des moteurs produit |

Preuve 3B (cache géré, 6 septembre 2026) :

- `seedvr2_ema_3b_fp16.safetensors` SHA-256
  `2fd0e03a3dad24e07086750360727ca437de4ecd456f769856e960ae93e2b304`
- `ema_vae_fp16.safetensors` SHA-256
  `20678548f420d98d26f11442d3528f8b8c94e57ee046ef93dbb7633da8612ca1`

Aligné avec [seedvr2-licensing.md](seedvr2-licensing.md). Le 7B (~16,5 GiB)
n’est pas dans le cache géré ; le snapshot HF local vu ce jour ne contient que
le 3B. Ne pas le télécharger implicitement.

## Décision à ce stade

**Preuves insuffisantes** pour retenir un moteur neural produit en plus de
Lanczos.

Raisons :

1. SeedVR2-3B est installé et licencié, mais reste `experimental` / `probe-only`.
   Les smokes M4 historiques (`docs/mac-m4-seedvr2-comparison.md`) ne sont pas
   un bakeoff AE6 : deux cas, pas de p95, PSNR ≠ qualité perçue, chargement
   q8 non comparable à froid.
2. Aucun second candidat conservateur n’a d’actifs locaux. RealPLKSR Nomos est
   le seul CNN à licence résolue + MPS, et ses poids manquent.
3. Topaz n’est pas présent ; son absence n’autorise pas une conclusion
   comparative.
4. Aucun runtime portable n’est sélectionné.

Candidats **si** un bakeoff mesuré est autorisé ensuite, sans fetch 7B ni PiSA :

1. Lanczos (référence)
2. `mflux-seedvr2-3b` q8, paramètres figés, worker isolé
3. `realplksr-nomos-webphoto-4x` **uniquement** après un `models fetch` explicite
   (~28 MiB, CC-BY-4.0)

Protocole avant toute inférence : corpus stratifié déjà versionné, répétitions
annoncées, séparer cold start / chargement / premier rendu / warm, mémoire
unifiée et coutures. Qualité, OCR et identité restent des axes distincts.
Ne pas publier un p95 sur trois smokes. Échec ou « non retenu » est un résultat
utile. Aucun ajout automatique au catalogue produit.
