# Livraison locale Mac — 26 septembre 2026

Le paquet a été reconstruit avec l’état actuel du dépôt et ouvert depuis sa copie
de livraison. Il embarque les parcours Simple/Lab, Lanczos, les exports 8/16 bits,
la file, la bibliothèque, les comparateurs et la gestion des modèles déjà présents
dans les sources. SeedVR2 reste le moteur créatif expérimental optionnel.

La [décision issue des quatre votes](../../cd/CD-08-finish-decision.md) arrête la
finition SDXL à taille constante : SeedVR2 seul est préféré dans les quatre cas.
Cette recette n’est pas ajoutée à l’app. Les pistes de recherche conditionnelles
ne sont pas des blocages de cette livraison locale.

## Livrables

- App testée : `output/app-final-2026-09-26/Raster Upscale.app`.
- Archive : `output/app-final-2026-09-26/Raster-Upscale-Mac-arm64-2026-09-26.zip`.
- [Notice courte](NOTICE.md), incluse dans l’archive.
- [Reçu du build](build-receipt.json), [intégrité de l’archive](archive-receipt.json),
  [contrôles natifs](native-qa.json), [688 empreintes des sources](source-snapshot.json).
- Ancien paquet conservé dans `output/app-final-2026-09-26/previous-Raster Upscale.app`.

Build Portly `tmp_f62369bc`, exit **0**, terminé à 00:26:10 UTC.
Le helper est testé après déplacement hors dépôt : PNG8, PNG16, TIFF16,
refus JPEG/WebP16 ; trois démarrages du contrôleur Rust passent également.
La copie livrée passe `codesign --verify --deep --strict`.

Empreinte frontend signée :
`517b30ad935d2006e1d6fcc694c9500f9dbef9f984d7692b00aa25d0aee92418`.
Empreinte helper signé :
`af42a23d5ed2aa22111838e187cfe0d4ae55174a90cde1198bcb005d58c6d618`.

## Vérification dans l’app livrée

Trois traitements lancés par l’interface native réussissent : PNG8 et TIFF16
320 × 240 vers PNG 640 × 480, puis portrait public 512 × 512 vers PNG 1024 × 1024
avec SeedVR2. Les fichiers sont relus ; la sortie du TIFF est bien `uint16`.
Les empreintes des originaux restent identiques. Les records attestent le helper
de la copie livrée ; SeedVR2 atteste `mlx-metal`, fp16, aucun fallback.

Le comparateur 1:1, la comparaison Lanczos/SeedVR2 et sa fermeture par Échap sont
vérifiés. Après fermeture par le menu natif, l’app disparaît de l’inventaire,
redémarre depuis le même paquet et rouvre le résultat avec son empreinte conforme.
Le catalogue affiche les deux moteurs prêts sur ce Mac.

Les tests natifs du 18 septembre sur file/pause/reprise, exports multiples et
recadrage restent des preuves historiques ; ils n’ont pas tous été rejoués sur ce
paquet. Les contrôles automatisés couvrent les sources de cette livraison.

## Portée et limites

Usage local Mac Apple Silicon ; signature ad hoc, sans notarisation ni publication.
Windows, Intel, compte vierge et VoiceOver ne sont pas qualifiés ici. Les poids et
le runtime MLX SeedVR2 restent dans l’installation locale séparée : l’archive ne
les distribue pas. La reproductibilité SeedVR2 conserve la réserve connue sur le
cache de kernels Metal géré par le système.

La durée affichée immédiatement après le traitement SeedVR2 est 171 s ; après
réouverture elle est 149 s, issue des 148,63 s du record moteur, hors certains
coûts applicatifs. Ce sont deux périmètres de durée différents, pas une mesure de
performance isolée ; ce libellé reste à harmoniser lors d’un prochain correctif.

Grok 4.7 a préparé la notice sur faits textuels, effort demandé `low`, sans image,
puis la tâche principale l’a relue et corrigée. [Reçu effectif](grok-receipt.json).
Les sources applicatives n’ont pas été modifiées pendant cette finalisation :
les 688 empreintes sont inchangées entre le début du build et sa vérification.

## Validation complète

`scripts/check-local.sh`, Portly `tmp_e685c53d` : **exit 0**, 1 181 tests Python
réussis / 2 skips prévus, 275 tests frontend et 98 tests Rust réussis. Couverture
affichée : 83 % (arrondi). Durée totale : 1 393 s. [Reçu](source-gate.json).
Journal : `output/app-final-2026-09-26/source-gate.log`.

La [clôture documentaire déléguée à Grok](CLOTURE-GROK.md) a été rédigée en effort
faible à partir de faits anonymisés ; son résultat de gate a été complété par la
tâche principale après terminaison. [Reçu Grok](grok-closure-receipt.json).
