# Finition SeedVR2 à taille constante — Lab uniquement

[Contrat préalable](../../../docs/preregistrations/2026-09-25-seedvr2-finish.md).
Utilise les sorties A existantes et vérifiées du premier pilote, sans relancer
SeedVR2. Mêmes poids SDXL locaux, environnement isolé `creative-detail`.

```sh
# Smoke synthétique 1024², finition F puis VAE seul V.
PYTHONPATH=. .venv/bin/python scripts/creative_detail/seedvr2_finish/run.py \
  --smoke --execute --output output/seedvr2-finish-smoke-v1

# Quatre F puis quatre V. Omettre --execute pour préparer seulement le plan.
PYTHONPATH=. .venv/bin/python scripts/creative_detail/seedvr2_finish/run.py \
  --execute --output output/seedvr2-finish-pilot-v1

# Seulement après les huit succès ; quatre comparaisons F/A, aucun témoin V affiché.
PYTHONPATH=. .venv/bin/python scripts/creative_detail/seedvr2_finish/build_reader.py \
  --campaign output/seedvr2-finish-pilot-v1 \
  --previous output/creative-detail-pilot-v1 \
  --corpus corpus/creative-detail-public-v1/corpus.json \
  --output output/seedvr2-finish-readers-v1
```

Les dossiers de destination doivent être absents. Les commandes ne téléchargent
rien, ne reprennent pas automatiquement et n'effacent aucun run. Un plan préparé
sans exécution doit être conservé ; utiliser un autre nouveau dossier pour calculer.
Le worker et le manifeste sont externes au catalogue de l'app. CUDA est un chemin
déclaré, pas une qualification Windows acquise.

Servir uniquement `reader-1`, jamais son parent `operator-only`. Le lecteur
réutilise le template validé, stocke un brouillon sous un nouvel identifiant
d'étude et exporte le JSON de quatre votes. Import :

```sh
PYTHONPATH=. .venv/bin/python scripts/creative_detail/import_votes.py \
  --votes <export.json> \
  --study output/seedvr2-finish-readers-v1/reader-1/study.json \
  --ledger output/seedvr2-finish-readers-v1/operator-only/votes
```

Les images FEI restent locales. Aucun ZIP, envoi d'image à Grok, vote inventé ou
admission automatique. Les témoins VAE sont conservés pour le diagnostic ; aucune
métrique entre F et la sortie SeedVR2 ne constitue une vérité terrain de fidélité.
