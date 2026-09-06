# Handoff Grok — Upscale Lab 0.5.0 (historique)

> Archive conservée lors du relais du 6 septembre 2026. **Ne pas exécuter ses anciennes
> priorités.** L'interface macOS existe désormais. Point d'entrée actif :
> [HANDOFF_GROK.md](../../HANDOFF_GROK.md).

> **État au 15 août 2026.** Ce handoff conserve le contexte de reprise 0.5.0, mais ses
> missions matérielles initiales ne sont plus l'état courant. Le smoke Real-PLKSR BF16 sur
> RTX 4080 a réussi et les parcours Mac SeedVR2 ont été exécutés. Utiliser `STATUS.md` pour
> les faits actuels et `docs/NEXT_GOAL_LUNA_SOL.md` pour le prochain goal LUNA/SOL.

## 1. Mission

Construire progressivement une application locale et open source de super-résolution/restauration d’images, avec une qualité potentiellement supérieure aux solutions propriétaires sur des familles de contenu ciblées.

Le projet ne cherche pas encore à reproduire une interface de type Topaz. Il construit d’abord un **laboratoire reproductible** capable de répondre objectivement à quatre questions :

1. quel moteur est le plus fidèle à la source ;
2. quel moteur produit le meilleur détail perçu ;
3. quels artefacts ou hallucinations il introduit ;
4. quel coût matériel, temporel et juridique il impose.

Le positionnement à conserver est :

> Upscaling local, reproductible et contrôlable, avec mesure de fidélité, distinction entre information reconstruite et information plausible, et exécution hors ligne.

Ne pas reformuler le projet en « clone de Topaz meilleur partout ». Topaz n’est pas requis dans le benchmark v0. Les résultats externes pourront être importés plus tard, sans créer de dépendance au logiciel propriétaire.

---

## 2. Ordre de vérité non négociable

```text
qualité mesurée
→ sélection des moteurs
→ portage/optimisation matérielle
→ hybridation et garde-fous
→ interface produit
```

Conséquences :

- pas de GUI Tauri/React avant les premiers classements stables ;
- pas de port MLX/Core ML de plusieurs modèles avant leur sélection sur CUDA ;
- pas de best-of-n avant d’avoir validé qu’un scorer ne récompense pas l’invention séduisante ;
- pas de nouveau modèle parce qu’il est récent ou populaire ;
- aucune affirmation « meilleur que Topaz » sans protocole nommé, corpus verrouillé et préférence humaine stable ;
- aucune licence déduite de la seule licence du dépôt : code, checkpoints, modèles de base et actifs externes sont distincts ;
- **aucune dépense** : pas de GPU loué, pas de cloud payant, pas d'API payante. CUDA uniquement sur le RTX 4080 local, et seulement à la fin.

---

## 3. État exact du projet

### Version actuelle

```text
Upscale Lab 0.5.0
Python core: >=3.11,<3.14
Licence du cœur: Apache-2.0
Interface: CLI uniquement
Poids distribués: aucun
Résultats neuronaux: smokes matériels documentés; aucune allégation générale de qualité
```

### Ce qui fonctionne réellement dans l’environnement de release CPU

- package installable et CLI multiplateforme ;
- manifestes de modèles stricts et versionnés ;
- exécution unitaire et batch ;
- modèle Lanczos déterministe ;
- workers externes one-shot et persistants ;
- une seule charge du modèle par session de benchmark ;
- corpus smoke synthétique déterministe ;
- huit familles de contenu et quatre sentinelles techniques ;
- traitement plein cadre avant extraction des ROI ;
- rapports HTML individuels et agrégés ;
- JSON/CSV, hashes, timings, mémoire et environnement ;
- import de résultat externe unitaire ;
- cache de checkpoints avec acceptation de licence, taille et SHA-256 ;
- adapter Spandrel et tiling contexte/cœur ;
- diagnostic résiduel de coutures ;
- diagnostics RGB encodé, luminance, chrominance et écrêtage ;
- bridge PiSA-SR CUDA persistant ;
- worker MFLUX SeedVR2 3B persistant ;
- évaluation A/B aveugle statique ;
- export et agrégation de votes ;
- bundles de preuves ZIP vérifiés et sans poids ;
- rejet des archives falsifiées ou à chemins dangereux.

### Limites de l’environnement de release d’origine

L’environnement de release d'origine était Linux x86-64 avec PyTorch CPU. Il ne disposait
ni de CUDA ni de MLX. La liste ci-dessous est historique ; les exécutions actuelles sont dans
`STATUS.md` :

- de sortie Real-PLKSR réelle ;
- de sortie PiSA-SR réelle ;
- de sortie SeedVR2 réelle ;
- de timing ou pic VRAM RTX 4080 ;
- de mesure mémoire unifiée M4 ;
- de classement humain significatif entre moteurs neuronaux.

Ne jamais présenter les tests avec les workers de référence comme une preuve de qualité d’upscale. Ils valident uniquement le transport et les schémas.

---

## 4. Architecture utile

```text
CLI Typer
│
├── corpus/
│   ├── génération synthétique déterministe
│   ├── recettes de dégradation
│   └── manifestes, hashes et ROI
│
├── benchmark/
│   ├── session commune
│   ├── exécution plein cadre
│   ├── extraction ROI post-inférence
│   ├── métriques
│   └── rapport HTML / JSON / CSV
│
├── adapters/
│   ├── Lanczos
│   ├── Spandrel
│   └── workers externes
│
├── workers/
│   ├── PiSA-SR CUDA
│   ├── MFLUX SeedVR2 MLX
│   └── fixtures de protocole
│
├── models/
│   ├── cache administré
│   ├── provenance
│   └── licence + SHA-256
│
├── evaluation/
│   ├── planning A/B aveugle
│   ├── UI HTML statique
│   ├── answer key séparée
│   └── agrégation des votes
│
└── bundles/
    ├── audit de session
    ├── redaction structurée
    ├── manifeste de fichiers
    ├── ZIP vérifié
    └── extraction sûre
```

### Contrat d’un moteur

Le cœur conserve la normalisation des images, la géométrie cible, les runs, les métriques et les rapports. Un adapter doit se limiter à :

```text
availability
→ load
→ infer
→ unload
```

Les dépôts de recherche incompatibles restent dans des environnements Python isolés et communiquent par JSON/JSONL. Ne pas fusionner les dépendances PiSA-SR, MFLUX et du cœur dans un environnement unique.

---

## 5. Fichiers à lire en premier

| Fichier | Rôle |
|---|---|
| `README.md` | commandes et périmètre public |
| `STATUS.md` | état réellement validé et limites |
| `ROADMAP.md` | jalons et ordre d’exécution |
| `docs/architecture.md` | architecture du laboratoire |
| `docs/benchmark-v0.md` | protocole de corpus et benchmark |
| `docs/worker-protocol.md` | protocoles worker v1/v2 |
| `docs/model-licensing.md` | séparation des licences |
| `docs/diagnostics-0.4.md` | coutures et couleur |
| `docs/blind-evaluation.md` | A/B aveugle et votes |
| `docs/evidence-bundles.md` | transfert vérifié des runs matériels |
| `docs/pisasr-setup.md` | environnement PiSA-SR CUDA |
| `docs/mflux-setup.md` | environnement SeedVR2/MLX |
| `src/raster_upscale/runs/orchestrator.py` | cycle d’un run |
| `src/raster_upscale/benchmark/runner.py` | cycle d’une session |
| `src/raster_upscale/adapters/external.py` | transport des workers persistants |
| `src/raster_upscale/adapters/spandrel.py` | Real-PLKSR et tiling |
| `src/raster_upscale/workers/pisasr_persistent.py` | bridge PiSA-SR |
| `src/raster_upscale/workers/mflux_seedvr2_persistent.py` | bridge SeedVR2 |
| `src/raster_upscale/evaluation/builder.py` | génération du protocole A/B |
| `src/raster_upscale/bundles/archive.py` | audit et archive de preuve |

---

## 6. Modèles et règles de licence

### Real-PLKSR

Slot actuellement prêt :

```text
model id: realplksr-nomos-webphoto-4x
checkpoint: 4xNomosWebPhoto_RealPLKSR.safetensors
runtime: Spandrel
scale natif: ×4
licence checkpoint enregistrée: CC-BY-4.0
```

Le téléchargement est soumis à acceptation explicite de la licence et vérification SHA-256.

### PiSA-SR

```text
model id: pisasr
upstream revision: 9c76e12e261d1980148738a0cff41e5e27d18c9f
runtime: Python 3.10 / CUDA / worker persistant
mode produit potentiel: fidélité pixel ↔ reconstruction sémantique
```

Bloquants juridiques avant distribution :

- hash et licence exacte du checkpoint PiSA ;
- révision/hash et conditions du modèle SD 2.1 local ;
- dépendances/actifs auxiliaires réellement chargés.

Le code Apache-2.0 du dépôt ne suffit pas à déclarer l’ensemble distribuable.

### MFLUX SeedVR2 3B

```text
model id: mflux-seedvr2-3b
mflux pin: 0.18.0
runtime: MLX / Apple Silicon
modes prévus: non quantifié et 8 bits
```

Les actifs téléchargés par MFLUX/Hugging Face ne sont pas encore gérés par le cache Upscale Lab. Il faut enregistrer les révisions exactes, fichiers, tailles, hashes et licences après la première exécution réelle.

### Modèles exclus ou différés

- SUPIR : hors cœur permissif à cause de sa restriction non commerciale ;
- HYPIR : hors cœur permissif pour la même raison ;
- OSEDiff : seulement si PiSA-SR ne le remplace pas ou s’il gagne une famille mesurée ;
- VOSR : second lot, après stabilisation du protocole et résultats matériels ;
- DiffBIR : filet de compatibilité éventuel, pas priorité qualité ;
- HAT : candidat fidèle plus lourd, second lot ;
- Core ML/ANE/port MLX maison : après sélection, jamais avant.

---

## 7. Corpus et évaluation

### Familles du corpus

1. photo propre ;
2. téléphone/JPEG dégradé ;
3. portrait/visage ;
4. texte/UI/document ;
5. illustration/anime/line art ;
6. archive/scan/grain ;
7. image déjà agrandie ou suraccentuée ;
8. image IA/CGI/rendu 3D.

Le corpus smoke est une validation d’infrastructure. Pour une conclusion produit, conserver trois niveaux :

```text
smoke technique
→ développement visible
→ validation verrouillée non utilisée pour régler les presets
```

### Questions humaines séparées

- fidélité à la source ;
- détail perçu ;
- absence d’artefacts ;
- préférence d’export globale.

Ne jamais fusionner automatiquement ces questions en un score unique. Une sortie peut gagner le détail et perdre la fidélité.

### A/B aveugle

Le viewer n’intègre aucun nom de modèle. Distribuer `evaluator-package.zip`, qui exclut physiquement `answer-key.json`; conserver la clé séparée jusqu’à la fin des votes.

```bash
raster-upscale evaluation create \
  --session SESSION_A \
  --session SESSION_B \
  --output evaluations/A-vs-B

raster-upscale evaluation validate evaluations/A-vs-B
```

Après export des votes :

```bash
raster-upscale evaluation summarize \
  --evaluation evaluations/A-vs-B \
  --votes votes/01.json \
  --votes votes/02.json \
  --output evaluations/A-vs-B-summary
```

Le score actuel est descriptif : victoires + moitié des égalités. Il n’implique aucune significativité statistique.

---

## 8. Mission RTX 4080 — Real-PLKSR exécuté, vérification externe ouverte

### Installation du cœur

```powershell
cd raster-upscale
python -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -e ".[dev,spandrel,metrics]"
.\scripts\rtx\install-pytorch-cuda.ps1
.\.venv\Scripts\python -m raster_upscale doctor --require-cuda
.\.venv\Scripts\python -m raster_upscale models validate
```

Vérifier impérativement que `doctor` voit CUDA et la RTX 4080.

### Exécution Real-PLKSR

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\rtx\rtx-4080-day.ps1 -SkipPiSA
```

Le script doit produire :

```text
benchmarks/rtx-4080/realplksr-smoke/full-frame/SESSION/
benchmarks/rtx-4080/realplksr-smoke/tiled/SESSION/
evidence/rtx-4080/realplksr-full-frame.zip
evidence/rtx-4080/realplksr-tiled.zip
evaluations/rtx-4080/realplksr-full-vs-tiled/index.html
```

### Critères d’acceptation Real-PLKSR

- les deux sessions terminent sans erreur ;
- le modèle n’est chargé qu’une fois dans chaque session ;
- les dimensions de sortie sont exactes ;
- `technical-alpha` conserve un alpha cohérent ;
- le run tiled déclare ses frontières ;
- le diagnostic de coutures produit une carte et des métriques ;
- les deux bundles passent `raster-upscale bundle verify` sur une autre machine ;
- l’évaluation full-frame/tiled est remplie avant lecture de l’answer key ;
- aucun seuil de couture n’est proclamé « bon » avant comparaison visuelle.

### En cas d’échec

Conserver le run échoué et le traceback. Créer un bundle avec :

```powershell
raster-upscale bundle create \
  --session SESSION_EN_ECHEC \
  --output evidence/failure.zip \
  --allow-incomplete
```

Corriger d’abord :

1. installation CUDA/PyTorch ;
2. disponibilité Spandrel ;
3. détection du checkpoint ;
4. dtype BF16 (le descripteur PLKSR testé refuse FP16) ;
5. OOM plein cadre ;
6. géométrie des tuiles ;
7. transport alpha/couleur.

Ne pas masquer un OOM en diminuant arbitrairement la taille de toutes les images sans enregistrer le changement.

---

## 9. Deuxième mission Grok — Mac mini M4 24 Go

```bash
cd raster-upscale
chmod +x scripts/mflux/setup.sh scripts/mflux/run-smoke.sh
./scripts/mflux/setup.sh
export RASTER_UPSCALE_MFLUX_PYTHON="$PWD/.venvs/mflux-seedvr2/bin/python"
./scripts/mflux/run-smoke.sh
```

Attendus :

```text
benchmarks/mflux-seedvr2-smoke/SESSION/
evidence/mflux-seedvr2-smoke/mflux-seedvr2-3b.zip
```

### Critères d’acceptation SeedVR2

- plateforme `arm64`/Apple Silicon détectée ;
- MFLUX exactement en 0.18.0, sauf dérogation documentée ;
- un seul chargement du modèle pour les deux cas ;
- pic mémoire MLX enregistré si l’API le permet ;
- correction de taille finale explicitement enregistrée si appliquée ;
- bundle vérifiable sur la machine Windows/Linux ;
- provenance complète des actifs téléchargés archivée séparément.

Après le run non quantifié, mesurer le mode 8 bits dans une session séparée. Ne pas mélanger les deux configurations dans un même identifiant de session.

---

## 10. Troisième mission Grok — PiSA-SR

Installer l’environnement isolé selon `docs/pisasr-setup.md`, puis définir :

```powershell
$env:RASTER_UPSCALE_PISASR_PYTHON = "C:\...\python.exe"
$env:RASTER_UPSCALE_PISASR_REPO = "C:\...\PiSA-SR"
$env:RASTER_UPSCALE_PISASR_SD21 = "C:\...\stable-diffusion-2-1-base"
$env:RASTER_UPSCALE_PISASR_CHECKPOINT = "C:\...\pisa_sr.pkl"
```

Exécuter :

```powershell
.\scripts\pisasr\run-smoke.ps1
```

### Critères d’acceptation PiSA-SR

- révision Git exacte vérifiée ;
- modèle chargé une fois, deux images traitées ;
- paramètres `lambda_pix=1.0` et `lambda_sem=1.0` enregistrés ;
- correction couleur enregistrée ;
- temps interne et pic VRAM présents ;
- pas de modification silencieuse du prompt ou des tailles de tuiles ;
- bundle `pisasr-balanced.zip` vérifiable ;
- checkpoint et SD 2.1 identifiés par hashes avant toute redistribution.

Ensuite seulement, lancer une petite grille de contrôle, par exemple :

```text
pixel 0.8 / semantic 0.6
pixel 1.0 / semantic 1.0
pixel 1.2 / semantic 0.8
```

Chaque configuration doit être une session distincte. Utiliser l’A/B aveugle pour déterminer si les curseurs apportent une préférence stable.

---

## 11. Collecte et transfert des preuves

Chaque session matérielle doit être auditée et empaquetée :

```bash
raster-upscale bundle audit SESSION
raster-upscale bundle create --session SESSION --output evidence/SESSION.zip
raster-upscale bundle verify evidence/SESSION.zip
```

Le bundle contient les images, métriques, manifests et logs, mais pas les poids. Les chemins structurés absolus sont redacted par défaut. Les logs libres peuvent toujours contenir des chemins locaux.

Pour examiner un bundle reçu :

```bash
raster-upscale bundle extract \
  --bundle evidence/SESSION.zip \
  --output imported/SESSION
```

Ne jamais se contenter de captures d’écran ou d’un résumé verbal. Le bundle vérifié est la
source structurée du run et prouve sa cohérence interne ; son origine exige en plus une
empreinte transférée séparément, une signature ou une attestation indépendante.

---

## 12. Prochaine décision après les runs

Après réception des bundles :

1. vérifier les archives ;
2. comparer dimensions, hashes, environnements, temps et mémoire ;
3. inspecter les rapports et les ROI ;
4. corriger les erreurs de transport avant la qualité ;
5. créer une A/B commune sur les cas réussis ;
6. recueillir au moins plusieurs votes aveugles ;
7. classer par famille et par question ;
8. décider si OSEDiff ou un autre modèle apporte une valeur mesurable.

La décision des slots produit reste hypothétique :

| Slot | Critère |
|---|---|
| Rapide | latence, mémoire, absence de diffusion |
| Fidèle | cohérence source, faible invention |
| Qualité | compromis humain entre fidélité, détail et artefacts |
| Mac natif | qualité et coût réellement mesurés sur M4 |
| Max | multi-step ou multi-candidat permissif, seulement après validation |
| Visage/texte | spécialistes dédiés, pas moteur général forcé |

---

## 13. Travaux interdits pendant la reprise

Ne pas :

- commencer Tauri, React ou un design system ;
- ajouter OSEDiff, VOSR, DiffBIR et HAT simultanément ;
- entraîner un modèle ;
- porter PiSA-SR vers MLX ;
- ajouter MANIQA/CLIPIQA comme arbitre unique ;
- réinjecter globalement les hautes fréquences de la source ;
- déclarer un score de coutures comme seuil universel ;
- supprimer les runs échoués ;
- intégrer des checkpoints de provenance ou licence imprécise ;
- publier des poids dans les bundles de preuves ;
- appeler « benchmark Topaz » une comparaison sans version, modèle et réglages nommés.

---

## 14. Style de code et contraintes produit futures

### Cœur actuel

- Python typé ;
- Pydantic strict avec `extra="forbid"` ;
- erreurs explicites ;
- chemins confinés aux répertoires déclarés ;
- hashes et provenance avant commodité ;
- tests sans dépendre de CUDA/MLX ;
- workers réels simulés par fixtures uniquement pour la logique de transport.

### Interface future, seulement après sélection

- Tauri 2 ;
- React + Vite ;
- npm ;
- Base UI ;
- StyleX ;
- mode clair/sombre ;
- esthétique sobre de type shadcn, sans dégradés décoratifs ni « AI slop » ;
- oxlint, oxfmt et React Doctor ;
- queue, comparaison avant/après, batch, presets et gestion de modèles.

---

## 15. Validation locale avant modification

Depuis le dépôt :

```bash
python -m compileall -q src tests
PYTHONPATH=src pytest -q
PYTHONPATH=src python -m raster_upscale models validate
PYTHONPATH=src python -m raster_upscale --help
```

Après modification :

1. incrémenter la version si un artefact de release est produit ;
2. construire le wheel ;
3. l’installer hors du répertoire source ;
4. exécuter au moins un run et un benchmark depuis le wheel installé ;
5. valider une évaluation A/B ;
6. créer, vérifier et extraire un bundle ;
7. vérifier les liens locaux des rapports HTML ;
8. documenter honnêtement ce qui n’a pas été exécuté.

---

## 16. Prompt de reprise historique

Ce prompt est remplacé par celui de `docs/NEXT_GOAL_LUNA_SOL.md`.

```text
Tu reprends Upscale Lab 0.5.0, un laboratoire local et reproductible de super-résolution. Lis d’abord HANDOFF_GROK.md, STATUS.md, ROADMAP.md, docs/benchmark-v0.md, docs/worker-protocol.md, docs/blind-evaluation.md et docs/evidence-bundles.md.

Priorité absolue : exécuter les parcours matériels déjà préparés, pas ajouter de nouveaux modèles ni commencer la GUI.

Ordre :
1. valider le dépôt et les tests ;
2. exécuter scripts/rtx/realplksr-smoke.ps1 sur la RTX 4080 ;
3. vérifier et conserver les bundles full-frame/tiled ;
4. compléter l’A/B aveugle full-frame/tiled avant d’ouvrir l’answer key ;
5. exécuter scripts/mflux/run-smoke.sh sur le Mac mini M4 24 Go ;
6. archiver les versions et actifs MFLUX/SeedVR2 exacts ;
7. exécuter scripts/pisasr/run-smoke.ps1 après résolution des chemins, hashes et licences ;
8. créer une première comparaison A/B inter-moteurs sur les cas communs ;
9. corriger les incompatibilités réelles avant tout nouvel adapter.

Ne revendique aucun résultat que les bundles et rapports ne prouvent pas. Ne distribue aucun poids. Ne confonds pas licence du code, du checkpoint et du modèle de base. Ne commence ni Tauri/React, ni MLX custom, ni best-of-n.

À chaque correction : ajoute un test CPU lorsque possible, conserve les runs échoués, mets à jour STATUS/ROADMAP et fournis les commandes exactes ainsi que les preuves produites.
```

---

## 17. Définition d’une reprise réussie

La reprise est réussie lorsque :

- Real-PLKSR a produit deux bundles vérifiés sur RTX 4080 ;
- SeedVR2 a produit un bundle vérifié sur M4 ;
- PiSA-SR a produit un bundle vérifié ou un diagnostic d’échec reproductible ;
- les modèles ont au moins un cas commun exploitable ;
- une évaluation A/B aveugle a été remplie ;
- les résultats sont séparés par fidélité, détail et artefacts ;
- les licences et hashes non résolus sont explicitement listés ;
- aucune nouvelle couche produit n’a été construite avant cette décision.
