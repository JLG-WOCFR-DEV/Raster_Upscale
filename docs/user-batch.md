# Batch utilisateur

`raster-upscale batch run` traite des fichiers, dossiers et globs hors d'un corpus de
benchmark. Les entrées sont résolues, dédupliquées et triées avant toute création de dossier
ou chargement de modèle. Le préflight fige pour chaque image son chemin, son SHA-256, ses
dimensions, sa cible et sa destination.

```bash
raster-upscale batch run photos/ "imports/**/*.jpg" \
  --model lanczos --scale 4 \
  --output-root batch-runs --output-dir exports \
  --preserve-tree --on-conflict rename --progress plain
```

Les suffixes lus sont BMP, JPEG, PNG, TIFF et WebP. Les liens symboliques sont refusés. En
mode `--flatten`, deux entrées qui produiraient le même nom échouent au préflight ;
`--preserve-tree` conserve leur chemin relatif. Le livrable est actuellement un PNG nommé
`<stem><suffix>.png`, avec `-upscaled` comme suffixe par défaut.

## Exécution bornée

Une seule `ModelSession` est chargée pour le batch. Le pipeline est volontairement borné à
une image : décodage, inférence puis encodage s'enchaînent, avec une seule lane d'inférence.
Cette backpressure limite la mémoire et évite une concurrence GPU implicite. Chaque image
produit un run autonome sous `<batch>/runs/` ; sa copie de livraison est publiée atomiquement
sous `--output-dir`.

`batch.json` version 1 conserve le plan, le dtype demandé et réel, l'identité runtime, le
statut et l'historique de chaque item, ainsi que les chemins et SHA-256 du PNG canonique et du
livrable. `job.json` conserve les transitions du job. Le schéma public est
`schemas/user-batch-v1.schema.json`.

## Conflits et reprise

`--on-conflict fail|skip|rename|overwrite` est résolu au préflight. `skip` ne charge pas le
modèle si toutes les destinations existent. Une destination réservée qui devient occupée
avant publication échoue au lieu d'être écrasée silencieusement.

Après une interruption, relancer les mêmes entrées et options avec :

```bash
raster-upscale batch run photos/ "imports/**/*.jpg" \
  --model lanczos --scale 4 \
  --output-root batch-runs --output-dir exports \
  --preserve-tree --on-conflict rename \
  --resume batch-runs/BATCH --rerun-failed --retry 1
```

La reprise exige exactement le même fingerprint. Un succès n'est réutilisé qu'après
validation de `run.json` et des hashes canonique/livré. Une divergence invalide seulement
l'item concerné ; l'historique demeure dans `batch.json`. Un batch déjà `succeeded` ou
`cancelled` est terminal et ne peut pas être repris.

`--dry-run --json` expose le plan complet sans créer `--output-root`, `--output-dir`, journal
ou fichier de sortie. Avec `--json`, stdout contient uniquement l'enveloppe machine ; la
progression forcée par `--progress plain` reste sur stderr.
