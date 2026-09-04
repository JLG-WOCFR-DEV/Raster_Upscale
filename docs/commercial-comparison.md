# Comparaison apps commerciales (Topaz, Adobe, Upscayl…)

Protocole pour placer **Topaz Photo AI / Gigapixel / Adobe Super Resolution / Upscayl**
dans le **même lab** que SeedVR2 et Lanczos — sans claims marketing.

## Flux recommandé

```text
1. mode Lab → Challenge externe  → dossier portable inputs/ + protocol/
2. Upscale dans l'app (Topaz…)   → outputs/{case_id}.png
3. import-challenge             → session external-* + reçu vérifié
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

### 3) Import strict du challenge

Dans l’app macOS, rester en mode **Lab**, ouvrir **Challenge externe**, puis remplir la section
**Reprendre les résultats dans le Lab**. Les six champs sont obligatoires : application, version,
modèle, preset/réglages, calcul local ou cloud et espace couleur de sortie. Le sélecteur Finder
choisit ensuite le dossier racine du challenge complété.

L’app refuse un challenge ou corpus altéré, une sortie manquante/ambiguë et toute géométrie qui ne
correspond pas au cas. La session locale contient un reçu `commercial-import-v1` avec les SHA-256,
dimensions, profondeur et profil ICC détecté de chaque sortie.

La session conserve désormais une copie privée du challenge dans `challenge/` : entrées,
références et sorties originales, y compris leurs octets JPEG/TIFF/PNG. Les traitements et les
mesures de qualité lisent cette copie vérifiée. Vous pouvez déplacer ou supprimer le dossier
initial après un import réussi ; la copie conservée peut être réimportée avec les métadonnées du
reçu. Elle accompagne aussi les ZIP de preuves. Leur vérification recoupe les fichiers conservés,
le reçu et les runs, même si les chemins absolus de l’hôte d’origine ne sont plus disponibles.

Cette intégrité ne certifie pas quel logiciel a réellement produit une image : l’application,
sa version et ses réglages restent déclarés par l’opérateur. Les originaux conservés gardent
aussi leurs éventuelles métadonnées EXIF/GPS ; les profils de confidentialité du ZIP ne les
anonymisent pas. Vérifier ces images et leurs droits avant de partager une archive.

Un échec d’import ne publie aucune session partielle. Les fichiers 16 bits sont actuellement refusés
avant la création de session : le pipeline de comparaison ne sait pas encore conserver cette
précision. Les durées de copie et de calcul des métriques restent des informations d’import ;
elles n’alimentent pas les temps d’inférence du comparatif commercial.

Équivalent CLI strict :

```bash
raster-upscale import-challenge \
  --challenge exports/commercial-challenge \
  --application "Topaz Photo AI" \
  --application-version "X.Y" \
  --model-name "Standard" \
  --preset "Recover v2 · réglages exacts" \
  --execution-mode local \
  --output-color-space "sRGB IEC61966-2.1" \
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

### 5) Figer le vote avant collecte

Après `evaluation create`, utiliser `evaluation preregister` pour enregistrer localement le paquet,
la question principale, les pseudonymes d’au moins trois évaluateurs et leurs consignes. Puis
passer ce fichier à `evaluation summarize --protocol ...`. Le
[mode opératoire complet](blind-evaluation.md#evaluator-workflow) décrit la collecte et ses limites.

Le bilan `coverage.json` conserve les cas des sessions sources exclus par filtre, échec ou absence
de vue commune. Le protocole et le rapport restent exploratoires : l’horloge et l’indépendance des
participants ne sont pas attestées, et les intervalles de confiance restent à établir.

### 6) Allégation publique

Uniquement si :

- [ ] même corpus + mêmes cases  
- [ ] preset Topaz enregistré  
- [ ] mesures pertinentes séparées par axe, plus étude humaine adaptée à l’allégation (S4)
- [ ] effet, intervalles de confiance, limites, cas exclus et échecs publiés
- [ ] evidence / sessions archivés  

Voir aussi `docs/competitive-landscape.md`.

## Commandes liées

| Commande | Rôle |
|----------|------|
| `raster-upscale export commercial-challenge` | Inputs pour l'app tierce |
| `raster-upscale import-challenge` | Challenge complet → session lab + reçu rejouable |
| `raster-upscale import-session` | Import générique non strict d’un dossier de sorties |
| `raster-upscale import-result` | Une seule image |
| `raster-upscale evaluation preregister` | Protocole exploratoire local lié au paquet de vote |
| `raster-upscale evaluation summarize --protocol ...` | Contrôle de collecte, exclusions et rapport descriptif |
| `raster-upscale export nvidia` | Pack RTX Real-PLKSR |
