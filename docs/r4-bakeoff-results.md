# R4 / AE6 — Mesures locales et décision

Protocole : [r4-bakeoff-protocol.md](r4-bakeoff-protocol.md). Inventaire :
[r4-bakeoff-inventory.md](r4-bakeoff-inventory.md). Hôte Darwin arm64,
6 septembre 2026. Corpus `smoke-v0.2` SHA-256
`751f3a1dd14b94b72d02d0362686d73f1652da2bc29e61f89e7f6213889b44b2`.
Fetch RealPLKSR Nomos : SHA-256
`9be0228f98156a100d6636d99b373ed2785b999723f9adc4cca504329ab157f2`
(CC-BY-4.0, 29 590 440 octets).

Ce n’est **pas** un ranking humain, un p95 produit, ni une comparaison Topaz.
PSNR/MAE = pixel vs référence encodée. OCR et identité : non mesurés.

## Décision

**Non retenu** pour un slot produit conservateur en plus de Lanczos.

**Preuves insuffisantes** pour un ranking de qualité perçue (pas d’évaluation
aveugle). SeedVR2-3B q8 reste la voie créative expérimentale : PSNR plus haut
sur photo et texte, plus bas sur la sentinelle coutures, coût ~2–3 minutes par
image 160×120→640×480.

RealPLKSR Nomos n’est pas retenu parce que, sur **le même** corpus et les
mêmes trois cas :

- il **perd** contre Lanczos sur `text-ui-document-01` et `technical-seams` ;
- le biais couleur de référence explose (texte 8,99 vs 0,89 ; coutures 16,7 vs
  0,22) ;
- le gain photo n’est que +1,01 dB PSNR ;
- la session tuilée reproduit le PSNR plein cadre ; les colonnes coutures CSV
  sont vides — pas de diagnostic de joint calibré ;
- la reproductibilité reste `unqualified` (révision checkpoint `main`, pas un
  commit immuable).

Aucun moteur n’est ajouté au catalogue produit.

## Qualité n=1 (`benchmark run`)

| Cas | Lanczos PSNR / MAE | RealPLKSR MPS fp32 | SeedVR2-3B q8 |
| --- | ---: | ---: | ---: |
| `clean-photo-01` | 27,590 / 3,405 | 28,600 / 2,964 | 30,675 / 2,135 |
| `text-ui-document-01` | 21,598 / 6,941 | 21,054 / 7,279 | 26,879 / 3,255 |
| `technical-seams` | 12,703 / 41,339 | 11,073 / 46,056 | 10,036 / 47,220 |

Wall-clock du run (I/O inclus, **pas** l’axe `adapter-infer`) :

| Cas | Lanczos | RealPLKSR | SeedVR2-3B q8 |
| --- | ---: | ---: | ---: |
| `clean-photo-01` | 0,403 s | 1,954 s | 175,326 s |
| `text-ui-document-01` | 0,289 s | 0,609 s | 188,343 s |
| `technical-seams` | 0,254 s | 0,586 s | 118,554 s |

Chargement de session : Lanczos ~0 s ; RealPLKSR 3,90 s ; SeedVR2 9,51 s.
Tuilage RealPLKSR `tile_size=512` sur `technical-seams` : 1,539 s, PSNR
identique au plein cadre (11,073 dB). RSS pic RealPLKSR ~474 MiB (cœur).
RSS SeedVR2 ~90 MiB dans le processus cœur : la mémoire MLX est dans le
worker isolé, non publiée ici (les smokes M4 historiques citaient ~8 GiB).

Sessions :

- `benchmarks/r4-bakeoff/lanczos/20260906T161728Z_lanczos_7bd8e908` (repro
  `qualified`)
- `…/realplksr-full/20260906T161756Z_realplksr-nomos-webphoto-4x_9c0f9666`
  (`unqualified` : asset sans révision immuable)
- `…/realplksr-tiled/20260906T161814Z_realplksr-nomos-webphoto-4x_c1277b95`
- `…/seedvr2-q8/20260906T161837Z_mflux-seedvr2-3b_8bbc7e5f` (`unqualified` :
  cache Metal système)

ZIP locaux vérifiés (gitignored) : `evidence/r4-bakeoff/{lanczos,realplksr-full,realplksr-tiled,seedvr2-q8}.zip`.

## Timing `clean-photo-01` (`benchmark measure`)

Horloge `time.perf_counter`, portée `adapter-infer`, warmup=2, measured=5.
Le **p95 n’est pas publié** (protocole). Power mode inobservable.

| Voie | Load | Premier rendu | Warm p50 (n=5) |
| --- | ---: | ---: | ---: |
| Lanczos cpu uint8 | ~0 s | 8,64 ms | 8,49 ms |
| RealPLKSR mps fp32 | 3,87 s | 1,164 s | 0,150 s |
| SeedVR2-3B q8 mlx | — | — | **non obtenu** |

Lanczos : session `20260906T183406Z_lanczos_32500b85`, qualification
`s10-warm-v1` / `qualified`. RealPLKSR :
`20260906T183429Z_realplksr-nomos-webphoto-4x_fd81c310`, même profil.
`bundle create` refuse ces sessions (schéma mesure ≠ `BenchmarkSessionRecord`).

SeedVR2 : session `20260906T183446Z_mflux-seedvr2-3b_324cb06a`. La première
tentative a été coupée (job Portly 45 min). La reprise a échoué avec
`External worker path escapes the run directory` : `benchmark measure`
écrivait les PNG warmup/mesurés sous `scratch/<cas>/`, hors du
`run_directory` worker (`outputs/<cas>/`). Le confinement est correct ;
le scratch doit vivre **dans** ce dossier. Le p50 SeedVR2 reste non publié. Le wall-clock qualité 175 s n’est **pas** un p50 warm.

## Limites

Trois cas synthétiques 160×120→640×480. Pas de p95, pas d’OCR, pas de votes
aveugles, pas de Topaz, pas de 7B/PiSA/Real-ESRGAN, pas de runtime portable.
macOS ≠ RTX : ne pas fusionner avec les smokes 4080.
