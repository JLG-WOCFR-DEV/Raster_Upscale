# Releases Python immuables

La publication est volontairement séparée du développement courant. Un push de tag `vX.Y.Z`
déclenche `.github/workflows/release.yml`; aucun job ne publie sur PyPI et aucun tag n'est créé
par le workflow.

## Précondition d'administration

Avant le premier tag, un administrateur du dépôt doit activer **Immutable releases** dans les
réglages GitHub du dépôt (Settings → Releases). Ce réglage externe est obligatoire : une fois
la release publiée, GitHub verrouille alors ses assets et son tag. Le workflow refuse déjà de
remplacer une release existante, mais il ne tente pas de modifier ce réglage d'administration.

Vérification en lecture seule avec un token disposant de `Administration: read` :

```bash
gh api \
  -H 'X-GitHub-Api-Version: 2026-03-10' \
  repos/JLG-WOCFR-DEV/Raster_Upscale/immutable-releases
```

La réponse doit contenir `"enabled": true` avant tout tag de release.

## Contrat du workflow

Pour un tag, le workflow :

1. vérifie `vX.Y.Z` contre `project.version` et `raster_upscale.__version__` ;
2. vérifie que le tag pointe exactement sur `GITHUB_SHA` et qu'aucune release ne porte ce tag ;
3. rejoue Ruff, Pytest avec la gate de couverture et `pip check` ;
4. construit une seule fois un wheel universel et un sdist ;
5. installe le wheel dans un répertoire temporaire hors du checkout ;
6. vérifie les douze manifestes depuis ce wheel ;
7. dérive `SHA256SUMS`, `release-manifest.json` et `release-validation.md` des deux artefacts ;
8. produit une attestation de provenance GitHub, puis crée la release avec `--verify-tag`.

Le manifeste fixe version, tag, commit, noms, tailles et SHA-256. Toute archive supplémentaire,
mal nommée ou dont le `METADATA`/`PKG-INFO` diverge est refusée. La concurrence est sérialisée
par tag et une release existante fait échouer le job au lieu d'être éditée.

Les actions tierces sont pinnées par SHA complet. Dependabot peut proposer leurs mises à jour,
qui doivent conserver le commentaire de version et passer `tests/test_release_workflow.py`.

## Validation locale sans publication

```bash
python -m pip install -e '.[dev,release]'
python -m build --outdir /tmp/raster-upscale-dist
python scripts/release/prepare.py \
  --tag v0.5.0 \
  --dist /tmp/raster-upscale-dist
```

Ce test ne crée ni tag ni release. Le tag réel ne doit être poussé qu'après validation de toutes
les gates scientifiques et produit applicables ; automatiser l'artefact ne constitue pas une
autorisation de publication.
