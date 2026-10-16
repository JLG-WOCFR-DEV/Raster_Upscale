# Fondation S6 · glyphes, ajouts et suppressions

Identifiant gelé : [hallucination-charts-v1](benchmarks/hallucination-charts-v1.md).

S6 n'est pas fermé. Ce protocole localise trois erreurs structurelles sur une mire
de chiffres **sans police système** :

- **ajout lointain** : encre dans le fond joignable depuis le bord de l'image ;
- **remplissage de contrepoinçon** : encre dans un trou fermé (0, 4, 6, 8, 9) ;
- **suppression** : encre manquante dans le cœur d'un trait.

Il n'y a ni VLM, ni OCR, ni `best-of-n`, ni badge pass/fail.

```bash
python scripts/evaluate_glyph_hallucination.py \
  --output-dir evaluations/glyph-hallucination-lanczos \
  --model lanczos --scale 2

python scripts/evaluate_glyph_hallucination.py \
  --output-dir evaluations/glyph-hallucination-seedvr2-seeds \
  --model mflux-seedvr2-3b --device mlx --dtype fp16 \
  --seeds 0,1,2,3,4 --param quantize_bits=8
```

Mesures locales (Mac, ×2, exploratoire) :

| Moteur | Ajout lointain | Suppression | Contrepoinçon | Ajout voisin |
|---|---:|---:|---:|---:|
| Lanczos | 0 | 0 | 0 | 0,169 |
| SeedVR2 q8, 5 seeds | 0 (taux 0/5) | 0 | 0 | ~0,01 |

L'ajout voisin de Lanczos est surtout le noyau de resample. Le champ lointain et le
remplissage des trous sont les signaux d'invention : sur cette mire, les 5 seeds SeedVR2
sont à 0. n=5 ne prouve pas l'absence d'hallucination. `best-of-n` reste interdit.

HY-14 ajoute des mires **sans fermer S6** :
[hy14-s6-glyph-hardening.md](hy14-s6-glyph-hardening.md)
(`8`/`0`/`6` agrandis, 1 et 7 français, 11 seeds déclarées). La mire latin v1
reste bit-identique. SeedVR2 n’y a pas été relancé.

Les traits (rupture vs encre hors corridor) sont un protocole séparé :
[line-hallucination.md](line-hallucination.md).
