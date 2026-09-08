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

Une seule `ModelSession` est chargée pour le batch tant que tous les items ont le même
`model_id` que le lot. Un override d'item vers un autre moteur est enregistrable dans
`batch.json` v7 mais n'est pas exécuté dans cette tranche. Le pipeline est volontairement borné à
une image : décodage, inférence puis encodage s'enchaînent, avec une seule lane d'inférence.
Cette backpressure limite la mémoire et évite une concurrence GPU implicite. Chaque image
produit un run autonome sous `<batch>/runs/` ; son livrable dérivé est publié atomiquement
sous `--output-dir`. La politique de conflit porte uniquement sur ce livrable et ne modifie
jamais le PNG canonique.

`batch.json` version 7 conserve le plan, le dtype demandé et réel, l'identité runtime, le
statut et l'historique de chaque item, ainsi que les chemins et SHA-256 du PNG canonique et du
livrable. Chaque item porte une exécution `inherit` ou `override` hashée ; l'enveloppe
`plan_hash` ne reprend pas ces overrides. Format, qualité, profondeur, mode, profil ICC, politique EXIF, paramètres d'encodeur
et transformations sont enregistrés. La demande géométrique et sa résolution par image sont
figées séparément. Le bloc `gain_map` enregistre les marqueurs JPEG observés et la politique
`strip`. `job.json` conserve les transitions du job. Les schémas publics sont
`schemas/user-batch-v1.schema.json` et `schemas/user-batch-v2.schema.json` (historiques), puis
`schemas/user-batch-v3.schema.json` et `schemas/user-batch-v4.schema.json` (historiques), puis
`schemas/user-batch-v5.schema.json` et `schemas/user-batch-v6.schema.json` (historiques) et
`schemas/user-batch-v7.schema.json` (courant). `user-batch-v6.schema.json` reste figé et 8 bits.

## Nommage par jetons

`--name-template '{index}-{name}-{width}x{height}'` définit le nom sans extension et prend
le pas sur `--name-suffix`. Les quatre jetons autorisés sont `{name}` (nom source sans
extension), `{width}` et `{height}` (pixels finaux, après orientation et arrondi), et `{index}`
(position dans le lot trié, sur quatre chiffres au minimum). L’encodeur ajoute son extension.
Il n’y a ni expression, ni accès à un attribut, ni interpolation récursive du nom source.

Le préflight résout le nom avant toute écriture et inclut la règle dans son empreinte.
Il refuse les chemins, caractères de contrôle, noms réservés Windows, noms cachés, points
ou espaces de fin, règles de plus de 200 octets UTF-8 et noms livrés de plus de 240 octets.
Les nouveaux noms sont normalisés NFC ; les destinations du lot sont comparées sans casse
et avec normalisation Unicode. Les collisions internes au lot échouent avant exécution.
La politique de conflit existante s’applique aux fichiers déjà présents ; l’app conserve
`rename` et n’expose pas d’écrasement implicite.

Le desktop exige une prévisualisation confirmée pour tout nommage personnalisé, même à ×2/×4.
Changer la règle ou occuper sa destination invalide le plan et exige une nouvelle vérification.
Le `batch.json` v7 enregistre `name_template` et l’exécution par item ; les résultats v1–v6 restent lisibles en mémoire
sans réécrire leurs preuves. Les empreintes des anciens plans ne sont pas réinterprétées :
une exécution refusée après mise à jour doit être préparée à nouveau, pas forcée.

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
modifier silencieusement. `--item-param item-000002:sharpening=0.5` pose un overlay
explicite sur un item ; il n'entre pas dans le `plan_hash` d'enveloppe. Changer cet
overlay n'invalide que l'item concerné. `--item-geometry item-000002:scale=4`
fait de même pour le facteur 2×/4×. `--item-format item-000002:format=jpeg`
change le livrable de cet item (extension comprise) hors `plan_hash`.
`--item-model item-000002:model=mflux-seedvr2-3b` enregistre un moteur
distinct sans l'exécuter. La file macOS convertit une case Lanczos,
une case d’échelle, un sélecteur de format et une case d’autre moteur
par chemin vers le même identifiant CLI après tri
`as_posix().casefold()`.
Voir [r5-per-image-contract.md](r5-per-image-contract.md).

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

La reprise exige exactement le même fingerprint d'enveloppe. Les overlays
`--item-param`, `--item-geometry`, `--item-format` et `--item-model` n'en
font pas partie : la CLI peut omettre de les répéter ; `batch.json` garde
la destination et la géométrie déjà réécrites. L'identité source (SHA-256,
alpha, dimensions encodées, ICC) est revérifiée. Un succès n'est réutilisé
qu'après validation de `run.json` et des hashes canonique/livré. Une
divergence d'exécution invalide seulement l'item concerné ; l'historique
demeure dans `batch.json`. Un batch déjà `succeeded` ou `cancelled` est
terminal et ne peut pas être repris. L'app macOS refuse de poser de
nouveaux overlays sur une reprise.

`--dry-run --json` expose le plan complet sans créer `--output-root`, `--output-dir`, journal
ou fichier de sortie. Avec `--json`, stdout contient uniquement l'enveloppe machine ; la
progression forcée par `--progress plain` reste sur stderr.
