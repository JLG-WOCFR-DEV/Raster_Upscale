# Releases Python locales

La validation et la construction d’une release s’exécutent uniquement sur la machine du
propriétaire. Aucun push de branche ou de tag ne déclenche un job distant, et le dépôt ne
contient plus de workflow GitHub Actions ni de configuration Dependabot.

## Source gate local

Le contrôle canonique est :

```bash
scripts/check-local.sh
```

Sur macOS, le script sélectionne `.venv/bin/python` par défaut, puis exécute `pip check`,
Ruff, le slice mypy strict, les quatre générateurs en mode `--check`, Pytest avec couverture
et le smoke du scoreboard. Le skip APFS lié aux noms Unicode normalisés est autorisé seulement
sur Darwin et reste nommé explicitement.

L’interpréteur peut être remplacé sans modifier le script :

```bash
RASTER_UPSCALE_PYTHON=/chemin/vers/python scripts/check-local.sh
```

## Construction d’artefacts

Installer d’abord les extras locaux :

```bash
python -m pip install -e '.[dev,release]'
```

Puis construire une release correspondant exactement à la version du paquet :

```bash
scripts/release-local.sh v0.5.0
```

Le script :

1. refuse un worktree Git sale et un répertoire de sortie non vide ;
2. exécute le source gate local complet ;
3. vérifie `vX.Y.Z` contre `project.version` et `raster_upscale.__version__` ;
4. construit une seule fois un wheel universel et un sdist ;
5. installe le wheel dans un répertoire temporaire hors du checkout ;
6. vérifie les douze manifestes depuis ce wheel ;
7. dérive `SHA256SUMS`, `release-manifest.json` et `release-validation.md` des deux artefacts ;
8. revérifie localement les SHA-256 avec `shasum`.

La sortie par défaut est `dist/local-X.Y.Z/`, ignorée par Git. Un second argument permet de
choisir un autre répertoire vide. Le script ne crée ni tag, ni commit, ni release GitHub et ne
publie rien. Toute diffusion ultérieure reste une action manuelle séparée qui exige une décision
explicite du propriétaire.
