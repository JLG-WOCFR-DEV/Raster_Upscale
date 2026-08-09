# Provenance et qualification

`run.json` et `session.json` v3 distinguent une exécution réussie d'une preuve reproductible.
`reproducibility_status` vaut `qualified` uniquement quand tous les éléments requis ont été
résolus après chargement.

Le reçu `provenance` contient :

- le code moteur, avec source, révision réellement résolue et SHA-256 de fichier ou d'arbre ;
- chaque checkpoint, base model, VAE ou tokenizer déclaré et effectivement utilisé ;
- le hash attendu, le hash observé, la taille et le résultat de vérification ;
- un fingerprint canonique de l'environnement du contrôleur ;
- pour un worker externe, un fingerprint distinct de son Python et de ses packages.

Une révision flottante (`main`, `latest`), un asset requis absent, un hash divergent ou un
fingerprint worker manquant produit `unqualified` avec des raisons stables. Cela n'empêche pas
un essai exploratoire. Pour un benchmark destiné à un classement officiel :

```bash
raster-upscale benchmark run \
  --corpus corpus/smoke-v0.2/corpus.json \
  --model lanczos \
  --device cpu \
  --dtype uint8 \
  --require-qualified
```

Le gate est évalué après le chargement, car un préflight sans chargement ne peut pas prouver quel
snapshot un moteur a réellement ouvert. En cas de refus, `session.json` reste publié avec le reçu
et les raisons, mais aucune case n'est exécutée.

Les anciens runs/sessions migrent vers v3 comme `unqualified`. Ils ne deviennent qualifiés
qu'après un replay : une migration de schéma ne reconstitue jamais une preuve manquante.
