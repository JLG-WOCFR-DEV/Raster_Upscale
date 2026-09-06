# Contrat de précision — AE9.4.4 / R1

Ce document fige les couches de précision **avant** d'activer un run native16. Il ne
remplace pas le garde 8 bits des parcours `run`/batch/livraisons, n'ajoute aucun
réglage GUI et ne transforme pas `request.dtype` en preuve de conservation des
échantillons.

Implémentation : `src/raster_upscale/contracts/precision.py`.
Schéma : `schemas/precision-admission-v1.schema.json`.

## Cinq couches distinctes

| Couche | Question | Exemples | Ce que ce n'est pas |
| --- | --- | --- | --- |
| Profondeur source | Combien de bits par échantillon **dans le fichier** ? | `uint8`, `uint16` | Le dtype neuronal (`fp16`, `bf16`, `uint8`) |
| Espace de travail | Dans quel domaine le filtre calcule-t-il ? | `profile-encoded`, `profile-linear-rgb` | Une conversion vers un profil cible |
| Précision de calcul | Quel arithmétique est utilisé ? | Pillow uint8 Lanczos, float32 planaire, tenseur neural | La profondeur du master |
| Profondeur du master | Quel encodage a le PNG/TIFF canonique du run ? | PNG uint8 aujourd'hui ; PNG/TIFF uint16 prévu en R2 | Un aperçu écran |
| Profondeur de livraison | Que peut-on dériver du master ? | PNG/JPEG/WebP/TIFF 8 bits ; PNG/TIFF 16 bits lossless plus tard | JPEG/WebP 16 bits |

`precision_status` d'un run continue de dire si le **dtype neuronal demandé/réel**
est vérifié. Ce n'est pas une conservation native16.

## Matrice réelle

| Chemin | Moteurs | Source | Calcul | Master | Livraison | Exécution |
| --- | --- | --- | --- | --- | --- | --- |
| `production-eight-bit` | Lanczos, SeedVR2, Real-PLKSR | uint8 (≤8 bits) | Pillow uint8 ou tenseur neural | PNG uint8 | PNG/JPEG/WebP/TIFF 8 bits | **active** |
| `export-native16` | commande CLI, pas un run | uint16 PNG/TIFF | float32 planaire ± TRC ICC | PNG+TIFF uint16 | lossless only | **active**, hors run/Bibliothèque |
| `lanczos-native16` | Lanczos uniquement | uint16 PNG/TIFF | float32 planaire ± TRC ICC | PNG/TIFF uint16 | PNG/TIFF ; JPEG/WebP refusés | **contrat R2**, pas câblé |

Limites native16 inchangées : 16 777 216 pixels, 256 MiB/fichier, ICC ≤ 4 MiB,
gris/RGB ± alpha, profils matrice/TRC pour le mode linéaire. RAW, DNG, HEIC, CMYK,
piles et LUT complexes restent hors contrat. Un worker IA n'est pas admis sur une
entrée uint16. Aucun repli 16→8 silencieux.

## Compatibilité des documents existants

- **Recettes v1 :** inchangées. La précision pixel n'est **pas** un champ de recette,
  pour ne pas casser les hashes. L'identité d'exécution combine `recipe_hash`,
  `requested_dtype` et `precision_identity_sha256`.
- **Runs v6 :** inchangés, `extra=forbid`. Un ancien run 8 bits reste lisible. Un
  dtype `bf16`/`fp16`/`uint8` ne signifie pas des pixels 16 bits. Un champ
  `pixel_encoding` / `native16` est rejeté, pas migré.
- **Caches runtime :** leurs `key_fields` portent encore le dtype neuronal. R2 doit
  ajouter l'identité de précision **avant** d'activer Lanczos native16, sinon uint8
  et uint16 partageraient la même clé.
- **Livraisons v1 :** `bit_depth: 8` reste littéral. Élargir PNG/TIFF à 16 bits est
  un bump de schéma R2, pas un relâchement silencieux de `Literal[8]`.
- **Reçus `native16-conversion` :** document distinct, pas un `run.json`.

Les nouveautés sans schéma versionné sont refusées. Pas de migration inventée.

## Tests de sortie R1

- ancien run v1/v5 toujours lisible, octets source inchangés ;
- SeedVR2 + source uint16 refusé par `input.bit_depth` **et** `precision.path`,
  sans créer le dossier de sortie ni muter la source ;
- alias `dtype=uint16|native16` refusé : ce n'est pas un sélecteur de pixels ;
- profil linéaire absent ou device link refusé, toujours sans fichier de sortie ;
- JPEG/WebP native16 refusés ;
- même recette Lanczos : identités d'exécution uint8 et native16 distinctes.

Le préflight `run`/batch/benchmark ajoute `precision.path` **en plus** du garde
`input.bit_depth`. Ce dernier n'est pas retiré.

## Dossier R2

Câbler uniquement `lanczos-native16` dans le cycle run → master → preuve →
livraison, en réutilisant `Native16Image`, `resize_native16`, `read/write_png16`
et `read/write_tiff16`. Ne pas traiter `export native16` comme un faux run IA.

1. Admission explicite du chemin dans l'orchestrateur, **sans** ouvrir les workers.
2. Master PNG uint16 (TIFF optionnel) relu nativement, ICC et orientation tracés.
3. Schéma de livraison versionné : PNG/TIFF 16 admis, JPEG/WebP toujours refusés.
4. Inclure `precision_identity_sha256` dans les clés de cache/recette d'exécution.
5. Smoke mégapixel local (temps, RSS), cas proche de la limite, refus au-delà.
6. Conserver la rétrocompatibilité 8 bits et les publications exclusives existantes.

Hors R2 : GUI 16 bits, moteur neural haute précision, transformation de profil
de destination, Linux/Intel, notarisation, allégation Topaz.
