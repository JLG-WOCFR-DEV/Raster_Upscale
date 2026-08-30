# Comparaison apps commerciales (Topaz, Adobe, Upscayl…)

Protocole pour placer **Topaz Photo AI / Gigapixel / Adobe Super Resolution / Upscayl**
dans le **même lab** que SeedVR2 et Lanczos — sans claims marketing.

## Flux recommandé

```text
1. mode Lab → Challenge externe  → dossier portable inputs/ + protocol/
2. Upscale dans l'app (Topaz…)   → outputs/{case_id}.png
3. import-session                → session external-*
4. judge run + evaluation create → scoreboard multi-moteurs
```

### 1) Challenge pack (inputs lab)

Dans l’app macOS : passer en mode **Lab**, ouvrir **Challenge externe**, puis choisir
**Préparer le challenge externe…**. La feuille macOS choisit le dossier parent ; un nom numéroté
évite tout écrasement. Le corpus compact de huit cas est intégré à l’app.

Équivalent CLI :

```bash
# 8 cases smoke représentatifs (photo, text, portrait…)
raster-upscale export commercial-challenge --overwrite

# ou corpus scannés / matrice
raster-upscale export commercial-challenge \
  --corpus corpus/scanned-forms-v1/corpus.json \
  --case funsd-0000971160-s4-j50 \
  --output exports/topaz-funsd-s4 \
  --overwrite
```

Contenu :

- `inputs/{case_id}.png` — à ouvrir dans Topaz ;
- `outputs/` — vide, tu y déposes les résultats ;
- `protocol/corpus.json` + références — sous-corpus autonome pour la réimportation ;
- `challenge.json` — contrat `challenge-v2`, tailles cibles, noms attendus, empreintes et portée ;
- `README.md` — mode opératoire hors ligne.

Le paquet ne contient aucune image utilisateur, aucun résultat existant, aucun chemin absolu et
aucune identité de machine. Il compare la qualité des sorties uniquement. Les temps et la mémoire
restent propres à l’hôte ; aucune équité de performances Mac/RTX n’est revendiquée.

### 2) Dans Topaz (ou autre)

Pour chaque fichier dans `inputs/` :

1. Upscale **×4** (ou la géométrie indiquée dans `challenge.json`).
2. Preset **noté** (ex. Standard / High Fidelity / CG) — le noter.
3. Sauver dans `outputs/` sous **`{case_id}.png`**  
   (aussi accepté : `{case_id}_4x.png`, `{case_id}-output.png`).

### 3) Import session

```bash
raster-upscale import-session \
  --corpus exports/commercial-challenge/protocol/corpus.json \
  --results exports/commercial-challenge/outputs \
  --label "Topaz Photo AI · Standard vX" \
  --application "Topaz Photo AI" \
  --application-version "X.Y" \
  --output-root benchmarks/external-topaz
```

→ session `benchmarks/external-topaz/20…_external-topaz-…/`

### 4) Juger vs lab

```bash
# sessions lab déjà mesurées (exemples)
SEED=benchmarks/mflux-seedvr2-expanded-q8/20260804T001052Z_mflux-seedvr2-3b_619716d9
LANC=benchmarks/lanczos-expanded-mac/20260804T003154Z_lanczos_07fc2186
TOPAZ=$(ls -dt benchmarks/external-topaz/20* | head -1)

raster-upscale judge run \
  --session "$TOPAZ" \
  --session "$SEED" \
  --session "$LANC" \
  --lpips --ocr --redgradation \
  --output evaluations/commercial-vs-lab

raster-upscale evaluation create \
  --session "$TOPAZ" \
  --session "$SEED" \
  --output evaluations/blind-topaz-vs-seed \
  --overwrite
```

### 5) Claim publique

Uniquement si :

- [ ] même corpus + mêmes cases  
- [ ] preset Topaz enregistré  
- [ ] LPIPS + OCR + redgrad (+ votes humains si claim fort)  
- [ ] evidence / sessions archivés  

Voir aussi `docs/competitive-landscape.md`.

## Commandes liées

| Commande | Rôle |
|----------|------|
| `raster-upscale export commercial-challenge` | Inputs pour l'app tierce |
| `raster-upscale import-session` | Dossier de sorties → session lab |
| `raster-upscale import-result` | Une seule image |
| `raster-upscale export nvidia` | Pack RTX Real-PLKSR |
