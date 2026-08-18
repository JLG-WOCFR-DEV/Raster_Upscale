# Reçu matériel et contrat de mesure v1

Le reçu `hardware-receipt` lie une observation de l'hôte à l'identité exacte du code
Raster_Upscale et au runtime réellement sélectionné. Il est transportable : aucun chemin
absolu, remote Git, branche ou liste de fichiers modifiés n'y est sérialisé.

Deux scopes sont distincts :

- `inventory` décrit ce que `doctor` peut observer sans exécuter un modèle ;
- `execution` décrit l'environnement dans lequel un modèle a réellement été chargé.

Un reçu `inventory` est volontairement refusé par le runtime cache CUDA. Il ne peut donc pas
être recyclé comme preuve d'un run.

## Identité et intégrité

`source-identity` conserve la version du package, le SHA complet de `HEAD`, l'état dirty et
un digest byte-exact de `src/raster_upscale`. Sans `.git`, le digest du package devient
l'identité primaire. Les chemins sont triés en POSIX/NFC ; symlinks et collisions de noms
portables (NFC + casefold) sont rejetés.

`source_identity_sha256`, `hardware_identity_sha256` et `receipt_sha256` sont recalculés à la
lecture. Ils prouvent la cohérence interne, pas l'authenticité : une empreinte transférée
séparément ou une signature reste nécessaire contre une réécriture coordonnée.

L'identité matérielle stable exclut l'horodatage et l'état de puissance transitoire. Elle
inclut le backend, l'hôte, le runtime/provider/dtype, les versions pertinentes, le pilote et
l'identité GPU. Le cache runtime v2 ajoute cette identité à ses propres hashes de code, poids,
géométrie et tuilage.

## CUDA

Un reçu CUDA d'exécution n'est `verified` que si Torch et `nvidia-smi` désignent sans ambiguïté
le même GPU par UUID et si pilote, build CUDA Torch, compute capability, PCI, mémoire totale,
device/dtype résolus et versions requises sont présents. Une politique de puissance seulement
partielle produit un warning ; son absence ne devient jamais une valeur inventée.
Un Torch ancien qui n'expose ni UUID ni PCI reste donc `unverified` : l'ordinal CUDA n'est pas
assimilé à l'index `nvidia-smi`.

La mémoire d'inférence typée est :

```text
metric_id: torch.cuda.max_memory_allocated
unit: bytes
scope: single-adapter-inference
```

Elle mesure le pic de tenseurs alloués par l'allocateur CUDA PyTorch depuis le reset effectué
juste avant l'inférence. Elle exclut le contexte CUDA, le pilote, les autres processus, la
VRAM libre et la VRAM totale. Le champ historique `gpu_peak_memory_mb` reste lisible mais ne
change pas rétroactivement de sens.

## Schémas de preuve

Les runs et sessions benchmark courants sont en v6. La migration v5→v6 n'invente aucun reçu :
elle fixe `hardware_receipt` à `null`, conserve la mémoire historique et marque la qualification
`s10-warm-v1` comme `unqualified` avec une raison legacy. Les nouveaux runs ordinaires sont
`not-measured` jusqu'à l'exécution du protocole répété.

Un document v6 qui se déclare `qualified` est refusé dès sa lecture sans reçu `execution`
vérifié, identité source vérifiée et correspondance exacte backend/runtime/provider/device/dtype.
Pour CUDA, le cache runtime doit en plus être `verified` et référencer la même identité
matérielle. La vérification du bundle recroise ensuite ces contrats entre session et runs.

Le schéma `performance-measurement-v1` fige déjà la séparation chargement / première inférence /
warmups / répétitions, les samples bruts, p50/p95 et le débit. À la lecture, le résumé est
recalculé depuis les samples et dimensions ; une mesure CUDA `qualified` exige aussi la clé
vérifiée du cache runtime v2.

Le runner `raster-upscale benchmark measure` écrit une session
`repeated-measurement-session` et un `machine-summary.json`. Les p50/p95 n'y apparaissent
qu'avec modèle, dtype, dimensions, tuiles, répétitions et pilote observé. Le runbook
`scripts/rtx/realplksr-repeated.ps1` exécute full-frame et tiled sur les mêmes cas, échoue
si un artefact obligatoire manque, et n'émet aucun Pareto. Une exécution locale RTX reste
nécessaire avant toute publication de timing S10.

## Contrôle Windows

```powershell
.\.venv\Scripts\python.exe -m raster_upscale doctor --json
```

Dans `hardware_receipts`, vérifier le reçu `cuda` : `status=verified`, GPU attendu, pilote,
build CUDA Torch, VRAM totale et digest du reçu. L'état `source_identity.git_dirty=true` reste
exactement identifié, mais doit être signalé lors d'une publication de mesure.
