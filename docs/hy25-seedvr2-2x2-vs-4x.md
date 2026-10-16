# HY-25 — SeedVR2 ×2 puis ×2 vs ×4 (sans inférence)

Préenregistrement :
[2026-09-16-hy25-seedvr2-2x2-vs-4x.md](preregistrations/2026-09-16-hy25-seedvr2-2x2-vs-4x.md).

Campagne (non exécutée) : `campaigns/hy25-seedvr2-2x2-vs-4x-v1.yaml`.

## Ce lot fige, il n’exécute pas

Deux bras, une seed chacun, hôte Mac MLX (`mflux-seedvr2-3b` q8, mêmes
paramètres que R4). Ce n’est pas une mesure RTX. Aucun fetch. Aucun slider
Simple 8×/16×.

## Bras

| id | Géométrie | seed | Exécution |
| --- | --- | ---: | --- |
| `seedvr2-x4-direct` | ×4 direct | 2026091605 | un seul passage vers la référence du corpus |
| `seedvr2-x2-then-x2` | ×2 puis réinjecter le PNG en source ×2 | 2026091606 | deux sessions `run` ; `campaign run` est refusé |

Pas de balayage. Pas de `best-of-n`. Le second palier réutilise la seed du
bras, ce n’est pas un second tirage.

## Cellules

- cils : rôle HY-09 `lashes` sur `portrait-01` et `portrait-02` ;
- texte : `glyph-s6` (synthétique) et `word-funsd` (réel), tableaux séparés.

Les axes LPIPS / FaceNet / face_art / OCR Paddle+docTR / S6 / redgrad /
seams ne se moyennent pas.

## Issues possibles

`admis pour produit` n’est **pas** une issue possible ici.

| Issue | Quand |
| --- | --- |
| `sans écart utile` | cellules observées, pas d’écart utile cils ou texte |
| `×2→×2 pire` | la chaîne est pire qu’un ×4 unique sur une cellule déclarée |
| `à revoir avec humain` | un écart existe ou n’est pas tranché ; revue de fidélité nommée |

Sans sessions : `preuves insuffisantes`. Ce n’est pas un `admis`.
