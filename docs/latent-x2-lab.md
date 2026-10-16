# Prototype Lab — agrandissement latent ×2

Prototype de recherche externe : ni moteur admis ni nouveau profil dans l'app.
Le point d'entrée est `scripts/latent_x2/run.py`. Il charge un manifeste externe,
puis réutilise les sessions, workers persistants, empreintes, métriques et
comparateurs du laboratoire. Aucune dépendance de diffusion n'est ajoutée au cœur.

[Premier résultat du 20 septembre](benchmarks/2026-09-20-latent-x2.md) : exécution
Mac réussie, défauts de fidélité, pas d'admission produit. Windows reste à exécuter.

[Suite du 25 septembre : détails créatifs](ROADMAP_CREATIVE_DETAIL_2026-09-25.md).
Le premier essai synthétique ne juge pas l'intérêt d'inventer des cils ou des
textures de peau sur de vrais portraits ; ce prototype devient un témoin de la
nouvelle évaluation.

## Pipeline et limites

`image RGB → VAE basse résolution → diffusion d'agrandissement ×2 → décodage`.
Le modèle est `stabilityai/sd-x2-latent-upscaler`, à la révision
`416b1f2c11d0abe15a73e2f30c697c408dfdb2a9`. C'est un agrandisseur par diffusion
conditionné par l'image encodée, pas un générateur de scène à partir d'un prompt.
Il n'est pas équivalent au petit réseau d'interpolation H3 suivi d'une seconde
passe d'un autre générateur. Il ne transforme pas les latents de SeedVR2.

- ×2 exact ; RGB ; dimensions source ≥64 et multiples de 8.
- Bordure droite/basse répliquée au multiple de 32 pour le UNet, puis seule cette
  bordure retirée à ×2. Pas de redimensionnement correctif ; dimensions vérifiées.
- 20 étapes, prompt vide, guidance 0 dans le protocole initial ; seed CPU
  enregistrée. Une seed commune ne garantit pas l'identité des pixels Mac/CUDA.
- MPS fp32 sur Apple Silicon ; CUDA fp32/fp16 pour Windows/NVIDIA.
  Pas de repli CPU, pas de promesse Windows AMD/Intel ni Mac Intel.
- Pas de tiling, pas de traitement 16 bits, pas de réglage de « créativité ».
  Un fichier trop grand peut dépasser la mémoire ; commencer avec le corpus indiqué.
- Invention de texture, changement de lettres/visage possibles : examiner
  séparément fidélité, qualité perçue et cohérence. Pour l'intention créative,
  une texture inventée peut être un bénéfice ; le seul écart pixel ne tranche pas.

## Assets et licences

13 fichiers, environ 2,32 Go, configurations et tokenizer compris. Toutes leurs
tailles et empreintes SHA-256 figurent dans le manifeste. Les poids sont uniquement
en safetensors. Le parent vérifie le checkpoint UNet ; le worker revérifie tout le
pipeline avant de le charger. Un fichier corrompu est refusé, sans réparation
silencieuse. `prepare.py --download` est une acquisition explicite distincte.

Diffusers : Apache-2.0. Poids, VAE, encodeur et tokenizer : termes Open RAIL++
déclarés sur la fiche du modèle, enregistrés séparément du code. Le prototype
ne les redistribue pas ; `redistributable: false` est une décision conservatrice
du projet, pas une conclusion juridique sur la licence. La fiche README épinglée
est conservée parmi les assets. L'admission et les droits de distribution ne sont
pas validés par cet essai.

L'inférence utilise `local_files_only=True` et le mode hors ligne Hugging Face.
Ce n'est pas une isolation réseau au niveau OS : le protocole existant ne fournit
pas ce mécanisme sur Windows. Aucune image n'est transmise à un service.

## Installation isolée

Depuis la racine du dépôt, avec Python 3.12 :

```bash
python3.12 -m venv .venvs/sd-latent-x2
.venvs/sd-latent-x2/bin/python -m pip install -r scripts/latent_x2/requirements.txt
.venvs/sd-latent-x2/bin/python -m pip install -e .
.venv/bin/python scripts/latent_x2/prepare.py --model-dir .cache/sd-latent-x2 --download
```

Vérification sans réseau : même dernière commande sans `--download`.
Sous Windows, utiliser `py -3.12`, puis `.venvs\sd-latent-x2\Scripts\python.exe`.
Le PyTorch installé doit annoncer `torch.cuda.is_available() == True` sur la RTX
locale. Ne pas considérer le simple import des modules comme un test GPU réussi.

## Comparaison Mac préenregistrée

Le corpus doit déjà exister. Le runner vérifie ses empreintes et refuse les cas
non ×2 avant de charger un modèle. Le dossier de sortie doit être nouveau.

```bash
export RASTER_UPSCALE_MFLUX_PYTHON="$PWD/.venvs/mflux-seedvr2/bin/python"
.venv/bin/python scripts/latent_x2/run.py \
  --corpus corpus/degradation-distribution-v1/corpus.json \
  --case clean-photo-01-s2-sevmoderate-m1 \
  --case portrait-01-s2-sevmoderate-m1 \
  --case text-ui-document-01-s2-sevmoderate-m1 \
  --output-root benchmarks/latent-x2-new-comparison \
  --model-dir .cache/sd-latent-x2 \
  --worker-python .venvs/sd-latent-x2/bin/python \
  --device mps --dtype fp32 --steps 20 --seed 2026092001 \
  --model lanczos --model sd-latent-x2 --model mflux-seedvr2-3b
```

Ajouter `--dry-run` pour valider les cas sans créer de sortie ni lancer d'inférence.
SeedVR2 utilise ses assets déjà installés dans le cache du projet ; aucune
acquisition n'est faite par ce runner. Sa correction de couleurs amont est conservée.

Pour Windows : mêmes corpus et seed, `--device cuda --dtype fp32`, chemin Windows
du worker, bras `lanczos` et `sd-latent-x2`. Le comparateur MLX est réservé au Mac.
Une comparaison contre SeedVR2 CUDA demanderait son propre worker validé.

Chaque session conserve `session.json`, les `run.json`, sorties, métriques et
reçus. `comparison.json` référence les sessions et conserve une éventuelle erreur.
Il ne transforme pas une exécution réussie en conclusion qualité.

```bash
.venv/bin/raster-upscale session workspace \
  --session CHEMIN_SESSION_LANCZOS \
  --session CHEMIN_SESSION_LATENT \
  --session CHEMIN_SESSION_SEEDVR2 \
  --output output/latent-x2-comparison
```

## Qualification

Voir le [préenregistrement](preregistrations/2026-09-20-latent-x2.md).
Le premier corpus est synthétique : PSNR/SSIM et inspection servent à détecter
les défauts, pas à conclure sur les photos réelles. OCR/identité et votes humains
restent nécessaires. Pas de score global ni d'affirmation « meilleur que SeedVR2 ».

La mémoire MPS courante n'est pas un pic ; le reçu la distingue des mesures RSS
du processus. Les temps ponctuels incluent les particularités de cet hôte et
ne constituent pas une comparaison de performance qualifiée entre plateformes.
