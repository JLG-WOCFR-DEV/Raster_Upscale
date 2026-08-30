# Gestionnaire de modèles

Le gestionnaire est un registre local curaté, pas une marketplace. Il rend explicites les
conditions nécessaires à l'exécution d'un modèle et ne télécharge ni ne charge implicitement
un poids communautaire.

## États de readiness

`models list --json` et `models show MODEL --json` exposent un objet `readiness` conforme à
`schemas/model-readiness-v1.schema.json` :

- `installed` signifie que tous les assets requis sont présents dans le cache géré ;
- `verified` signifie qu'ils correspondent à leur manifeste pinné ;
- `runtime-ready` exige en plus un runtime disponible et des licences résolues ;
- `missing-assets`, `licence-unresolved` et `runtime-unavailable` donnent les causes
  indépendantes d'un état non prêt.

Chaque asset conserve son rôle (`checkpoint`, `base-model`, `vae`, `tokenizer` ou `other`),
sa taille, sa source et sa révision, son format de sérialisation, sa décision de confiance et
sa licence. Les licences du code, des poids, des bases, du VAE, du tokenizer et des données
sont présentées séparément.

La vue rapide peut réutiliser un reçu si le hash attendu, la taille et le timestamp nanoseconde
du fichier concordent. Cette optimisation n'est pas une frontière de sécurité : `models
verify` et tout chemin d'exécution recalculent le SHA-256 complet des assets requis.

## Installation et vérification

Un checkpoint simple pinné peut être acquis avec :

```bash
raster-upscale models fetch MODEL --accept-license LICENCE
raster-upscale models install MODEL --file checkpoint.safetensors --accept-license LICENCE
```

Un pipeline multi-assets s'installe fichier par fichier :

```bash
raster-upscale models fetch-asset MODEL ASSET_ID \
  --accept-license LICENCE --progress jsonl --json
raster-upscale models install-asset MODEL ASSET_ID \
  --file asset.safetensors --accept-license LICENCE
raster-upscale models verify MODEL
raster-upscale models path MODEL
```

L'acceptation porte sur l'acquisition locale de l'asset nommé ; elle ne remplace pas la lecture
de la licence et ne vaut pas avis juridique. L'installation vérifie taille, SHA-256 et en-tête
`safetensors`, écrit par remplacement atomique, puis crée un reçu par asset. Un pipeline
incomplet ou corrompu est refusé avant le démarrage du worker.

## Téléchargements reprenables

`models fetch` et `models fetch-asset` conservent un fichier `.part` et une petite métadonnée liée
au modèle, à l'asset, à l'URL, au hash, à la taille et à l'ETag. La tentative suivante utilise
`Range` et `If-Range` quand le
serveur le permet. `--restart` supprime l'état partiel ; la réponse est rejetée si sa plage,
sa taille, sa limite de téléchargement ou son hash ne concordent pas.

Pour un dépôt Hugging Face, le gestionnaire ne suit pas une branche mouvante : il construit l'URL
du fichier depuis le dépôt, la révision immuable et le nom épinglés dans le manifeste. Une
redirection finale doit rester en HTTPS. La progression machine est exprimée en octets avec temps
écoulé et ETA explicitement estimée. `SIGINT` conserve la partie valide ; taille, limite dure,
SHA-256 et en-tête Safetensors doivent tous être conformes avant le remplacement atomique.

Dans l'app macOS, ce réseau n'est ouvert qu'après clic sur `Télécharger et vérifier` et acceptation
exacte de la licence. `Interrompre` arrête le processus local ; `Reprendre le téléchargement`
réutilise la partie validée. Le traitement des images reste local et les poids ne sont jamais
inclus dans un evidence bundle.
