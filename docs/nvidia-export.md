# Export NVIDIA (pack RTX)

Commande lab pour préparer un dossier/ZIP à copier sur un PC **Windows + GPU NVIDIA**.

## Sur le Mac (lab)

```bash
# Pack + ZIP dans exports/
upscale-lab export nvidia

# Options
upscale-lab export nvidia --output ~/Desktop/nvidia-pack --no-zip
upscale-lab export nvidia --no-corpus          # plus léger si smoke déjà générable
upscale-lab export nvidia --no-mac-context     # sans rollup Mac
```

Sorties typiques :

- `exports/upscale-lab-nvidia-<timestamp>/`
- `exports/upscale-lab-nvidia-<timestamp>.zip`

### « Bouton »

| Fichier | Rôle |
|---------|------|
| **`START.html`** | Page locale avec gros bouton vert **Export / Test NVIDIA** |
| **`RUN_ME.ps1`** | Script PowerShell one-shot (vraie exécution) |
| **`README_NVIDIA.md`** | Mode d’emploi Windows |

## Sur le PC NVIDIA

1. Dézipper le pack.
2. Ouvrir `START.html` ou lancer `RUN_ME.ps1`.
3. Vérifier `doctor-nvidia.json` → `accelerators.cuda_available: true`.
4. Laisser finir Real-PLKSR full + tiled.
5. Rapporter les ZIPs `evidence/realplksr-smoke/` vers le Mac.

## Après retour sur le Mac

```bash
upscale-lab bundle verify evidence/realplksr-smoke/realplksr-full-frame.zip
upscale-lab bundle verify evidence/realplksr-smoke/realplksr-tiled.zip
# puis blind A/B vs SeedVR2 sur cases communes, etc.
```

## Contenu du pack

- code `src/upscale_lab`
- `scripts/rtx/realplksr-smoke.ps1`
- `scripts/pisasr/*` (optionnel)
- corpus smoke (si présent)
- docs hardware + `engine-selection.md` (contexte classements Mac)
- `campaigns/nvidia-smoke-v1.yaml`

**Non inclus :** poids des modèles (téléchargés sur la machine cible avec acceptation de licence).
