# Protocole couleur exploratoire

Raster_Upscale ne possède pas encore une chaîne couleur professionnelle complète. Le protocole
`icc-lab-d50-deltae00-v2` remplace le chemin ImageCms Lab 8 bits par un transformateur
matrice float64. Ce n'est toujours pas un label « pro color », ni une raison d'activer la
livraison 16 bits.

## Ce que le protocole mesure

`scripts/evaluate_color_reference.py` compare une sortie et une référence de même géométrie.
Les deux images doivent être RGB 8 bits ou RGB 16 bits et posséder un profil ICC matrice
embarqué. Une image sans profil n'est jamais supposée sRGB silencieusement. Un profil LUT-only
est refusé.

```bash
python scripts/evaluate_color_reference.py \
  --output-image output.png \
  --reference-image reference.png \
  --report color-reference.json
```

Le rapport `color-reference-evaluation-v2` lie les SHA-256 des images et des profils, leur
description, espace couleur, PCS, version, classe `matrix-shaper` et encodage natif. Il conserve
séparément :

- moyenne, médiane, p95 et maximum de Delta-E 2000 après transformation matrice vers CIELAB D50
  en float64 ;
- MAE et RMSE dans XYZ D50, métrique linéaire wide-gamut ;
- MAE et RMSE après conversion XYZ D50 → sRGB linéaire (diagnostic d'affichage, sujet au
  clipping hors gamut) ;
- variation de la fraction de pixels hors de [0, 1] dans cette représentation sRGB.

L'implémentation CIEDE2000 est testée contre les paires de référence publiées par Sharma,
Wu et Dalal. Le lecteur relit les rapports v1 sans inventer les métriques XYZ absentes.

Les fixtures portables couvrent sRGB (profil LittleCMS), Display P3 et Adobe RGB (profils
matrice générés par le lab), en 8 et 16 bits. Pillow rétrograde un PNG RGB 16 bits vers 8 bits ;
le protocole lit donc ces fichiers nativement et `inspect_image` reporte la profondeur IHDR.

## Limites qui restent bloquantes

- L'intent est `relative-colorimetric` sans compensation de point noir.
- Le sRGB linéarisé reste un diagnostic d'affichage, pas une comparaison scène-linéaire
  wide-gamut complète ; XYZ D50 porte cette comparaison.
- Le Delta-E est `uncalibrated` : aucun seuil pass/fail, score global ou claim perceptuel n'en
  est dérivé.
- RAW, HDR, profils écran, soft proof, alpha et transformations de livraison restent hors scope.
- SeedVR2 et les moteurs CUDA n'ont pas encore d'aller-retour couleur.

## Aller-retour moteur (Lanczos)

`scripts/evaluate_color_engine_roundtrip.py` envoie une mire de pastilles profilée dans le
vrai pipeline `RunOrchestrator`, puis compare l'intérieur des pastilles à une référence
nearest-neighbor des mêmes codes RGB. Le sidecar `*.chart.json` permet de rescorer un run
existant (`--from-run`). Le rapport `color-engine-roundtrip-v1` reste `exploratory` /
`uncalibrated`.

```bash
python scripts/evaluate_color_engine_roundtrip.py \
  --output-dir /tmp/color-roundtrip-srgb \
  --profile srgb --bit-depth 8 --scale 2

# SeedVR2 q8, même protocole (nécessite RASTER_UPSCALE_MFLUX_PYTHON)
python scripts/evaluate_color_engine_roundtrip.py \
  --output-dir /tmp/color-roundtrip-seedvr2 \
  --model mflux-seedvr2-3b --device mlx --dtype fp16 \
  --param softness=0.0 --param quantize_bits=8 \
  --model-path "$HOME/.cache/huggingface/hub/models--numz--SeedVR2_comfyUI/snapshots/09ced71023636e9bc8cdf9cdecfb2625d1e691e8"
```

Mesures locales actuelles (tests) :

- pastilles sRGB, Display P3 et Adobe RGB 8 bits, ×1 et ×2 via **Lanczos** : ICC conservé, ΔE00 intérieur = 0 ;
- worker MFLUX : le profil ICC source est recopié sur la sortie (test hors poids) ;
- **SeedVR2 3B q8** sur Mac mini M4, mires 8 bits ×2, ICC conservé, noir/blanc ΔE00 = 0 :
  - sRGB `…4587af88` : chromatiques ΔE00 moyen 0,06–0,16 (max 0,61) ;
  - Display P3 : même ordre de grandeur (moyen 0,07, max 0,62) ;
  - Adobe RGB : idem (moyen 0,07) ;
  - replay sRGB seed=0 : **mêmes ΔE00 par pastille** et **pixels identiques** ; les
    SHA-256 PNG différaient uniquement parce que LittleCMS horodate le profil sRGB.
    Les mires, le corpus smoke et les fixtures I/O figent désormais cette date
    (2026-01-01) via `freeze_icc_creation_datetime`.
  Exploratoire, non calibré. Pas de correction Lanczos de taille (`exact_target_resize_applied=false`).
- source 16 bits : le chemin d'exécution **refuse** (`prepare_input`, préflight
  `input.bit_depth`) au lieu de quantifier silencieusement.

Deux à quatre rapports d'aller-retour se comparent sans classement :

```bash
python scripts/compare_color_engine_roundtrips.py \
  --report lanczos=evaluations/color-roundtrip-lanczos-srgb/color-engine-roundtrip.json \
  --report seedvr2=evaluations/color-roundtrip-seedvr2-q8/color-engine-roundtrip.json \
  --output evaluations/color-roundtrip-lanczos-vs-seedvr2.json
```

Le document `color-engine-roundtrip-comparison-v1` joint les pastilles et conserve les ΔE
par candidat. Il n'a ni score global ni gagnant. Des rapports sRGB, Display P3 et Adobe RGB
existent localement.

S5 reste ouvert pour CUDA, une calibration adaptée au domaine, et la livraison 16 bits.
`--color preserve|srgb` n'est pas activé.

Références : [jeu de données CIEDE2000 de Gaurav Sharma](https://hajim.rochester.edu/ece/sites/gsharma/ciede2000/),
[ICC.1:2010 matrix shapers](https://www.color.org/specification/ICC1v43_2010-12.pdf) et
[IEC 61966-2-1](https://webstore.iec.ch/en/publication/6169).
