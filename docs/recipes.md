# Intentions et recettes

Une recette transforme un choix humain explicite en plan vérifiable. Elle ne détecte pas le
contenu, ne choisit pas un moteur et ne prétend pas recommander un preset.

```bash
raster-upscale recipe export \
  --model lanczos --intent faithful --domain archive \
  --output recipes/archive-faithful.json
raster-upscale recipe validate recipes/archive-faithful.json
```

Les intentions sont :

- `faithful` : accepte uniquement un moteur déclaré déterministe ;
- `restore` : accepte un moteur déterministe ou de restauration convolutionnelle ;
- `creative-experimental` : autorise explicitement l'invention et reste toujours
  expérimentale.

Les domaines sont `photo`, `portrait`, `document-text`, `illustration-screen` et `archive`.
Le domaine doit être déclaré par le manifeste du modèle. Une absence de domaine est un refus,
pas une supposition de compatibilité.

## Contrat v1

`schemas/upscale-recipe-v1.schema.json` couvre l'intention, le domaine, le modèle, le SHA-256
du manifeste, les paramètres résolus, la classe de comportement, les passes et avertissements.
`recipe_hash` est recalculé à la lecture. Le resolver local reconstruit ensuite la recette à
partir du manifeste installé et exige l'égalité exacte ; modifier un paramètre puis recalculer
seulement le JSON ne contourne donc pas le contrat de domaine ou de risque.

La table de comportement est explicite et fermée : Lanczos est déterministe, les familles
convolutionnelles sont de restauration, et les familles diffusion intégrées sont génératives.
Une famille inconnue est `unverified` et ne peut être exécutée que sous
`creative-experimental`.

## Réversibilité du créatif

Une recette générative ou non vérifiée contient deux passes visibles :

1. un intermédiaire fidèle Lanczos à la géométrie cible ;
2. la sortie du modèle sélectionné, avec `invention_allowed: true`.

Le run conserve l'intermédiaire sous `artifacts/faithful-intermediate.png`, avec son hash et
son profil ICC dans `run.json`. La sortie du modèle et le livrable dérivé restent deux autres
artefacts : aucun n'écrase l'alternative fidèle.

Toutes les recettes créatives portent `qualification_status: experimental` et
`recommendation_status: not-evaluated`. Les recettes non créatives restent `unqualified` tant
que les gates scientifiques par domaine ne les ont pas qualifiées. J7 fournit donc un contrat
et une UX scriptable, pas une recommandation commerciale anticipée.

## Import dans un batch

```bash
raster-upscale batch run images/ \
  --recipe recipes/archive-faithful.json \
  --device cpu --dtype uint8 --scale 4 \
  --output-root batch-runs --output-dir outputs
```

Avec `--recipe`, `--model`, `--intent` et `--domain` peuvent seulement confirmer les mêmes
valeurs ; toute divergence échoue. `--param` est refusé pour éviter une recette affichée qui
ne serait pas la recette exécutée. Le préflight et chaque run conservent le `recipe_hash`.
