# Raster_Upscale

**Dépôt :** [JLG-WOCFR-DEV/Raster_Upscale](https://github.com/JLG-WOCFR-DEV/Raster_Upscale)  
**Paquet Python :** `raster-upscale` · module `raster_upscale`  
**CLI :** `raster-upscale` (alias historique : `upscale-lab`)

Laboratoire local **reproductible** pour comparer des moteurs de super-résolution d’images.  
La CLI reste le contrat de référence ; l’interface macOS exécute maintenant l’upscale local,
compare avant/après, conserve jusqu’à quatre versions d’une image sur une zone synchronisée et
rouvre cette comparaison après redémarrage depuis les preuves hashées. Le zoom se complète d’un
déplacement direct ou `Espace + glisser`, synchronisé entre versions. Des zones nommées mémorisent
un centre relatif et le zoom pour retrouver un détail après redémarrage. Le mode Lab expose les
axes scalaires enregistrés sans score global. Un mode `Différences` affiche l’écart RVB à l’écran
contre la version 1, sans le transformer en métrique, et exporte la zone visible en PNG légendé via
le dialogue natif macOS. Les sorties dépassant 3 072 px de côté utilisent dans cette grille une
copie PNG éphémère et bornée ; le cache local ne modifie ni le livrable ni ses preuves. Une file
d’attente multi-image reprenable s’appuie sur les mêmes preuves. Son admission est bornée à 200
images et quatre lectures locales simultanées ; elle conserve les fichiers valides et détaille les
rejets individuellement. Le Lab peut aussi exporter, via
la feuille macOS, un diagnostic support `support-safe-v1` limité aux versions sûres, à la plateforme,
à la mémoire unifiée et aux états codifiés des moteurs. Images, chemins, identité de la machine,
variables d’environnement, secrets, poids et détails libres restent exclus ; aucun envoi n’a lieu.

Dans le Wipe, glisser hors de la poignée déplace directement l’image ; maintenir `Espace` active
visiblement la main et permet de partir aussi depuis le séparateur. `Échap` annule le geste courant.

Aucun moteur neural n’est déclaré « meilleur que Topaz » (ou équivalent) sans protocole partagé, corpus verrouillé et validation humaine.

## Utilisateur Mac, sans terminal

Ouvre l’app **Raster Upscale**. Le parcours image → destination → comparaison est décrit dans
le [guide utilisateur](docs/GUIDE_UTILISATEUR.md) : premier résultat, file d’attente, reprise,
déplacement des preuves, cache d’aperçus et modèles.

Quatre objets distincts : le **résultat** (fichier dans le dossier choisi), la **preuve**
(`.raster-upscale-evidence` à côté de cette destination), l’**aperçu** (copie écran, parfois
réduite, dans le cache de l’app) et les **poids** (écran Modèles). Oublier un raccourci n’efface
pas ces fichiers. Ne supprime pas `.raster-upscale-evidence` pour « réparer » un incident.

La CLI ci-dessous reste le contrat du laboratoire. Elle n’est pas requise pour un premier
Lanczos dans l’app.

---

## État du projet (0.5.x)

Pour reprendre le développement avec Cursor / Grok 4.6 :
[roadmap active](ROADMAP.md) (seule source de l'ordre des travaux),
[index documentation](docs/INDEX.md), puis
[handoff](HANDOFF_GROK.md) pour les contraintes et le format de remise.
Le [guide utilisateur](docs/GUIDE_UTILISATEUR.md) décrit le premier résultat sans terminal.
Le [bilan du 8 septembre 2026](docs/BILAN_APP_2026-09-08.md) et son
[relevé de validation](docs/VALIDATION_BILAN_2026-09-08.md) distinguent les acquis,
les défauts d'intégration par image et les parcours natifs restant à qualifier.

| Couche | Statut |
|--------|--------|
| Noyau benchmark + CLI | ✅ `pip install -e .` |
| Juges auto (OCR, LPIPS, redgradation, faces, campagnes) | ✅ |
| Preuves Mac SeedVR2 q8 | ✅ (générées en local ; hors git) |
| Pack NVIDIA / Real-PLKSR | ✅ `raster-upscale export nvidia` |
| Interface desktop (Tauri) | 🧪 upscale, comparaison durable de 2–4 versions et file d’attente locale reprenable sur macOS |

**Non versionné dans git (volontairement) :** poids de modèles, sessions de bench, corpus générés, evidence ZIP, environnements virtuels. Tout se régénère via scripts et docs.

---

## Installation

Python **3.11** ou **3.12** recommandé pour le cœur. Les moteurs de recherche (MFLUX, PiSA, OCR) utilisent des environnements isolés.

```bash
git clone https://github.com/JLG-WOCFR-DEV/Raster_Upscale.git
cd Raster_Upscale
python3 -m venv .venv
source .venv/bin/activate   # Windows : .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev,release]"
npm --prefix app ci
```

Ou : `scripts/bootstrap.sh` / `scripts/bootstrap.ps1`.

Sur macOS, le source gate canonique est entièrement local :

```bash
scripts/check-local.sh
```

Le dépôt n’exécute plus de GitHub Actions et ne publie rien automatiquement. Les artefacts
Python se construisent explicitement avec `scripts/release-local.sh vX.Y.Z`.

L’app macOS se lance avec `npm --prefix app run tauri dev`. Son périmètre, ses permissions
et son build local sont documentés dans [app/README.md](app/README.md). Elle conserve un pointeur
privé vers le dernier résultat mono-image et, au prochain lancement, revérifie automatiquement
ses preuves et ses SHA-256 avant de proposer sa réouverture ; aucun traitement ne repart seul.
Son comparateur offre `Adapter`, un vrai `1:1`, des paliers ou un zoom personnalisé, le pan direct
ou avec `Espace`, des vues synchronisées ou indépendantes, un mini-navigateur, un damier alpha et
une sonde locale x/y, RGBA et luminance. À 100 %, le repère est le pixel logique de l’interface ;
les pixels physiques Retina sont explicitement distingués.
L’écran **Modèles** inspecte localement les manifestes, licences, assets, runtimes, tailles et
espace du cache. Il distingue les moteurs utilisables dans l’app du catalogue de recherche du Lab ;
« Vérifier les assets » recalcule les SHA-256 verrouillés et actualise uniquement le reçu local.
Un asset macOS manquant ou corrompu dont la licence est résolue peut être téléchargé explicitement
depuis sa révision épinglée, interrompu puis repris avec une progression en octets, ou installé
depuis un fichier `safetensors` déjà présent sur ce Mac. Les deux chemins exigent l’acceptation de
la licence et contrôlent taille, format et SHA-256 avant publication atomique. Les assets d’un
modèle peuvent aussi être retirés du cache après une confirmation destructive distincte ; sources,
résultats et preuves ne sont pas touchés. Le réseau n’est ouvert que par cette acquisition demandée ;
le traitement des images et les preuves restent locaux.
Le diagnostic Lab vérifie aussi un contrôleur Python local persistant par handshake JSONL v1.
Chaque ligne est bornée à 64 Kio ; les traitements mono-image et la file d’attente passent par des
requêtes/réponses privées bornées, et une disparition inattendue est détectée puis récupérée à la
sonde suivante. Aucun PID, chemin ou environnement n’est présenté dans l’interface.
Le build macOS embarque un sidecar Python propre à l’architecture pour le cœur Lanczos, le
catalogue et les actions locales sur les modèles : l’application construite ne dépend donc pas du
`.venv` du dépôt. PyTorch et le worker MLX expérimental restent des environnements de recherche
optionnels séparés.

Optionnels :

```bash
pip install -e ".[metrics]"   # LPIPS / DISTS
pip install -e ".[face]"      # FaceNet (identité portrait)
# Windows + NVIDIA seulement, après les extras ci-dessus :
.\scripts\rtx\install-pytorch-cuda.ps1
# OCR : scripts/ocr/setup.sh  (env isolé PaddleOCR)
# SeedVR2 Mac : scripts/mflux/setup.sh
```

---

## Premiers pas

```bash
raster-upscale version
raster-upscale doctor
raster-upscale models list
raster-upscale models validate
```

`doctor` affiche Python, OS, CUDA / MPS / MLX, paquets, cache modèles et disponibilité des juges.
Avant d'intégrer un nouveau moteur, `models admission` évalue ses preuves sans modifier le
catalogue ; voir [le gate d'admission](docs/model-admission.md).

### Run de référence (Lanczos)

```bash
raster-upscale run \
  --model lanczos \
  --input chemin/image.png \
  --scale 4
```

Avec référence haute résolution (métriques connues) :

```bash
raster-upscale run \
  --model lanczos \
  --input basse-res.png \
  --reference haute-res.png \
  --target-width 1920 \
  --target-height 1080
```

### Batch utilisateur reprenable

```bash
raster-upscale batch run photos/ "imports/**/*.jpg" \
  --model lanczos --intent faithful --domain archive \
  --device cpu --dtype uint8 --scale 4 \
  --output-root batch-runs --output-dir exports \
  --preserve-tree --on-conflict rename \
  --output-format jpeg --quality 95

# Après une interruption, avec exactement les mêmes entrées et options
raster-upscale batch run photos/ "imports/**/*.jpg" \
  --model lanczos --intent faithful --domain archive \
  --device cpu --dtype uint8 --scale 4 \
  --output-root batch-runs --output-dir exports \
  --preserve-tree --on-conflict rename \
  --output-format jpeg --quality 95 \
  --resume batch-runs/BATCH --rerun-failed --retry 1
```

Le batch accepte fichiers, dossiers et globs, les trie de façon déterministe et ne charge le
modèle qu'une fois. Les PNG canoniques restent dans le store de preuves ; `--output-dir`
reçoit des livrables PNG/JPEG/WebP/TIFF dérivés, décrits et hashés. La cible exclusive peut
être un facteur, une largeur/hauteur, un côté long, des mégapixels, une taille physique avec
PPI vérifiée, ou une restauration `--restore-1x`. Détails :
[docs/user-batch.md](docs/user-batch.md). La politique explicite alpha/profondeur/ICC/EXIF/GPS
et son gate Pillow/libvips sont documentés dans
[docs/delivery-metadata.md](docs/delivery-metadata.md).
Le protocole ICC/Delta-E encore exploratoire et ses limites de précision sont documentés dans
[docs/color-pipeline.md](docs/color-pipeline.md).
Le [contrat de précision R1](docs/precision-contract.md) sépare profondeur source, espace de
travail, calcul, master et livraison ; il n'active pas encore de run native16.

Une recette explicite peut être exportée, auditée puis réimportée sans sélection silencieuse
du moteur :

```bash
raster-upscale recipe export --model lanczos --intent faithful --domain archive \
  --output recipes/archive-faithful.json
raster-upscale recipe validate recipes/archive-faithful.json
raster-upscale batch run photos/ --recipe recipes/archive-faithful.json \
  --device cpu --dtype uint8 --scale 4
```

### Corpus smoke synthétique

```bash
raster-upscale corpus generate-smoke --output corpus/smoke-v0.2
raster-upscale benchmark run \
  --corpus corpus/smoke-v0.2/corpus.json \
  --model lanczos \
  --device cpu \
  --dtype uint8

# Reprendre la même session sans recalculer les succès dont le hash est intact
raster-upscale benchmark run \
  --corpus corpus/smoke-v0.2/corpus.json \
  --model lanczos --device cpu --dtype uint8 \
  --output-root benchmarks \
  --resume benchmarks/SESSION --rerun-failed --retry 1
```

---

## Campagnes, juges, comparaisons

```bash
# Inspecter / comparer des sessions
raster-upscale session inspect chemin/session
raster-upscale session compare sessionA sessionB --metric reference_lpips_alex

# Construire le workspace visuel portable (2 à 4 sessions, sans score global)
raster-upscale session workspace \
  --session chemin/sessionA --session chemin/sessionB \
  --output comparison-workspace

# Juges automatiques multi-sessions
raster-upscale judge run \
  --session chemin/A --session chemin/B \
  --lpips --ocr --redgradation

# Campagnes YAML
raster-upscale campaign validate campaigns/degradation-matrix-v1.yaml
raster-upscale campaign run campaigns/degradation-matrix-v1.yaml --only lanczos

# Une campagne reprend son journal global et audite chaque session enfant
raster-upscale campaign run campaigns/degradation-matrix-v1.yaml \
  --only lanczos --resume evaluations/CAMPAIGN/jobs/JOB/job.json --rerun-failed
```

Le workspace permet grille, séparation, différence, zoom/pan synchronisé, 100 %, ROI,
filtres et export JSON/PNG. Son contrat et ses limites sont détaillés dans
[docs/comparison-workspace.md](docs/comparison-workspace.md).

Chaque nouveau run produit aussi `artifacts/postprocess.json` : géométrie, alpha, ICC,
clipping RGB encodé, redégradation et raccords de tuiles y restent des observations séparées,
sans seuil ni badge pass/fail. Voir [docs/postprocess-guardrails.md](docs/postprocess-guardrails.md).

### Pack pour PC NVIDIA (RTX)

```bash
raster-upscale export nvidia
# → exports/…/START.html  (bouton « Export / Test NVIDIA »)
# → RUN_ME.ps1 sur Windows + CUDA
```

### Comparer Topaz / Adobe / Upscayl (même protocole)

```bash
raster-upscale export commercial-challenge --overwrite
# Upscaler les fichiers de inputs/ dans l’app tierce → outputs/{case_id}.png
raster-upscale import-session \
  --corpus exports/commercial-challenge/protocol/corpus.json \
  --results exports/commercial-challenge/outputs \
  --label "Topaz Photo AI · preset X" \
  --application "Topaz Photo AI"
```

Dans l’app macOS, le même paquet autonome se prépare via **Lab → Challenge externe**. Il contient
huit cas synthétiques verrouillés et leurs références, jamais vos images ou des chemins absolus.
La comparaison porte sur la qualité des sorties ; les performances restent propres à chaque hôte.

Détails : [docs/commercial-comparison.md](docs/commercial-comparison.md).

### Formulaires scannés (FUNSD EN, XFUND FR)

```bash
raster-upscale corpus import-funsd --overwrite --limit 12
raster-upscale corpus import-xfund-fr --overwrite --limit 8
```

Docs : [scanned-forms-v1](docs/scanned-forms-v1.md) · [scanned-forms-fr-v1](docs/scanned-forms-fr-v1.md).

---

## Sélection de moteur (preuves Mac)

Mesures locales (SeedVR2 3B **q8** vs Lanczos), synthétique + scans réels :

| Besoin | Préférer |
|--------|----------|
| Look / LPIPS / portraits | **SeedVR2 q8** |
| OCR document ~×2 (dégât léger) | **Lanczos** |
| OCR document ~×4 (dégât fort) | **SeedVR2 q8** |
| Fidélité cycle LR / anti-hallucination | **Lanczos** |
| Débit sans GPU neural | **Lanczos** |

Guide : [docs/engine-selection.md](docs/engine-selection.md)  
Positionnement marché (honnête, sans claim Topaz) : [docs/competitive-landscape.md](docs/competitive-landscape.md)  
Juges auto : [docs/lab-auto-judges.md](docs/lab-auto-judges.md)

---

## Variables d’environnement (extrait)

| Variable | Rôle |
|----------|------|
| `RASTER_UPSCALE_MFLUX_PYTHON` | Python de l’env MFLUX SeedVR2 |
| `RASTER_UPSCALE_OCR_PYTHON` | Python de l’env PaddleOCR |
| `RASTER_UPSCALE_OCR_LANG` | `en` / `fr` |
| `RASTER_UPSCALE_ENABLE_LPIPS` | `1` pour LPIPS à l’inférence |
| `RASTER_UPSCALE_ENABLE_OCR` | `1` pour OCR à l’inférence |
| `RASTER_UPSCALE_ANNOTATIONS` | Dossier d’annotations GT (FUNSD/XFUND) |

---

## Documentation

| Doc | Contenu |
|-----|---------|
| [docs/architecture.md](docs/architecture.md) | Architecture |
| [docs/CLI_REFERENCE.md](docs/CLI_REFERENCE.md) | Référence CLI générée depuis le code |
| [docs/backend-qualification.md](docs/backend-qualification.md) | Backends, providers et bakeoff portable |
| [docs/benchmark-v0.md](docs/benchmark-v0.md) | Protocole benchmark |
| [docs/worker-protocol.md](docs/worker-protocol.md) | Workers isolés |
| [docs/evidence-bundles.md](docs/evidence-bundles.md) | Evidence ZIP |
| [docs/schema-versioning.md](docs/schema-versioning.md) | Schémas JSON et migrations |
| [docs/machine-contract.md](docs/machine-contract.md) | Sorties machine et événements JSONL |
| [docs/preflight.md](docs/preflight.md) | Préflight hashé et `--dry-run` |
| [docs/conflict-policy.md](docs/conflict-policy.md) | Conflits, overwrite et confirmation |
| [docs/user-batch.md](docs/user-batch.md) | Batch utilisateur, sorties et reprise |
| [docs/recipes.md](docs/recipes.md) | Intentions, domaines et recettes versionnées |
| [docs/ranking-contract.md](docs/ranking-contract.md) | Source de vérité et règles des classements automatiques |
| [docs/metric-registry.md](docs/metric-registry.md) | Axes, profils, intervalles et front de Pareto |
| [docs/evaluator-manifests.md](docs/evaluator-manifests.md) | Versions, poids et statut des évaluateurs |
| [docs/blind-evaluation.md](docs/blind-evaluation.md) | A/B à l’aveugle |
| [docs/cross-device-comparison.md](docs/cross-device-comparison.md) | Comparaison qualité Mac/RTX sans mélanger les performances |
| [docs/nvidia-export.md](docs/nvidia-export.md) | Pack RTX |
| [docs/mflux-setup.md](docs/mflux-setup.md) | SeedVR2 sur Apple Silicon |
| [STATUS.md](STATUS.md) / [ROADMAP.md](ROADMAP.md) | État & feuille de route |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Contributions |

---

## Licence

Code : **Apache-2.0** (voir [LICENSE](LICENSE)).  
Poids de modèles, datasets FUNSD/XFUND et assets tiers : **licences séparées** — ne jamais les confondre avec celle du code.  
Pas de redistribution commerciale des sous-ensembles FUNSD sans relecture des termes amont.

---

## Contribution

1. Dépendances du cœur légères.  
2. Pas d’import de dépôts de recherche dans l’env core.  
3. Manifeste avant nouvel adaptateur / worker.  
4. Licences code / checkpoint / base model **séparées**.  
5. Preuves par famille de contenu, pas une seule jolie image.  

---

## Historique de nommage

| Avant | Maintenant |
|-------|------------|
| Repo / produit | **Raster_Upscale** |
| Paquet PyPI / install | `raster-upscale` |
| Module Python | `raster_upscale` |
| CLI | `raster-upscale` |
| Alias CLI (compat) | `upscale-lab` |
| Ancien libellé docs | « Upscale Lab » |

```bash
# Après pull d’une ancienne install :
pip install -e ".[dev]"
raster-upscale version
```
