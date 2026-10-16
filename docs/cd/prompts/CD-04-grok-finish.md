# Terminer CD-04 sans shell ni réseau

Reprends la même session CD-04. Aucun des trois fichiers attendus n'a été livré ; le CLI s'est arrêté `cancelled` au moment de demander une commande. N'appelle plus Execute/shell, ne lis pas l'environnement, n'utilise pas de réseau ou de sous-agent. Utilise uniquement Read et Write/Edit sur le périmètre déjà autorisé.

Les données publiques nécessaires sont préparées dans `docs/cd/evidence/CD-04-sdxl-asset-metadata.json` : 20 assets, révision épinglée, vrais SHA-256 des petites configurations, SHA-256 LFS déclarés pour les quatre poids fp32, somme 13 878 887 319 octets. Aucun poids SDXL téléchargé. Réutilise exactement ces valeurs sans les réinventer. Le lock Sesqui `scripts/creative_detail/sesqui-smoke-lock.json` contient les fichiers et hashes locaux vérifiés. Les règles de disposition et de runtime sont celles du mandat CD-04 initial.

Avec au maximum trois lectures complémentaires, écris les trois fichiers autorisés : `scripts/creative_detail/manifest.yaml`, `scripts/creative_detail/requirements.txt`, `docs/cd/CD-04-assets.md`. Ne recommence pas une recherche générale. Respecte les champs existants de ModelManifest : le parent exécutera la validation Python et te renverra les erreurs si nécessaire. Dans le rapport, indiquer validation de schéma par le parent encore en attente, sans inventer de commande exécutée. Documenter l'acquisition et la vérification offline restant à faire, hashes distants vs locaux, licences séparées et absence d'admission produit.

Modèle effectif attesté par le reçu CLI précédent : grok-4.7-build-fast. Effort fournisseur par défaut. Écris les fichiers avant de conclure. Aucun autre fichier, image, secret, accès hors dépôt ou configuration globale.
