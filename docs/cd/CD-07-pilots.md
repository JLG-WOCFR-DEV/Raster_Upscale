# CD-07 — quatre portraits pilotes, 28 sorties

Les 28 exécutions locales ont réussi le 25 septembre 2026 : quatre portraits, sept bras, aucune nouvelle seed ni reprise d'un échec. Les huit cas réservés restent sans sortie de modèle. [Reçu complet par cas](evidence/CD-07-pilots.json), [contrôles des lecteurs](evidence/CD-07-reader-build.json).

## Constat technique

Sorties RGB 8 bits exactement ×2 : 1024² pour les deux cas HR, 896² pour les deux sources LR natives. Les fichiers, hashes, références présentes/absentes, révisions des modèles et paramètres concordent avec le plan. Les quatre variantes C/D reçoivent le même bruit initial sur chaque cas ; six ou dix étapes selon intensité. E réalise zéro étape sans charger de débruiteur. Le hash du nouveau worker est identique sur ses vingt exécutions.

Les 24 runs B/C/D/E ont une provenance qualifiée. Les quatre SeedVR2 restent non qualifiés pour le seul cache Metal système que MLX ne peut isoler ; leurs checkpoints et leur code sont identifiés et vérifiés. Ce motif n'est pas retiré. La précision est vérifiée sur les 28 runs.

| Bras | Réussites | Durée totale observée par portrait |
| --- | --- | --- |
| A — SeedVR2 actuel | 4/4 | 37,6–63,1 s |
| B — SD latent ×2 | 4/4 | 16,8–25,6 s |
| C — Sesqui, finition 0,20 | 4/4 | 60,0–74,4 s |
| C — Sesqui, finition 0,35 | 4/4 | 72,6–100,6 s |
| D — bicubique latent, finition 0,20 | 4/4 | 110,2–306,6 s |
| D — bicubique latent, finition 0,35 | 4/4 | 104,2–140,4 s |
| E — Sesqui sans finition | 4/4 | 20,8–25,9 s |

Ces totaux incluent vérification des assets, chargement, inférence et fermeture. Les caches et la disponibilité du Mac ont varié ; plusieurs chargements ont ralenti en cours de campagne. Ce tableau n'est pas un benchmark isolé de vitesse entre méthodes. Les snapshots MPS ne mesurent pas un pic mémoire. Aucun résultat Windows/CUDA n'est présenté.

Les métriques de référence enregistrées par le cœur restent séparées des avis humains. Les cas LR n'ont aucune référence HR artificielle. LPIPS n'a pas été ajouté à cette passe. Aucune intensité, préférence ou décision d'admission n'est déduite de ces nombres.

## Lecture prête

Dossier local : `output/creative-detail-pilot-readers-v1`.

- `reader-1/index.html` : première lecture indépendante, 32 paires.
- `reader-2/index.html` : seconde lecture, côtés inversés et ordre différent.
- `operator-only` : clé de correspondance et intégrité, hors des dossiers lecteurs.

Chaque lecteur commence par l'image entière puis inspecte les ROI cils/peau à 1:1. Il remplit cinq champs obligatoires par paire, peut déclarer une zone non jugeable et ajoute ses notes. Le bouton de verrouillage exporte seulement le JSON des réponses. [Commandes et import immuable](CD-06-campaign.md).

Les images FEI restent locales, sans ZIP ni redistribution. La clé et les références HR sont absentes des dossiers lecteurs. Ne pas dévoiler la correspondance avant le verrouillage des deux lecteurs. Les contrôles navigateur utilisent des bulletins synthétiques séparés ; aucun vote humain n'a été saisi dans cette étude.

Cette enveloppe mixte réutilise les records et contrôles du Lab, mais n'est pas présentée comme un bundle benchmark cœur audité. La seconde passe de fidélité avec références et la preuve de validation réservée restent ultérieures. CD-08 exige les lectures pilotes pour figer une intensité globale et les plafonds pratiques ; CD-10 reste nécessaire avant exposition dans l'app.
