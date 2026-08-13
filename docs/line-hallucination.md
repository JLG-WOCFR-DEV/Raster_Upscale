# Fondation S6 · traits, ruptures, perlage et halo

Identifiant gelé : [hallucination-charts-v1](benchmarks/hallucination-charts-v1.md).

S6 n'est pas fermé. Ce protocole localise cinq erreurs structurelles sur une mire
de traits **sans police** (horizontale, verticale, diagonale Bresenham) :

- **ajout lointain** : encre joignable depuis le bord, hors du voisinage des traits ;
- **rupture** : pixel source du trait dont tout le bloc mis à l'échelle est sous le
  seuil d'encre ;
- **ajout de corridor** : encre à côté du trait, y compris le flou de resample ;
- **perlage** : pixel du fût (hors croisements) dont la luma moyenne du bloc est
  sous 0,75 × le 90e percentile du fût ;
- **halo de croisement** : encre de corridor près d'un rapprochement de deux traits.

Il n'y a ni score produit, ni `best-of-n`, ni badge pass/fail.

```bash
python scripts/evaluate_line_hallucination.py \
  --output-dir evaluations/line-hallucination-lanczos \
  --model lanczos --scale 2

python scripts/evaluate_line_hallucination.py \
  --output-dir evaluations/line-hallucination-seedvr2-q8 \
  --model mflux-seedvr2-3b --device mlx --dtype fp16 \
  --param quantize_bits=8
```

Mesures locales (Mac, ×2, seed 0, exploratoire, `line-addition-break-v2`) :

| Moteur | Lointain | Rupture | Corridor | Perlage | Halo croisement |
|---|---:|---:|---:|---:|---:|
| Lanczos | 0 | 0 | 0,162 | 0 | 0,249 |
| SeedVR2 q8 | 0 | 0 | 0,048 | 0,148 | 0,095 |

Le corridor et le halo Lanczos sont surtout le noyau de resample (trois traits se
croisent). SeedVR2 est plus mince ; son perlage est porté par la diagonale (0,26),
pas par l'horizontale (0,005). Ce n'est pas une invention hors champ. Une seed ne
prouve pas l'absence d'hallucination. `best-of-n` reste interdit.

La mire glyphes (chiffres, contrepoinçons) reste documentée dans
[glyph-hallucination.md](glyph-hallucination.md).
