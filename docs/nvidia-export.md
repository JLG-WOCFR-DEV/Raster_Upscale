# Export NVIDIA (pack RTX)

Commande lab pour préparer un dossier/ZIP à copier sur un PC **Windows + GPU NVIDIA**.

## Sur le Mac (lab)

```bash
# Pack + ZIP dans exports/
raster-upscale export nvidia

# Options
raster-upscale export nvidia --output ~/Desktop/nvidia-pack --no-zip
raster-upscale export nvidia --no-corpus          # plus léger si smoke déjà générable
raster-upscale export nvidia --no-mac-context     # sans rollup Mac
```

Sorties typiques :

- `exports/raster-upscale-nvidia-<timestamp>/`
- `exports/raster-upscale-nvidia-<timestamp>.zip`

### « Bouton »

| Fichier | Rôle |
|---------|------|
| **`START.html`** | Page locale avec gros bouton vert **Export / Test NVIDIA** |
| **`RUN_ME.ps1`** | Script PowerShell one-shot (vraie exécution) |
| **`README_NVIDIA.md`** | Mode d’emploi Windows |

## Sur le PC NVIDIA

Prérequis : Python **3.11 à 3.13** ; Python 3.14 n'est pas encore supporté.

1. Dézipper le pack.
2. Après l'installation des extras, lancer `.\scripts\rtx\install-pytorch-cuda.ps1` pour remplacer la roue PyTorch CPU de PyPI.
3. Lancer `.\scripts\rtx\rtx-4080-day.ps1` directement, ou ouvrir
   `START.html` / `RUN_ME.ps1` qui appelle ce même runbook.
4. Vérifier `doctor-rtx-4080.json` → `accelerators.cuda_available: true`.
5. Rapporter les ZIPs `evidence/rtx-4080/` vers le Mac.

Ne jamais louer de GPU.

## Après retour sur le Mac

```bash
raster-upscale bundle verify evidence/rtx-4080/realplksr-full-frame.zip
raster-upscale bundle verify evidence/rtx-4080/realplksr-tiled.zip
# puis blind A/B vs SeedVR2 sur cases communes, etc.
```

Pour déplacer l'A/B, copier le paquet `exports/rtx-4080-transfer-v1/` ou
uniquement `evaluator-package.zip`. Garder `answer-key.json` hors de cette
machine jusqu'à l'export des votes. Voir `docs/rtx-4080-transfer-v1.md`.

## Contenu du pack

- code `src/raster_upscale`
- `scripts/rtx/rtx-4080-day.ps1` et le smoke Real-PLKSR appelé par ce runbook
- `scripts/pisasr/*` (optionnel)
- corpus smoke (si présent)
- docs hardware + `engine-selection.md` (contexte classements Mac)
- `campaigns/nvidia-smoke-v1.yaml`

**Non inclus :** poids des modèles (téléchargés sur la machine cible avec acceptation de licence).
