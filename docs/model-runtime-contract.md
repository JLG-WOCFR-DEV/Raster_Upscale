# Contrats modèle et runtime

Le manifeste v2 sépare ce que fait un modèle de la manière dont il est exécuté. Cette frontière
évite qu'une capacité scientifique soit déduite d'un backend, ou qu'un fallback de backend soit
présenté comme l'exécution demandée.

## Contrat modèle

`model` déclare la famille, la tâche, les domaines visés, les scales natifs, les canaux et
l'alpha, le déterminisme de seed, les formes de tiling, les contrôles exposés, l'implémentation
et tous les assets avec leurs licences. Ces informations restent vraies quel que soit le
runtime retenu.

## Contrat runtime

`runtime` déclare un identifiant stable, le framework, le mode in-process/worker, puis chaque
provider avec son device et ses précisions autorisées. La conversion et le cache sont des
contrats distincts : leur mode, leur portée et les champs de clé font partie de la preuve et ne
peuvent pas être remplacés silencieusement.

Un manifeste v1 est migré en mémoire pour rester lisible, avec
`contract_status: legacy-unverified`. Cette migration ne prétend pas connaître le provider,
la conversion ou le cache historiques.

## Résolution pendant un run

Le run et la session de benchmark v5 conservent :

- `runtime.requested`: provider (`auto` tant qu'il n'existe pas d'option provider publique),
  device et dtype demandés ;
- `runtime.resolved`: runtime, framework, mode d'exécution, provider, device, dtype, conversion
  et cache réellement chargés ;
- `runtime.status` et les raisons d'un état non vérifié.

`auto` autorise une sélection déclarée et enregistrée. Une valeur explicite qui se résout vers
un autre device ou dtype est une erreur d'exécution, pas un warning. Un provider absent du
manifeste ou une conversion/cache contradictoire échoue de la même manière. Une preuve runtime
non vérifiée rend la reproductibilité globale non qualifiée.

Les workers persistants publient leur résolution dans l'événement `ready`. Un worker one-shot
la publie avec sa réponse. Le core valide ces valeurs contre le manifeste avant de conserver le
run comme succès.

## Identité du cache runtime

`runtime_cache` sépare la déclaration du manifeste de l'identité effectivement calculée. Sa
clé SHA-256 canonique v1 couvre les hashes des poids et du code, la recette de conversion, le
runtime et son environnement, provider/device/driver, dtype, quantification, tiling et profil
de formes. Une clé reste enregistrée quand son statut est `unverified`, mais elle n'autorise
alors aucune conclusion de compatibilité.

Les caches mémoire sont bornés à l'instance chargée. Les caches framework filesystem/hybrides
de portée `session` reçoivent un répertoire temporaire isolé via
`RASTER_UPSCALE_RUNTIME_CACHE`, `CUDA_CACHE_PATH` et `TORCHINDUCTOR_CACHE_DIR`, supprimé après
fermeture du modèle. Un cache global déclaré sans backend administré est marqué
`global-reuse-refused` et rend la reproductibilité non qualifiée.

MLX fait exception : son cache de kernels Metal est administré par le système et persiste
entre redémarrages, comme l'indique la
[documentation officielle MLX](https://ml-explore.github.io/mlx/build/html/install.html) ;
l'API ne documente pas de répertoire d'isolation. Une session
MLX est donc `isolated-session-directory-partial` et reste non qualifiée pour la réutilisation
de cache, plutôt que de détourner une variable non documentée. Les événements de chargement
exposent le statut, l'isolation et un préfixe de clé, sans publier de chemin local.
