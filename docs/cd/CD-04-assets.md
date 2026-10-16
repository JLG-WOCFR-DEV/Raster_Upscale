# CD-04 — manifeste externe et environnement

Date : 25 septembre 2026. Modèle effectif attesté par le reçu CLI précédent : `grok-4.7-build-fast`. Effort fournisseur par défaut. Dépendances : [CD-01](../preregistrations/2026-09-25-creative-detail.md), [CD-03](CD-03-sdxl-sesqui-contract.md).

Livrables : [manifeste](../../scripts/creative_detail/manifest.yaml), [requirements](../../scripts/creative_detail/requirements.txt). Identifiant `sdxl-sesqui-x2`, `schema_version: 2`, statut `experimental`, adaptateur externe persistant. Ce manifeste n'entre pas dans le catalogue produit. Il ne porte aucun label `ready` et aucune promesse de qualité. Le contrat numérique de CD-03 n'est pas redéfini.

## Acquisition et qualification locales — 25 septembre

Le parent a validé le manifeste, acquis les 26 assets puis recalculé leurs SHA-256 sur les **13 891 219 197 octets locaux**. Tous concordent ; [reçu des fichiers locaux](evidence/CD-04-assets-local.json). Cache ignoré : `.cache/creative-detail/sdxl-sesqui`. Le script `scripts/creative_detail/prepare_assets.py` exige `--download` pour acquérir, vérifie taille/hash, refuse les remplacements et contrôle les safetensors avant chargement.

Environnement isolé `.venvs/creative-detail` : Python 3.12.13, torch 2.13.0, Diffusers 0.35.1, Transformers 4.57.1, Accelerate 1.10.1, huggingface-hub 0.36.0 et safetensors 0.6.2. `pip check` réussi. Les dépendances du cœur restent séparées. Le worker complet a ensuite passé les [smokes MPS](CD-05-worker.md).

Les sections de provenance ci-dessous décrivent la remise initiale de Grok, **avant cette acquisition**. Les mentions « non téléchargé » y sont historiques ; le reçu local ci-dessus les remplace pour l'état actuel.

## Provenance des métadonnées

| Jeu | Source recopiée | Ce que cette session a fait |
| --- | --- | --- |
| 20 fichiers SDXL | [`CD-04-sdxl-asset-metadata.json`](evidence/CD-04-sdxl-asset-metadata.json) | Copie exacte des chemins, tailles, SHA-256 et du total. Aucun octet de poids relu |
| API citée par ce relevé | `https://huggingface.co/api/models/stabilityai/stable-diffusion-xl-base-1.0/revision/462165984030d82259a11f4367a4eed129e94a7b?blobs=true` | Non rappelée ici |
| Révision SDXL | `462165984030d82259a11f4367a4eed129e94a7b`, dépôt `stabilityai/stable-diffusion-xl-base-1.0` | Déjà fixée par CD-03 |
| 6 fichiers Sesqui | [`sesqui-smoke-lock.json`](../../scripts/creative_detail/sesqui-smoke-lock.json) | Copie des tailles et SHA-256. Les octets n'ont pas été relus |
| Révision Sesqui | `befae004248c403f38b76b9f65fd43b901ea3eaa` | Déjà fixée par CD-03 |
| Versions Python | CD-03 et le pin de `scripts/latent_x2/requirements.txt` | Recopiées, installation non exécutée |

Les six fichiers déjà présents dans [`CD-03-sdxl-config-lock.json`](evidence/CD-03-sdxl-config-lock.json) (`LICENSE.md`, `README.md`, `model_index.json`, `scheduler/scheduler_config.json`, `unet/config.json`, `vae/config.json`) ont la même taille et le même SHA-256 dans le relevé CD-04. Cet accord est une comparaison des deux fichiers d'évidence du dépôt, pas un nouveau hash.

## Deux classes d'empreintes

Les petits JSON, TXT, `README.md` et `LICENSE.md` du relevé portent `hash_evidence: SHA-256 of fetched public content`. Ce sont des SHA-256 du contenu public déjà récupéré pour constituer ce relevé. Cette session ne les a pas recalculés.

Les quatre poids portent `hash_evidence: HF LFS metadata; local content not downloaded`. Ce sont des SHA-256 LFS déclarés par l'hébergeur via l'API `blobs`. Ils ne sont pas des OID git blob, et ils ne sont pas une vérification locale du fichier. Aucun poids SDXL n'est téléchargé. Le dtype interne de l'en-tête safetensors n'a pas été lu. La variante retenue est le jeu de noms standards sans `.fp16` présent dans le relevé : `model.safetensors` et `diffusion_pytorch_model.safetensors`. Le relevé ne contient pas de nom `.fp16`, pas d'ONNX, et pas de checkpoint monolithique. Ces absences décrivent le relevé préparé, pas un nouveau listing du dépôt.

Un SHA-256 LFS sert de valeur épinglée à comparer plus tard. Il devient une vérification seulement lorsque le SHA-256 calculé sur les octets locaux lui est égal. Jusque-là, le worker doit refuser le chargement. Un fichier absent ou différent ne se retélécharge pas en silence.

## Assets SDXL

`source` est le dépôt Hugging Face. `filename` est le chemin relatif d'origine. Révision unique `462165984030d82259a11f4367a4eed129e94a7b`. Licence enregistrée pour chaque fichier : `CreativeML-Open-RAIL++-M`, texte épinglé `LICENSE.md`. CD-03 nomme ce texte Open RAIL++ pour le modèle et son VAE. Le relevé de 20 fichiers ne contient pas de licence séparée par composant. Le manifeste n'atteste donc pas une autre licence pour les encodeurs ou les tokenizers que ce texte de dépôt.

Somme publiée par le relevé : `total_bytes` = 13 878 887 319. Elle n'a pas été recalculée ici.

### Contenu public déjà hashé

| Chemin | Octets | SHA-256 du contenu |
| --- | ---: | --- |
| `LICENSE.md` | 14109 | `19b6998b569b53ac1fc2158a8a3202c8699a9a4605b47075715d9c96be7fb6d0` |
| `README.md` | 8668 | `40d263065b8a3e9a41996c257e11463fd97ae956ebf4e3f8b9625e0d78183893` |
| `model_index.json` | 609 | `6d7b93508390ab91ac5bfbe4aeb4dc2d83f7bb1b05fb069d714b5b0c75f70d44` |
| `scheduler/scheduler_config.json` | 479 | `af3e45a949aff8b8341ab8b811429ec03fee857a700a1d9477363e4fff9666e2` |
| `text_encoder/config.json` | 565 | `39b8b2e4b1949e36969caa425b6c81c68bace99198dd9078ce05d16ad401fe7f` |
| `text_encoder_2/config.json` | 575 | `a892d1c3a69a7e9247a24de2bc1d5891e3109a54696e53be20093af671072c34` |
| `tokenizer/merges.txt` | 524619 | `9fd691f7c8039210e0fced15865466c65820d09b63988b0174bfe25de299051a` |
| `tokenizer/special_tokens_map.json` | 472 | `c4864a9376a8401918425bed71fc14fc0e81f9b59ec45c1cf96cccb2df508eac` |
| `tokenizer/tokenizer_config.json` | 737 | `19d7b034cb0cc3ce9766c2231373ab8aa8991fc72e2c8f76558bfaae3de0d563` |
| `tokenizer/vocab.json` | 1059962 | `e089ad92ba36837a0d31433e555c8f45fe601ab5c221d4f607ded32d9f7a4349` |
| `tokenizer_2/merges.txt` | 524619 | `9fd691f7c8039210e0fced15865466c65820d09b63988b0174bfe25de299051a` |
| `tokenizer_2/special_tokens_map.json` | 460 | `f118ab3a983206e4f32583448de6bd6aae4ee21869135cef1f5848a753cdaab6` |
| `tokenizer_2/tokenizer_config.json` | 725 | `c9d23941f76a41cbd50eda9290f57be7828f0a7a677939e9ef181f7e12bd1bdf` |
| `tokenizer_2/vocab.json` | 1059962 | `e089ad92ba36837a0d31433e555c8f45fe601ab5c221d4f607ded32d9f7a4349` |
| `unet/config.json` | 1680 | `30ebc70750223e59006f7f2b4e1e6c102570aa19a9c4ae3e1fbe7591332dbae6` |
| `vae/config.json` | 642 | `0b331c8ac22ded5f9997a144a575c1d113d6169aff262c353f39015bd24a6264` |

`tokenizer/merges.txt` et `tokenizer_2/merges.txt` partagent un SHA-256 et une taille. Il en est de même pour les deux `vocab.json`. Les chemins restent distincts. Ce ne sont pas deux variantes fp16/fp32.

### Poids fp32 — SHA-256 LFS déclaré, non vérifié localement

| Chemin | Octets | SHA-256 LFS déclaré |
| --- | ---: | --- |
| `text_encoder/model.safetensors` | 492265168 | `5c3d6454dd2d23414b56aa1b5858a72487a656937847b6fea8d0606d7a42cdbc` |
| `text_encoder_2/model.safetensors` | 2778702264 | `3a6032f63d37ae02bbc74ccd6a27440578cd71701f96532229d0154f55a8d3ff` |
| `unet/diffusion_pytorch_model.safetensors` | 10270077736 | `357650fbfb3c7b4d94c1f5fd7664da819ad1ff5a839430484b4ec422d03f710a` |
| `vae/diffusion_pytorch_model.safetensors` | 334643268 | `1598f3d24932bcfe6634e8b618ea1e30ab1d57f5aad13a6d2de446d2199f2341` |

## Checkpoint parent

Le checkpoint du manifeste est l'UNet SDXL. Son `filename` est le nom plat `diffusion_pytorch_model.safetensors`, comme le précédent `sd-latent-x2`, parce que le magasin de cache refuse un checkpoint parent qui contient un répertoire. SHA-256 et taille sont ceux de l'asset `unet/diffusion_pytorch_model.safetensors`. Ce pointeur ne s'ajoute pas à la somme des assets. Les octets à acquérir sont ceux de l'arbre d'assets. Le worker futur vérifie cet arbre complet.

## Assets Sesqui

Convention : dans le cache commun, `filename` porte le préfixe `sesqui/` suivi du chemin amont. `source` est l'URL raw complète épinglée au commit, pas la racine du dépôt. Exemple : le fichier amont `sesqui_lsr/upscaler.py` a pour `filename` `sesqui/sesqui_lsr/upscaler.py` et pour `source` `https://raw.githubusercontent.com/LoganBooker/SesquiLSR/befae004248c403f38b76b9f65fd43b901ea3eaa/sesqui_lsr/upscaler.py`.

Aucun fichier Flux ni Wan n'est nécessaire. Seuls les six chemins du lock sont enregistrés. Leurs hashes sont ceux du lock, présentés par CD-03 comme calculés localement avant import. Cette session ne les a pas recalculés.

| Chemin amont | `filename` | Octets | SHA-256 du lock |
| --- | --- | ---: | --- |
| `sesqui_lsr/__init__.py` | `sesqui/sesqui_lsr/__init__.py` | 489 | `f87f2212747efbbfe4fc43c5a2bc7beb870b1fd9c36d16b9a092eb68d7c41eac` |
| `sesqui_lsr/upscaler.py` | `sesqui/sesqui_lsr/upscaler.py` | 11866 | `f10d975148cbd6678fe33b0ef6dc5c48bde4797d682b45bcb63dbe940e1cf281` |
| `sesqui_lsr/inference_adaptors.py` | `sesqui/sesqui_lsr/inference_adaptors.py` | 16399 | `75e8db7db48a61cd91735be5642fc169291dce8c370025d3f2db01ae60d45c11` |
| `models/upscaler_SDXL.safetensors` | `sesqui/models/upscaler_SDXL.safetensors` | 12293696 | `392c0e36fc0389a170cf6c1682556972d91d750c31aa392cdad1b13cad4e18e4` |
| `LICENSE` | `sesqui/LICENSE` | 1079 | `195ff48d145731710a3eba4bdf9affcff6361e7fee01a38f5b61fe061dc25839` |
| `README.md` | `sesqui/README.md` | 8349 | `435b2f6f3910843e04cd899a95e5ace135c796a5516956895b21a09c58b7d3c2` |

Somme des tailles du lock, addition écrite : 489 + 11 866 = 12 355 ; + 16 399 = 28 754 ; + 12 293 696 = 12 322 450 ; + 1 079 = 12 323 529 ; + 8 349 = 12 331 878 octets.

Somme des assets du manifeste : 13 878 887 319 + 12 331 878 = 13 891 219 197 octets. Le checkpoint parent n'est pas compté une seconde fois.

## Disposition du cache

Le cache commun est celui de `default_model_cache()` : sur macOS, `~/Library/Caches/Raster_Upscale/models` ; sur Windows, `%LOCALAPPDATA%\Raster_Upscale\models`. `RASTER_UPSCALE_MODEL_DIR` remplace cette racine. Chaque asset est `{racine}/sdxl-sesqui-x2/{filename}`.

```text
sdxl-sesqui-x2/LICENSE.md
sdxl-sesqui-x2/README.md
sdxl-sesqui-x2/model_index.json
sdxl-sesqui-x2/scheduler/scheduler_config.json
sdxl-sesqui-x2/text_encoder/config.json
sdxl-sesqui-x2/text_encoder/model.safetensors
sdxl-sesqui-x2/text_encoder_2/config.json
sdxl-sesqui-x2/text_encoder_2/model.safetensors
sdxl-sesqui-x2/tokenizer/…
sdxl-sesqui-x2/tokenizer_2/…
sdxl-sesqui-x2/unet/config.json
sdxl-sesqui-x2/unet/diffusion_pytorch_model.safetensors
sdxl-sesqui-x2/vae/config.json
sdxl-sesqui-x2/vae/diffusion_pytorch_model.safetensors
sdxl-sesqui-x2/sesqui/sesqui_lsr/…
sdxl-sesqui-x2/sesqui/models/upscaler_SDXL.safetensors
sdxl-sesqui-x2/sesqui/LICENSE
sdxl-sesqui-x2/sesqui/README.md
```

Le fichier plat du checkpoint parent, s'il est installé par le magasin, occupe `sdxl-sesqui-x2/diffusion_pytorch_model.safetensors`. C'est le même hash UNet, à un autre chemin. L'arbre chargé par le worker reste le chemin `unet/`.

## Contrôles

Le schéma exprime les trois bras et les deux intensités :

| Paramètre | Type | Valeurs |
| --- | --- | --- |
| `arm` | `enum` | `sesqui`, `bicubic`, `sesqui_no_refine` |
| `strength` | `enum` | `0.2`, `0.35` (écritures de 0,20 et 0,35) |
| `steps` | `integer` | 30, minimum et maximum à 30 |

`ParameterSpec` ne sait pas dire qu'un champ existe seulement pour certains bras. Le worker futur `raster_upscale.workers.sdxl_sesqui_persistent` doit donc, sans changement du schéma cœur :

- pour `sesqui_no_refine`, conserver la valeur demandée/par défaut dans la provenance, mais résoudre `effective_strength=null` et `effective_steps=0` ; ne jamais charger le débruiteur ;
- ne charger aucun denoiser pour ce bras ;
- n'accepter que `0.2` ou `0.35` pour `sesqui` et `bicubic`.

`guidance_scale` 1,0, prompts vides, absence de prompt négatif, scheduler Euler de la config épinglée, et facteur d'échelle 0,13025 restent ceux de CD-03. Ils ne sont pas des contrôles libres du manifeste. La clé de cache mémoire de session inclut `arm`, pour qu'une session sans finition ne soit pas réutilisée comme session de finition.

## Licences, séparées

| Objet | Texte enregistré | Limite |
| --- | --- | --- |
| Code Diffusers 0.35.1 | Apache-2.0, `implementation.code_license` | Licence du code d'exécution, distincte des poids |
| Chaque fichier SDXL du relevé | `CreativeML-Open-RAIL++-M`, URL du `LICENSE.md` épinglé | Un seul texte de dépôt dans le jeu de 20 fichiers. Pas de fiche composant supplémentaire attestée ici |
| Code `sesqui_lsr`, `LICENSE`, `README` | MIT, URL raw du `LICENSE` épinglé | Licence du dépôt de code |
| `models/upscaler_SDXL.safetensors` | Le même texte MIT de dépôt, avec `attribution` | Aucune fiche de poids distincte dans l'arbre verrouillé. Le MIT du code n'atteste pas les droits sur le checkpoint |

`redistributable: false` sur chaque artefact, en attendant la revue complète. `commercial_use: null` : l'usage commercial n'est pas attesté. Aucune admission produit.

## Acquisition encore à faire

1. Placer les seize petits fichiers SDXL aux chemins du cache et recalculer leur SHA-256 local. Il doit égaler la colonne « contenu ».
2. Acquérir uniquement les quatre safetensors fp32 nommés ci-dessus, à la révision épinglée. Ne pas prendre les variantes `.fp16`, un export ONNX, ni un checkpoint monolithique.
3. Recalculer le SHA-256 local de chaque poids. Il doit égaler le SHA-256 LFS déclaré. Tant que cette égalité n'est pas faite sur cette machine, le poids reste non vérifié.
4. Copier les six fichiers Sesqui du lock vers le préfixe `sesqui/` et recalculer leur SHA-256 avant usage. Cette session n'a pas contrôlé que les octets du lock sont encore sur le disque.
5. Refuser tout fichier manquant, trop court, ou de hash différent. Pas de réparation ni de téléchargement silencieux. Chargement ultérieur `local_files_only=True`, safetensors seulement.
6. Le module worker n'existe pas encore. CD-05 le réalisera. Ce manifeste déclare seulement sa commande.

## Environnement — runbook non exécuté

Les commandes suivantes sont le mode d'installation prévu. Aucune n'a été lancée pour CD-04. Le dossier `.venvs/creative-detail` est un chemin proposé, pas un environnement créé.

Versions épinglées : torch 2.13.0, diffusers 0.35.1, transformers 4.57.1, accelerate 1.10.1, huggingface-hub 0.36.0, safetensors 0.6.2. Python du manifeste : 3.12. Environnement isolé, distinct du cœur, de PiSA et de MFLUX. Aucun paquet ComfyUI.

Mac, MPS fp32 seulement :

```bash
python3.12 -m venv .venvs/creative-detail
.venvs/creative-detail/bin/python -m pip install -r scripts/creative_detail/requirements.txt
.venvs/creative-detail/bin/python -m pip install -e .
export RASTER_UPSCALE_CREATIVE_DETAIL_PYTHON="$PWD/.venvs/creative-detail/bin/python"
```

Windows, CUDA fp32 seulement, même pin, venv distinct, même variable pointant vers le `python.exe` de ce venv. Le cache est `%LOCALAPPDATA%\Raster_Upscale\models`. Une mesure Mac ne qualifie pas Windows. Cette première version ne déclare pas fp16.

Le process worker reçoit `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `HF_HUB_DISABLE_TELEMETRY=1` et `PYTORCH_ENABLE_MPS_FALLBACK=0`. Les deux premiers empêchent la bibliothèque Hugging Face / Transformers d'aller chercher des fichiers. Ce n'est pas une isolation réseau du système d'exploitation : `network_access` reste `allow`. Le repli CPU des opérateurs MPS est désactivé par la variable du manifeste, qui écrase une valeur héritée. Le CPU peut encore préparer des fichiers ; il ne remplace pas un opérateur d'inférence MPS.

Délais déclarés : 3600 s par requête, 900 s de démarrage, 30 s d'arrêt. Ce sont les valeurs par défaut du schéma `ExternalWorkerSpec`, pas des durées mesurées.

## Validations

Passées dans cette session : aucune validation Python. Les trois fichiers ont été écrits à partir des deux sources citées. La comparaison éditoriale des six hashes communs avec `CD-03-sdxl-config-lock.json` est notée plus haut. L'addition des tailles Sesqui est écrite dans la section correspondante.

Encore en attente, à exécuter par le parent sur ce seul manifeste : `ModelManifest` ou `ManifestRepository._parse`, puis le contrôle d'unicité des ids et des `filename`, de hashes 64 hexadécimaux, de tailles strictement positives, de la somme 13 891 219 197 octets, et de l'absence d'une paire fp16/fp32. Le résultat de ce contrôle n'est pas anticipé ici.

## Hors de ce lot

CD-02, son prompt et son inventaire ne sont pas modifiés. Aucun worker, aucun portrait, aucune inférence, aucun commit, aucun secret et aucune image. Le smoke MPS Sesqui de CD-03 reste une preuve d'opérateur sur de petits latents. Il ne couvre pas la chaîne VAE, diffusion et décodage, ni un budget mémoire, ni Windows.

## Vérification du parent après remise

Le manifeste est accepté par `ModelManifest`. Les 26 chemins, tailles et hashes
concordent avec le relevé SDXL et le lock Sesqui ; ids uniques, total
13 891 219 197 octets. [Reçu](evidence/CD-04-manifest-validation.json).
Cela ne signifie pas que les gros poids SDXL sont téléchargés ou vérifiés localement.

Amendement avant inférence : le cœur injecte les valeurs par défaut des contrôles.
Refuser la valeur par défaut de `strength` rendait E impossible par cette voie.
Le contrôle est désormais explicitement inactif pour E, avec valeur effective nulle
et zéro pas ; le bras scientifique (Sesqui puis décodage sans diffusion) ne change pas.
