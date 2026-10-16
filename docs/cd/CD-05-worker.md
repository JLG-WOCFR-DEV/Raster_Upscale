# CD-05 — worker SDXL/Sesqui local

Le worker persistant `src/raster_upscale/workers/sdxl_sesqui_persistent.py` est implémenté et exécuté dans le Lab, hors catalogue de l'app. Rédaction par la tâche Codex principale ; Sol `high` reste l'affectation de roadmap, pas un modèle réellement attesté pour cette livraison.

## Résultats techniques

[Reçu des smokes et du cycle de vie](evidence/CD-05-mps-smokes.json).

| Entrée synthétique | Bras | Sortie | Étapes effectives | Durée totale observée |
| --- | --- | --- | --- | --- |
| 256 × 256 | Sesqui + finition 0,20 | 512 × 512 | 6 | 104,5 s |
| 384 × 384 | Sesqui + finition 0,20 | 768 × 768 | 6 | 81,9 s |
| 512 × 512 | Sesqui + finition 0,20 | 1024 × 1024 | 6 | 130,9 s |
| 256 × 256 | Bicubique latent + finition 0,35 | 512 × 512 | 10 | 67,4 s |

Ce sont des durées de contrôles techniques, chargement inclus, avec caches/conditions différents ; aucune comparaison de vitesse entre tailles n'en est déduite. Chaque phase de calcul est attestée MPS fp32, sans repli CPU d'opérateur. Les modules sont stockés en RAM entre les phases GPU pour tenir sur le Mac 24 Gio. Cela ne constitue pas un pic mémoire mesuré. L'allocation MPS courante et celle du pilote Metal restent nommées comme telles.

La première exécution 256 était techniquement réussie mais sa provenance était non qualifiée : l'empreinte du code Diffusers manquait. Elle est conservée ; le worker a été corrigé et les trois exécutions suivantes sont qualifiées. Les bras C et D de même seed/taille reçoivent le même hash de bruit, ajouté une seule fois.

Le bras E a réussi deux requêtes dans la même session : intensité effective nulle, zéro étape, aucun UNet ni encodeur de texte chargé. Une troisième requête interrompue par le cœur produit `JobInterrupted`, un run `failed` explicite et aucune sortie déclarée. La session est ensuite fermée.

## Contrat effectif

Les 26 assets sont vérifiés avant tout import Sesqui. Versions runtime imposées, chargement local. VAE par mode, facteur 0,13025 appliqué une fois avant le redimensionnement latent ; latents déjà normalisés transmis à Diffusers, division unique avant décodage. Euler, prompts vides, guidance 1, RNG CPU transféré sur MPS. Aucun redimensionnement correctif, padding, tuilage ou restauration de visage.

RGB 8 bits uniquement, entrée 256–512 multiple de 32, sortie exactement ×2. Les paramètres inconnus, formats alpha/16 bits, dimensions incompatibles, sources altérées et sorties hors du run ou déjà présentes sont refusés. Les erreurs lourdes restent des échecs techniques, sans changement silencieux de configuration.

## Vérification et portée

Tests ciblés du worker et du runner, Ruff et mypy ; [gate complet réussi](evidence/CD-source-gate-r2.json) : 1 153 Python, 275 frontend, 98 Rust. Les scripts de campagne/lecture ajoutés pendant le gate ont leurs tests ciblés séparés. Scripts reproductibles : `smoke_pipeline.py`, `smoke_lifecycle.py`, `run_pilots.py` dans `scripts/creative_detail`.

Aucune conclusion sur les portraits à partir de ces motifs synthétiques. Le choix d'une intensité nécessite les lectures humaines pilotes ; l'admission app et la qualification Windows/CUDA restent ultérieures.
