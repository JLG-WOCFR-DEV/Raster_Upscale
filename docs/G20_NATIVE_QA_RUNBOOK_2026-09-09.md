# Runbook G20 — QA native du paquet G19

G20 exige des **gestes dans le `.app`**, pas Playwright, pas `tauri dev`,
pas un test Rust seul. Une session du 10 septembre a ouvert le paquet et le
panneau fichiers, sans livrer les sources synthétiques : voir
[G20_NATIVE_QA_2026-09-10.md](G20_NATIVE_QA_2026-09-10.md). Ne pas cocher G20
sans les captures et hashes du rendu.

Paquet à ouvrir (reçu [G19](G19_BUILD_RECEIPT_2026-09-09.md)) :

```text
/Volumes/Dev/Code/ChatGPT-Upscale_Lab/app/src-tauri/target/release/bundle/macos/Raster Upscale.app
```

Vérifier avant tout clic :

- SHA-256 du binaire app `553ddb2a9fcc0d025d9020e78d43062e21ef19993cd3ddee7ca4f04801afb262`
- `CDHash` app `37e506efec9e3a2dc1d8ad8da12d3939d576b4cc`
- `codesign --verify --deep --strict` sur ce chemin

Ne pas ouvrir `npm run tauri:dev`. Ne pas installer de poids. Rester en
mode **Simple**, moteur Lanczos.

## Préparer deux sources identifiables

Dossier de travail hors du dépôt, par exemple `~/Desktop/g20-qa-2026-09-10/`
(préparé le 10 septembre ; hashes dans [G20_NATIVE_QA_2026-09-10.md](G20_NATIVE_QA_2026-09-10.md)).
Destination des livrables : un sous-dossier vide `out-8bit/` puis `out-16bit/`.

Garde la fenêtre **au premier plan** jusqu’à la confirmation du panneau. Une
capture ou un autre overlay annule le NSOpenPanel. Sur cet hôte le panneau
affiche **Open** / **Cancel** (anglais) même si l’app est en français.

### 8 bits (PNG 160×120, aplats)

```bash
.venv/bin/python - <<'PY'
from pathlib import Path
from PIL import Image
out = Path.home() / "Desktop/g20-qa-2026-09-10"
out.mkdir(parents=True, exist_ok=True)
im = Image.new("RGB", (160, 120), (18, 36, 72))
im.putpixel((0, 0), (255, 0, 0))
im.putpixel((159, 119), (0, 255, 0))
path = out / "g20-8bit-160x120.png"
im.save(path)
print(path)
PY
shasum -a 256 ~/Desktop/g20-qa-2026-09-10/g20-8bit-160x120.png
```

Noter le SHA-256 **avant** ouverture de l’app. L’original ne doit pas changer
après le rendu.

### 16 bits (TIFF uint16 admissible)

```bash
.venv/bin/python - <<'PY'
from pathlib import Path
import numpy as np
from raster_upscale.color.chart import profile_bytes
from raster_upscale.image.native import Native16Image
from raster_upscale.image.tiff16 import write_tiff16

out = Path.home() / "Desktop/g20-qa-2026-09-10"
pixels = np.zeros((120, 160, 4), dtype=np.uint16)
pixels[..., 0] = 257
pixels[..., 1] = 32769
pixels[..., 2] = 65535
pixels[..., 3] = 65535
pixels[0, 0] = (65535, 0, 0, 65535)
path = out / "g20-16bit-160x120.tif"
write_tiff16(path, Native16Image(pixels, profile_bytes("display-p3")), bigtiff=False, byteorder=">")
print(path)
PY
shasum -a 256 ~/Desktop/g20-qa-2026-09-10/g20-16bit-160x120.tif
```

## Parcours 8 bits

1. `open` le `.app` identifié. Si Gatekeeper bloque une signature ad hoc :
   clic droit → Ouvrir, une fois. Noter le dialogue ; ce n’est pas une
   notarisation.
2. Guide premier lancement : **Déposer ma première image** ou passer.
3. Mode **Simple**. Déposer `g20-8bit-160x120.png` (zone
   « Déposer ou choisir une image à agrandir ») ou **Ajouter**.
4. Profil fidèle / photo, facteur **2×**, format **PNG**, destination
   `out-8bit/`. **Préparer l’upscale** puis lancer.
5. Attendre **Upscale terminé**. Comparer (glisser ; **Espace** puis glisser).
   L’aperçu est 8 bits.
6. **Finder** sur le livrable. Nom attendu du type
   `g20-8bit-160x120-upscaled-2x.png` (suffixe global `-upscaled-{scale}x`).
7. Captures : écran source chargée ; écran préparation ; comparaison ;
   Finder sur le fichier.
8. Mesurer le résultat :

```bash
sips -g pixelWidth -g pixelHeight -g format ~/Desktop/g20-qa-2026-09-10/out-8bit/g20-8bit-160x120-upscaled-2x.png
shasum -a 256 ~/Desktop/g20-qa-2026-09-10/out-8bit/g20-8bit-160x120-upscaled-2x.png
shasum -a 256 ~/Desktop/g20-qa-2026-09-10/g20-8bit-160x120.png   # inchangé
ls ~/Desktop/g20-qa-2026-09-10/out-8bit/.raster-upscale-evidence
```

Attendu : **320 × 240**, PNG 8 bits (source 160×120 ×2).
La preuve est dans `.raster-upscale-evidence` **à côté** de la destination,
pas un cache à vider.

## Parcours TIFF16

1. Nouvelle destination vide `out-16bit/`.
2. Déposer `g20-16bit-160x120.tif`. L’UI doit annoncer une source 16 bits,
   Lanczos native16, JPEG/WebP refusés, SeedVR2 refusé.
3. Facteur 2×, format **PNG** ou **TIFF**, lancer.
4. Le comparateur et la sonde restent un **aperçu écran 8 bits** ; le master
   est 16 bits. Capturer ce libellé.
5. Relire le livrable avec l’outil natif du dépôt, pas Aperçu seul :

```bash
.venv/bin/python - <<'PY'
from pathlib import Path
from raster_upscale.image.png16 import read_png16
from raster_upscale.image.tiff16 import read_tiff16
# Ajuster le chemin réellement livré.
root = Path.home() / "Desktop/g20-qa-2026-09-10/out-16bit"
cands = list(root.glob("g20-16bit-160x120-upscaled-2x.*"))
print("deliveries", cands)
for path in cands:
    img = read_png16(path) if path.suffix.lower() == ".png" else read_tiff16(path)
    print(path.name, img.pixels.shape, img.pixels.dtype)
PY
```

Attendu : dimensions **240 × 320** selon convention rangée/colonne du
tableau natif (hauteur 240, largeur 320), dtype uint16. Noter hash du
fichier et de la source TIFF inchangée.

## Après fermeture

1. Quitter par le menu macOS de l’app (pas un kill).
2. `pgrep -fl 'Raster Upscale|raster-upscale-sidecar'` : rien.
3. Relancer le même `.app` : pas de **Réparer et vérifier**. Rouvrir
   l’historique / dernière comparaison : dimensions et preuves toujours là.
4. Ranger les captures dans un dossier local (hors git si binaires lourds)
   et coller hashes + chemins dans la remise G20.

## Ce qui ne ferme pas G20

- `npx playwright test`
- `cargo test … lanczos_native16`
- smoke sidecar de `build-sidecar.sh`
- une capture unique sans geste dépôt → lancer → fichier relu
