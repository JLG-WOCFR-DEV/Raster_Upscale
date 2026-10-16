# HY-14 — durcir S6 glyphes (S6 reste ouvert)

Préenregistrement :
[2026-09-16-hy14-s6-glyph-hardening.md](preregistrations/2026-09-16-hy14-s6-glyph-hardening.md).

Famille de mires additionnelles : `hallucination-charts-hy14-v1`.
La mire latin 0–9 (`hallucination-charts-v1`) **n’est pas** réécrite.

## Ce lot fige, il ne ferme pas S6

Onze seeds déclarées (`2026091410`–`2026091420`), une évaluation chacune.
Pas de `best-of-n`. Pas de badge pass/fail. HY-10 n’a admis aucun CNN.

## Mires

| id | Contenu |
| --- | --- |
| `s6-latin-v1` | 0–9, cell 8 px (octets identiques à v1) |
| `s6-counters-806` | 8, 0, 6, cell 12 px |
| `s6-fr-digits` | 1 français (pavillon), 7 français (barre) |

```bash
python scripts/evaluate_glyph_hallucination.py \
  --chart s6-counters-806 --output-dir evaluations/hy14-counters-lanczos \
  --model lanczos --scale 2 --overwrite

python scripts/evaluate_glyph_hallucination.py \
  --chart s6-fr-digits --seeds hy14 --model mflux-seedvr2-3b \
  --device mlx --dtype fp16 --param quantize_bits=8 \
  --output-dir evaluations/hy14-fr-seedvr2
```

La seconde commande **n’est pas** autorisée par ce lot.

## Tableau (cette machine, 16 sept. 2026)

Lanczos CPU ×2, une passe déterministe, `qualification_status: exploratory`.

| Mire | Ajout lointain | Suppression | Contrepoinçon |
| --- | ---: | ---: | ---: |
| `s6-latin-v1` | 0 | 0 | 0 |
| `s6-counters-806` | 0 | 0 | 0 |
| `s6-fr-digits` | 0 | 0 | 0 |

SeedVR2 3B q8, 11 seeds HY-14 : **non exécuté**.
L’exploratoire n=5 (seeds 0–4, 0 ajout lointain) n’est **pas** cette étude.

S6 reste ouvert. Un zéro Lanczos n’est pas un « glyphes OK » produit.
