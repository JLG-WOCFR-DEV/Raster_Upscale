# HY-11 — grille PiSA `λpix` / `λsem` (sans inférence)

Préenregistrement :
[2026-09-16-hy11-pisa-lambda-grid.md](preregistrations/2026-09-16-hy11-pisa-lambda-grid.md).

Campagne (non exécutée) : `campaigns/hy11-pisa-lambda-grid-v1.yaml`.

## Ce lot fige, il n’exécute pas

Quatre points, une seed chacun, géométrie native ×4, hôte CUDA (HY-12).
Ce Mac Darwin/CPU n’est pas l’hôte d’étude. Aucun fetch de `pisa_sr.pkl`
ni de SD 2.1. Le cache géré reste interdit tant que le `LICENSE` amont
répond 404. PiSA reste `research-external-only`.

## Grille

| id | λpix | λsem | seed |
| --- | ---: | ---: | ---: |
| `pisa-lp1-ls05` | 1,0 | 0,5 | 2026091601 |
| `pisa-lp1-ls1` | 1,0 | 1,0 | 2026091602 |
| `pisa-lp1-ls15` | 1,0 | 1,5 | 2026091603 |
| `pisa-lp08-ls1` | 0,8 | 1,0 | 2026091604 |

Pas de balayage. Pas de `best-of-n`. Pas de slider Simple.

## Cellules

- cils : rôle HY-09 `lashes` sur `portrait-01` et `portrait-02` ;
- texte : `glyph-s6` (synthétique) et `word-funsd` (réel), tableaux séparés.

Les axes LPIPS / DISTS / FaceNet / face_art / OCR Paddle+docTR / S6 /
redgrad / seams ne se moyennent pas.

HY-13 décidera si `λsem` aide les cils sans dégrader glyphes et identité.
Jusque-là, pas de curseur produit.
