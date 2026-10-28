# Contrat de précision — AE9.4.4 / R1, exécution Lanczos native16 en R2 / AE9.4.5,
# parcours macOS en R3 / AE9.4.6

Ce document fige les couches de précision et décrit le chemin Lanczos native16 **actif**.
Les workers IA restent refusés sur une source uint16. `request.dtype` n'est pas une
preuve de conservation des échantillons. L'aperçu écran n'est pas une mesure native16.

Implémentation : `src/raster_upscale/contracts/precision.py`,
`src/raster_upscale/runs/native16_lanczos.py`,
`src/raster_upscale/desktop/protocol.py`.
Schémas : `schemas/precision-admission-v1.schema.json`, `schemas/run-record-v7.schema.json`,
`schemas/delivery-set-request-v2.schema.json`.

## Cinq couches distinctes

| Couche | Question | Exemples | Ce que ce n'est pas |
| --- | --- | --- | --- |
| Profondeur source | Combien de bits par échantillon **dans le fichier** ? | `uint8`, `uint16` | Le dtype neuronal (`fp16`, `bf16`, `uint8`) |
| Espace de travail | Dans quel domaine le filtre calcule-t-il ? | `profile-encoded`, `profile-linear-rgb` | Une conversion vers un profil cible |
| Précision de calcul | Quel arithmétique est utilisé ? | Pillow uint8 Lanczos, float32 planaire, tenseur neural | La profondeur du master |
| Profondeur du master | Quel encodage a le PNG/TIFF canonique du run ? | PNG uint8 ; PNG/TIFF uint16 sur Lanczos native16 | Un aperçu écran |
| Profondeur de livraison | Que peut-on dériver du master ? | PNG/JPEG/WebP/TIFF 8 bits ; PNG/TIFF 16 bits lossless | JPEG/WebP 16 bits |

`precision_status` d'un run continue de dire si le **dtype neuronal demandé/réel**
est vérifié. Ce n'est pas une conservation native16.

## Matrice réelle

| Chemin | Moteurs | Source | Calcul | Master | Livraison | Exécution |
| --- | --- | --- | --- | --- | --- | --- |
| `production-eight-bit` | Lanczos, SeedVR2, Real-PLKSR | uint8 (≤8 bits) | Pillow uint8 ou tenseur neural | PNG uint8 | PNG/JPEG/WebP/TIFF 8 bits | **active** |
| `export-native16` | commande CLI, pas un run | uint16 PNG/TIFF | float32 planaire ± TRC ICC | PNG+TIFF uint16 | lossless only | **active**, hors run/Bibliothèque |
| `lanczos-native16` | Lanczos uniquement | uint16 PNG/TIFF | float32 planaire, espace profil-encodé | PNG/TIFF uint16 | PNG/TIFF ; JPEG/WebP refusés | **active** (RGB/RGBA) |

Limites native16 inchangées : 16 777 216 pixels, 256 MiB/fichier, ICC ≤ 4 MiB,
gris/RGB ± alpha, profils matrice/TRC pour le mode linéaire. RAW, DNG, HEIC, CMYK,
piles et LUT complexes restent hors contrat. Un worker IA n'est pas admis sur une
entrée uint16. Aucun repli 16→8 silencieux.

## Compatibilité des documents existants

- **Recettes v1 :** inchangées. La précision pixel n'est **pas** un champ de recette,
  pour ne pas casser les hashes. L'identité d'exécution combine `recipe_hash`,
  `requested_dtype` et `precision_identity_sha256`.
- **Runs v6 :** lisibles, migrés en mémoire vers v7 avec `pixel_precision` 8 bits.
  `extra=forbid`. Un dtype `bf16`/`fp16`/`uint8` ne signifie pas des pixels 16 bits.
- **Runs v7 :** ajoutent `pixel_precision`. Lanczos native16 y inscrit
  `precision_identity_sha256`. Le cache runtime Lanczos reste `mode: none`.
- **Livraisons v1 :** `bit_depth: 8` reste le contrat file/batch 8 bits.
- **Livraisons v2 :** PNG/TIFF 16 bits depuis un master native16. JPEG/WebP 16 bits
  refusés. Pas de conversion silencieuse 16→8 ni 8→16. L'app macOS envoie v2 quand le
  master du run est 16 bits.
- **Reçus `native16-conversion` :** document distinct, pas un `run.json`. La Bibliothèque
  refuse de les indexer comme résultat IA.
- **user-batch v6 JSON Schema :** figé à 8 bits. Un batch Python d'un seul item Lanczos
  PNG/TIFF 16 bits est admis pour le parcours desktop ; les files multi restent refusées.

Les nouveautés sans schéma versionné sont refusées. Pas de migration inventée.

**Conteneur refusé : BigTIFF big-endian** (signature `MM\0+`), en 8 comme en 16 bits.
Pillow 12.3 ne l’identifie pas ; le décodeur native16 le lit, mais l’inspection des
métadonnées en dépend. L’app le refuse donc avant aperçu, ajout à la file, préflight
ou lancement, avec le code `input.unsupported-tiff-variant`, sans dossier de run ni
modification de la source (R16-09b). TIFF classique (little- ou big-endian) et BigTIFF
little-endian restent admis. La prise en charge éventuelle relève de R16-09c.

## Tests de sortie R1

- ancien run v1/v5 toujours lisible, octets source inchangés ;
- SeedVR2 + source uint16 refusé par `input.bit_depth` **et** `precision.path`,
  sans créer le dossier de sortie ni muter la source ;
- alias `dtype=uint16|native16` refusé : ce n'est pas un sélecteur de pixels ;
- profil linéaire absent ou device link refusé, toujours sans fichier de sortie ;
- JPEG/WebP native16 refusés ;
- même recette Lanczos : identités d'exécution uint8 et native16 distinctes.

Le préflight `run` saute le garde 8 bits **uniquement** pour Lanczos + source 16 bits
admise. Un `batch run` d'**une** image Lanczos avec `--bit-depth 16` suit le même
chemin. Les files multi, benchmark, campagne et workers conservent `input.bit_depth`
à 8 bits.

## Dossier R3

Câblé dans le formulaire Upscale existant : dépôt 16 bits → Lanczos PNG/TIFF →
préflight profondeur/ICC → master uint16 → aperçu écran annoncé 8 bits → livraisons
v2. SeedVR2, JPEG/WebP et dimensions physiques restent refusés.

Hors R3 : bakeoff local **R4**
([r4-bakeoff-results.md](r4-bakeoff-results.md) : **non retenu** pour un
slot conservateur, 6 septembre 2026), moteur neural haute précision,
transformation de profil destination, Linux/Intel, notarisation, Topaz.
