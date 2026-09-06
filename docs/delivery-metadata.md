# Formats et métadonnées de livraison

Le PNG produit par un run reste l'artefact canonique de preuve. Le batch encode ensuite un
livrable dérivé, le relit et refuse de le publier si sa géométrie, son alpha, sa profondeur ou
son profil ICC ne respectent pas le contrat. Le format de livraison ne modifie jamais l'artefact
canonique.

Le [contrat d’exports multiples](multiple-deliveries.md) réutilise ce master après le run,
avec confirmation d’un plan exact et publication sans écrasement. Son journal v1 est séparé
des preuves de calcul IA.

Une [conversion native16 expérimentale](native16-conversion.md) distincte existe pour une
source PNG/TIFF 16 bits : elle produit PNG/TIFF et un reçu séparé sans inférence. Elle ne
modifie pas le contrat de livraison 8 bits depuis les runs décrit ci-dessous.

## Contrat sûr v1

| Élément | Politique émise | Vérification |
| --- | --- | --- |
| PNG | 8 bits, lossless, alpha préservé | relecture Pillow, hash et dimensions |
| TIFF | 8 bits, Deflate lossless, alpha préservé | relecture Pillow, hash et dimensions |
| JPEG | 8 bits, lossy, alpha refusé au préflight | qualité et paramètres d'encodeur enregistrés |
| WebP | 8 bits, lossy, alpha préservé | qualité, mode exact et paramètres enregistrés |
| Profondeur | 8 bits seulement | une demande 16 bits échoue avant exécution |
| Orientation | dimensions encodées et visuelles figées séparément ; pixels normalisés en amont ; tag supprimé | une orientation canonique non neutre est refusée |
| ICC | octets préservés, aucune conversion colorimétrique implicite | SHA-256 avant/après identique |
| EXIF applicatif | supprimé | relecture après encodage |
| GPS | supprimé | IFD GPS absent après encodage |
| Thumbnail EXIF | supprimé | IFD1 absent après encodage |
| Gain map HDR | supprimée, présence enregistrée | relecture : marqueurs absents du livrable |
| Résolution | écrite seulement pour une taille physique explicitement demandée | PPI relue avec tolérance 0,02 |

`batch.json` v6 enregistre ces politiques dans `delivery_spec` (v5 reste lisible et figé).
Chaque entrée conserve la
profondeur, l'ICC et les présences EXIF/GPS/thumbnail observées, avec les dimensions encodées et
les dimensions après orientation. Chaque `delivery` conserve les faits source/sortie et un statut
de vérification détaillé. La migration v3 → v4 utilise `legacy-partial` et `null` pour les faits
qui n'existaient pas : elle ne prétend pas avoir rescanné un ancien fichier. La migration v4 → v5
fait de même pour le bloc `gain_map`.

La détection v1 est JPEG uniquement : APP2 `urn:iso:std:iso:ts:21496:-1` + NUL, APP1 XMP
`hdrgm:Version`, et APP2 `MPF` + NUL (image secondaire, pas une certitude de gain map).
La politique actuelle est `strip`. La préservation d'une gain map est différée, comme le 16 bits.

Depuis AE9.4.0, la profondeur native d'un TIFF est lue dans `BitsPerSample`, pas déduite du
mode de pixels décodé. Un TIFF RGB/RGBA 16 bits ne peut donc plus passer pour une source
8 bits : le préflight et la normalisation le refusent. Ce garde-fou n'ajoute pas de traitement
ni de livraison 16 bits ; voir la [qualification couleur](color-pipeline.md).

Le mode `safe` est actuellement le seul mode nouvellement émis. Les anciennes copies PNG v1
restent lisibles sous `copy-legacy`, avec toutes les politiques détaillées marquées
`legacy-unverified`. Une option utilisateur `copy` n'est pas exposée : recopier EXIF, GPS ou
thumbnail sans contrat de confidentialité explicite serait une régression.

## Gate Pillow / libvips

Le script `scripts/benchmark_image_io.py` exécute chaque backend dans un processus séparé. Il
mesure temps mural, pic RSS, taille et hash du TIFF lossless, puis vérifie géométrie, alpha,
profondeur et identité ICC. La matrice gelée exige une grande image RGB+ICC, une RGBA et une
16 bits. Le rapport `image-io-benchmark-v1` ne possède pas de champ de gagnant : même un rapport
complet devient seulement `ready-for-human-review`.

```bash
python scripts/benchmark_image_io.py \
  --fixtures-dir /tmp/raster-io-fixtures \
  --fixture-edge 4096 --repeat 3 \
  --output /tmp/raster-image-io.json
```

Le script refuse les destinations existantes. `--overwrite-fixtures` et `--overwrite` doivent
être demandés séparément lors d'une répétition intentionnelle.

Le smoke local du 11 août 2026 valide les trois transports avec Pillow 12.3.0. `pyvips` et la
bibliothèque système libvips ne sont pas installés sur cette machine : le rapport reste donc
`incomplete`, aucune dépendance n'est ajoutée et aucun backend n'est recommandé. La décision P3
exige encore le même protocole avec libvips disponible, sur les plateformes de packaging visées,
ainsi que le travail couleur S5 avant d'activer une livraison 16 bits.

Références techniques : documentation officielle
[`tiffsave`](https://www.libvips.org/API/current/method.Image.tiffsave.html) de libvips et
documentation Pillow sur [les concepts d'image](https://pillow.readthedocs.io/en/stable/handbook/concepts.html).
