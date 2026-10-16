# CD-03 — contrat SDXL/Sesqui et faisabilité des opérateurs MPS

Date : 25 septembre 2026. Affectation prévue Astra `xhigh` ; réalisé dans la tâche Codex principale, sans reçu attestant son modèle/effort effectif. Dépendance : [CD-01](../preregistrations/2026-09-25-creative-detail.md).

**Décision : continuer vers CD-04/05.** Le petit réseau Sesqui fonctionne sur MPS en fp32 sur cet hôte. La chaîne VAE + diffusion complète, le budget mémoire final, les portraits et Windows ne sont pas encore validés. Ce contrat ne vaut pas admission produit.

## Sources verrouillées

| Composant | Révision / preuve | Conditions |
| --- | --- | --- |
| SesquiLSR SDXL | `befae004248c403f38b76b9f65fd43b901ea3eaa` ; [lock code/poids](../../scripts/creative_detail/sesqui-smoke-lock.json) | Code, adaptateur, poids SDXL, README et LICENSE hashés avant import |
| SDXL base 1.0 | `stabilityai/stable-diffusion-xl-base-1.0`, `462165984030d82259a11f4367a4eed129e94a7b` ; [configs et licences](evidence/CD-03-sdxl-config-lock.json) | Configurations récupérées à cette révision ; les poids SDXL ne sont pas encore téléchargés ni hashés localement |
| Runtime de recherche | PyTorch 2.13.0, Diffusers 0.35.1, Transformers 4.57.1, Accelerate 1.10.1, safetensors 0.6.2, huggingface-hub 0.36.0 | Versions du prototype isolé existant ; aucun ajout au cœur |

Sources publiques examinées : [code Sesqui épinglé](https://github.com/LoganBooker/SesquiLSR/tree/befae004248c403f38b76b9f65fd43b901ea3eaa), [SDXL épinglé](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/tree/462165984030d82259a11f4367a4eed129e94a7b). Le cache local est `.cache/creative-detail/`, pas un import vendored du dépôt amont dans le cœur.

Licences : Sesqui expose un LICENSE MIT au niveau dépôt ; aucun texte distinct propre au checkpoint SDXL n'a été identifié dans l'arbre récupéré. Enregistrer séparément cette situation, sans convertir automatiquement la licence du code en attestation de droits sur les poids. SDXL fournit Open RAIL++ pour le modèle, avec son VAE ; conserver les textes et conditions de ses composants. Diffusers est Apache-2.0. CD-04 doit finaliser cette fiche par asset. Pas de redistribution/admission commerciale attestée ici.

## Frontières numériques obligatoires

Le code effectif de `make_sdxl()` contredit une lecture trop générale de « raw VAE latent » dans le README : son `to_vae_latent(raw)` multiplie par **0,13025**, et Sesqui est entraîné sur ces valeurs normalisées. Diffusers attend déjà ce même espace normalisé lorsqu'on passe directement un tenseur quatre canaux à l'img2img.

Chaîne C, sans double normalisation :

```text
RGB uint8 → float32 [-1,1]
→ vae.encode(image).latent_dist.mode()      # raw, [1,4,H/8,W/8]
→ raw * vae.config.scaling_factor          # s = 0.13025, une seule fois
→ Sesqui(scaled, (H/4,W/4))                # toujours dans l'espace scaled
→ SDXL img2img(image=scaled_up, ...)
→ latent final / s → VAE decode → RGB uint8
```

Si la pipeline img2img décode elle-même, elle divise déjà par `s` : ne pas le refaire. `make_sdxl().from_vae_latent()` ne doit donc **pas** être appliqué entre Sesqui et l'entrée latente Diffusers. Si l'adaptateur amont est utilisé pour le seul aller-retour raw → Sesqui → raw, re-normaliser ensuite une seule fois avant Diffusers. Préférer la chaîne explicite ci-dessus.

Vérifier le VAE chargé : `latent_channels=4`, trois réductions spatiales donc facteur 8, `scaling_factor=0.13025`, `force_upcast=true`, absence de normalisation mean/std supplémentaire. Refuser toute configuration incompatible au lieu de deviner à partir du nombre de canaux. Pas de VAE SD1.5 ni de latent SeedVR2.

## Géométrie et paramètres

Pour le pilote : RGB 8 bits, batch 1, entrée H/W multiples de 32 et comprises entre 256 et 512 inclus ; sortie exactement 2H × 2W. Aucun tiling, padding, autocrop, resampling correctif, sharpen, masque ni face restoration dans ce candidat. Une entrée non conforme est refusée avant chargement lourd. La préparation explicite des cadres appartient au corpus CD-02 et préserve l'original.

- **C :** Sesqui sur le latent normalisé, puis finition.
- **D :** `torch.nn.functional.interpolate(scaled, size=target, mode="bicubic", align_corners=False)` ; mêmes autres paramètres.
- **E :** Sesqui puis décodage après division par `s`, aucune diffusion ; pilote seulement.
- **A/B :** réutiliser les chaînes du Lab à la même taille finale et publier leurs traitements propres. Aucun changement opportuniste de SeedVR2.

Finition C/D : `StableDiffusionXLImg2ImgPipeline`, checkpoint base (aucun Refiner supplémentaire), `EulerDiscreteScheduler` chargé depuis la configuration épinglée. 30 étapes nominales ; `strength=0.20` et `0.35` au pilote ; `guidance_scale=1.0` ; prompts vides, aucun prompt négatif ; une image par cas. Pas de `denoising_start/end` alternatif ni modification des sigmas. Laisser `add_noise` à la voie img2img normale et enregistrer ses timesteps effectifs. Avec cette version, vérifier six/dix pas effectifs respectivement ; si la pipeline diffère, refuser ou amender avant campagne.

Passer explicitement les dimensions cibles dans le conditionnement SDXL (`original_size`, `target_size`, `crops_coords_top_left=(0,0)`), identiques entre C et D. Ne pas laisser un tenseur latent entraîner un conditionnement basé sur sa taille H/8. L'image latente à quatre canaux doit contourner l'encodage image automatique de la pipeline.

Seed et encodage déterministe : formule CD-01, VAE `.mode()`, générateur CPU réinitialisé pour chaque bras. C/D doivent recevoir le même bruit initial, dans la même précision, sans consommation préalable du RNG par le VAE. Enregistrer hash du bruit, seed et nombre de pas. Interdire un paramètre libre inconnu ; rejeter intensité non finie ou hors valeurs préenregistrées pour la campagne.

## Device, précision et mémoire

Premier smoke complet CD-05 : MPS fp32, VAE fp32, Sesqui fp32, petite entrée 256×256. L'environnement doit avoir `PYTORCH_ENABLE_MPS_FALLBACK=0` avant import torch. Aucun opérateur d'inférence sur CPU en repli ; le CPU peut préparer les fichiers/bruit et stocker des modules explicitement déchargés. Distinguer ce stockage d'un calcul CPU.

Sur le Mac 24 Gio, charger/décharger explicitement les phases si nécessaire : encoder texte une fois, conserver les embeddings, libérer les encodeurs ; encoder image et agrandir ; exécuter UNet ; décoder. Documenter les transferts, ne pas désactiver les limites mémoire MPS du système. Le tout-en-GPU de SDXL n'est pas une exigence. L'équivalence numérique des embeddings transférés doit être conservée.

Commencer 256→512, puis 384→768 et 512→1024 seulement après le smoke précédent. Un OOM donne une limite de capacité, pas un passage automatique à une taille inférieure. L'adoption de fp16/bf16 ou tiling ferait l'objet d'un changement technique enregistré avant le pilote. CUDA : démarrer fp32 sur la RTX locale, toute autre précision est une variante à qualifier. Ne pas prétendre reproduire les mêmes pixels d'un GPU à l'autre.

## Contrat de livraison CD-04 → CD-05

CD-04 fournit un manifeste externe **avant** le worker. Sous la révision SDXL verrouillée : model index, scheduler/config, configs et safetensors UNet/VAE/text_encoder/text_encoder_2, vocabulaires/merges/configs/special tokens des deux tokenizers. Lister les fichiers réellement présents, sans inventer leur nom ou hash. Choisir une seule variante de poids cohérente ; éviter téléchargement simultané fp16/fp32/ONNX/checkpoint monolithique. Tout chargement reste `local_files_only=True` et safetensors, après vérification de chaque fichier et de son chemin.

Entrées du worker : modèle/corpus/source, géométrie ×2, device/dtype explicites, seed, bras `sesqui`/`bicubic`/`sesqui_no_refine`, intensité, étapes. Pour E, l'intensité effective est nulle et aucune diffusion n'est chargée. Le cœur pouvant injecter le contrôle par défaut, conserver sa valeur demandée en provenance mais résoudre `effective_strength=null` et `effective_steps=0` ; il est inactif pour E (précision du contrat avant toute inférence, 25 septembre). Sortie et tous artefacts dérivés restent dans le répertoire de run.

Reçu minimal : hashes source/config/code/poids, formats raw/scaled, dimensions par étape, bras, paramètres effectifs, bruit/timesteps, dtype/device par phase, versions, durées séparées de chargement/inférence, allocations courantes correctement nommées, sortie/hash, état d'annulation ou erreur. Réutiliser les protocoles persistants et sessions existants. Les poids/configs absents ou altérés ne sont jamais réparés/téléchargés silencieusement.

Tests requis CD-05 : double-scaling détecté ; D remplace uniquement le resizer ; E ne lance aucun denoiser ; mauvaise famille VAE ; mauvaise taille ; source alpha/16 bits ; poids altérés ; intensité invalide ; MPS indisponible ; annulation sans résultat déclaré complet ; provenance et sorties confinées. Un vrai smoke complet teste VAE→Sesqui→diffusion→decode sur MPS. Le test d'opérateurs ci-dessous ne le remplace pas.

## Preuve MPS acquise

[Reçu final r2](evidence/CD-03-sesqui-mps-r2.json), [premier reçu r1](evidence/CD-03-sesqui-mps-r1.json), [vérifications de refus](evidence/CD-03-smoke-guards.json). Deux tailles aléatoires déterministes : [1,4,32,32] → [1,4,64,64] et [1,4,48,64] → [1,4,96,128]. Poids SDXL réels de Sesqui, 3 071 542 paramètres, sorties MPS fp32 finies ; comparaison CPU avec tolérance atol/rtol 0,001 fixée avant exécution. Aucun portrait traité.

Le premier reçu précède seulement le formatage Ruff ; r2 atteste le hash du script final. Le mode MPS était masqué dans le bac à sable, puis a fonctionné hors de celui-ci ; aucun fallback n'a été activé. Durées ponctuelles incluant les effets de première compilation, non qualifiées comme performances. Allocations courantes ≠ pic mémoire.

La [vérification de frontière Diffusers](evidence/CD-03-diffusers-latent-boundary.json)
appelle les méthodes réelles de Diffusers 0.35.1 avec le scheduler Euler épinglé
et une configuration VAE factice, sans poids SDXL. Elle confirme : tenseur quatre
canaux conservé sans nouvelle multiplication par `s`, bruit ajouté une seule fois,
six/dix pas effectifs pour les deux intensités. Ce test de contrat CPU complète
le smoke MPS Sesqui ; il ne démontre pas le rendu du modèle SDXL complet.

Reproduction avec le cache épinglé et l'environnement isolé existants :

```bash
.venvs/sd-latent-x2/bin/python scripts/creative_detail/smoke_sesqui.py \
  --repository .cache/creative-detail/SesquiLSR \
  --output /tmp/cd03-sesqui-new-receipt.json
```

Le reçu doit être nouveau. Le script vérifie le code et les poids avant import ; un asset modifié, un reçu existant ou un fallback activé est refusé. Le checkpoint SDXL principal n'est pas nécessaire à ce test limité.

## Mise en œuvre du contrat — 25 septembre

Le [worker CD-05](CD-05-worker.md) exécute désormais ce contrat dans un environnement isolé. Les poids sont acquis et hashés localement ([reçu CD-04](evidence/CD-04-assets-local.json)). Les smokes complets MPS couvrent C/D jusqu’à 1024², E sans diffusion, deux requêtes réutilisées et une annulation. Ces résultats techniques ne sélectionnent pas l’intensité et ne qualifient pas Windows. Le contrat numérique ci-dessus reste celui des pilotes.
