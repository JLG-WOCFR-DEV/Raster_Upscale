# Batch utilisateur

`raster-upscale batch run` traite des fichiers, dossiers et globs hors d'un corpus de
benchmark. Les entrées sont résolues, dédupliquées et triées avant toute création de dossier
ou chargement de modèle. Le préflight fige pour chaque image son chemin, son SHA-256, ses
dimensions, sa cible et sa destination.

```bash
raster-upscale batch run photos/ "imports/**/*.jpg" \
  --model lanczos --intent faithful --domain archive --scale 4 \
  --output-root batch-runs --output-dir exports \
  --preserve-tree --on-conflict rename --progress plain \
  --output-format jpeg --quality 95
```

Les suffixes lus sont BMP, JPEG, PNG, TIFF et WebP. Les liens symboliques sont refusés. En
mode `--flatten`, deux entrées qui produiraient le même nom échouent au préflight ;
`--preserve-tree` conserve leur chemin relatif. `--output-format png|jpeg|webp|tiff` fixe
l'extension ; JPEG et WebP acceptent `--quality` (95 par défaut). Le suffixe de nom vaut
`-upscaled` par défaut.

## Exécution bornée

Une seule `ModelSession` est chargée pour le batch. Le pipeline est volontairement borné à
une image : décodage, inférence puis encodage s'enchaînent, avec une seule lane d'inférence.
Cette backpressure limite la mémoire et évite une concurrence GPU implicite. Chaque image
produit un run autonome sous `<batch>/runs/` ; son livrable dérivé est publié atomiquement
sous `--output-dir`. La politique de conflit porte uniquement sur ce livrable et ne modifie
jamais le PNG canonique.

`batch.json` version 5 conserve le plan, le dtype demandé et réel, l'identité runtime, le
statut et l'historique de chaque item, ainsi que les chemins et SHA-256 du PNG canonique et du
livrable. Format, qualité, profondeur, mode, profil ICC, politique EXIF, paramètres d'encodeur
et transformations sont enregistrés. La demande géométrique et sa résolution par image sont
figées séparément. Le bloc `gain_map` enregistre les marqueurs JPEG observés et la politique
`strip`. `job.json` conserve les transitions du job. Les schémas publics sont
`schemas/user-batch-v1.schema.json` et `schemas/user-batch-v2.schema.json` (historiques), puis
`schemas/user-batch-v3.schema.json` et `schemas/user-batch-v4.schema.json` (historiques), puis
`schemas/user-batch-v5.schema.json` (courant).

## Cibles géométriques

Une seule famille de cible est acceptée par commande :

- `--scale N` multiplie les deux dimensions ; sans cible, sa valeur explicite par défaut est 4 ;
- `--width W` ou `--height H` fixe un axe et préserve le ratio dans la limite de l'arrondi au
  pixel entier ; les deux ensemble imposent les dimensions exactes et peuvent changer le ratio ;
- `--long-edge N` fixe le côté le plus long en préservant le ratio ;
- `--megapixels N` vise une aire en pixels en préservant le ratio ;
- `--physical-width W` et/ou `--physical-height H`, avec `--physical-unit in|cm|mm` et
  `--ppi N`, convertissent la taille d'impression en pixels ;
- `--restore-1x` conserve les dimensions pixel de la source pour une passe de restauration.

La règle d'arrondi est `nearest-ties-to-even`. Pour chaque image, le record contient dimensions
source/cible, facteurs effectifs X/Y, ratios, mégapixels réels, règle appliquée et, le cas
échéant, taille physique demandée et réellement obtenue après arrondi. Une largeur et une
hauteur exactes ne sont donc jamais présentées comme une conservation implicite du ratio.

Une taille physique écrit et relit la résolution dans le livrable PNG, JPEG ou TIFF ; WebP est
refusé pour ce mode, faute de PPI vérifiable dans le contrat actuel. Un moteur qui ne déclare
pas les tailles arbitraires n'accepte que ses facteurs natifs exacts : le préflight refuse les
autres géométries avant tout chargement de poids.

Le modèle seul ne constitue plus une intention implicite. Sans `--recipe`, le batch résout
`--intent` (défaut `restore`) et `--domain` (défaut `photo`) en recette versionnée. Une recette
importée fournit modèle, intention, domaine et paramètres exacts ; `--param` ne peut pas la
modifier silencieusement. Voir [recipes.md](recipes.md).

La livraison actuelle reste volontairement 8 bits. Elle ne réalise aucune conversion
colorimétrique, conserve le profil ICC du PNG canonique et supprime l'EXIF applicatif. Une
demande 16 bits est refusée jusqu'à validation du pipeline couleur S5 ; le programme n'étend
pas artificiellement des valeurs 8 bits pour afficher un badge 16 bits.
Les dimensions encodées et visuelles après orientation, l'ICC, l'EXIF, le GPS et le thumbnail
de chaque entrée sont figés séparément. Le livrable sûr exige des pixels déjà normalisés, retire
orientation/EXIF/GPS/thumbnail, et enregistre les faits avant/après plutôt qu'un simple libellé
« metadata stripped ». Voir [delivery-metadata.md](delivery-metadata.md).

## Conflits et reprise

`--on-conflict fail|skip|rename|overwrite` est résolu au préflight. `skip` ne charge pas le
modèle si toutes les destinations existent. Une destination réservée qui devient occupée
avant publication échoue au lieu d'être écrasée silencieusement.

Après une interruption, relancer les mêmes entrées et options avec :

```bash
raster-upscale batch run photos/ "imports/**/*.jpg" \
  --model lanczos --intent faithful --domain archive --scale 4 \
  --output-root batch-runs --output-dir exports \
  --preserve-tree --on-conflict rename \
  --output-format jpeg --quality 95 \
  --resume batch-runs/BATCH --rerun-failed --retry 1
```

Pour ne retenter qu’un échec précis, remplacer `--rerun-failed` par
`--rerun-item item-000002`. L’option est répétable et les autres items gardent leur état durable.

La reprise exige exactement le même fingerprint. Un succès n'est réutilisé qu'après
validation de `run.json` et des hashes canonique/livré. Une divergence invalide seulement
l'item concerné ; l'historique demeure dans `batch.json`. Un batch déjà `succeeded` ou
`cancelled` est terminal et ne peut pas être repris.

`--dry-run --json` expose le plan complet sans créer `--output-root`, `--output-dir`, journal
ou fichier de sortie. Avec `--json`, stdout contient uniquement l'enveloppe machine ; la
progression forcée par `--progress plain` reste sur stderr.
