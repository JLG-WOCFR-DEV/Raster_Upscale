# Protocole couleur exploratoire

Raster_Upscale ne possède pas encore une chaîne couleur professionnelle complète. Le protocole
`icc-lab-d50-deltae00-v1` constitue une fondation mesurable, pas un label « pro color » ni une
raison d'activer la livraison 16 bits.

## Ce que le protocole mesure

`scripts/evaluate_color_reference.py` compare une sortie et une référence de même géométrie.
Les deux images doivent être RGB 8 bits et posséder un profil ICC embarqué valide. Une image sans
profil n'est jamais supposée sRGB silencieusement.

```bash
python scripts/evaluate_color_reference.py \
  --output-image output.png \
  --reference-image reference.png \
  --report color-reference.json
```

Le rapport `color-reference-evaluation-v1` lie les SHA-256 des images et des profils, leur
description, espace couleur, PCS, version, LittleCMS résolu et intent de rendu. Il conserve
séparément :

- moyenne, médiane, p95 et maximum de Delta-E 2000 après transformation ICC vers CIELAB D50 ;
- MAE et RMSE après transformation ICC vers sRGB 8 bits puis linéarisation avec l'EOTF
  IEC 61966-2-1 ;
- variation de la fraction de pixels écrêtés dans cette représentation sRGB.

L'implémentation CIEDE2000 est testée contre les paires de référence publiées par Sharma,
Wu et Dalal. Le décodage du mode LAB propre à Pillow possède aussi une fixture dédiée : ses
canaux `a/b` NumPy utilisent un entier signé en complément à deux, et non un offset 128.

Une sonde locale non portable avec le profil système Display P3 du Mac confirme que le protocole
suit la signification ICC : une mire sRGB convertie en P3 mesure un Delta-E moyen de 0,267 après
les quantifications 8 bits, tandis que les mêmes codes RGB simplement réétiquetés P3 mesurent
2,282. Ces nombres vérifient le chemin de code ; ils ne constituent ni seuil qualité, ni fixture
cross-platform, ni calibration perceptuelle.

## Limites qui restent bloquantes

- ImageCms produit ici du Lab et du sRGB quantifiés à 8 bits ; le rapport porte explicitement
  `transform_precision_status: quantized-8-bit`.
- La métrique linéarisée passe par le gamut sRGB. Elle n'est donc pas une comparaison
  scène-linéaire wide-gamut complète.
- Le Delta-E est `uncalibrated` dans ce produit : aucun seuil pass/fail, score global ou claim
  perceptuel n'en est dérivé.
- Le protocole refuse les sources non 8 bits au lieu de les quantifier silencieusement.
- L'alpha reste un signal de transport indépendant ; RAW, HDR, profils écran, soft proof et
  transformations de livraison restent hors scope.

S5 restera ouvert jusqu'à disposer d'un chemin de transformation haute précision, de fixtures
wide-gamut et 16 bits portables, d'un aller-retour bout en bout via les moteurs concernés, et d'une
calibration adaptée au domaine. Ce n'est qu'après cela que `--color preserve|srgb` et une vraie
sortie 16 bits pourront être envisagés.

Références : [jeu de données CIEDE2000 de Gaurav Sharma](https://hajim.rochester.edu/ece/sites/gsharma/ciede2000/),
[Pillow ImageCms](https://pillow.readthedocs.io/en/stable/reference/ImageCms.html) et
[IEC 61966-2-1](https://webstore.iec.ch/en/publication/6169).
