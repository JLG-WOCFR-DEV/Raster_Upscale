# SeedVR2 puis finition légère : prototype et quatre paires prêts

**Suite du 26 septembre :** les quatre réponses humaines sont maintenant
verrouillées et importées. [Décision finale du pilote](CD-08-finish-decision.md) :
SeedVR2 seul préféré 4/4 ; arrêt de cette finition SDXL, sans test des réservés.
Le reste de cette page conserve le constat technique du 25 septembre.

25 septembre 2026. [Contrat figé avant calcul](../preregistrations/2026-09-25-seedvr2-finish.md).
Huit nouveaux runs réussis sur les quatre pilotes : quatre finitions SDXL 0,10
et quatre témoins VAE sans diffusion. Les sorties SeedVR2 initiales sont réutilisées
sans nouveau calcul. Aucun des huit cas réservés n'a été traité.

[Preuve des runs et liens vers les records locaux](evidence/CD-08-finish-pilots.json).
[Smoke synthétique 1024² F/V](evidence/CD-08-finish-smoke.json).

La sortie reste exactement à la taille de la base SeedVR2 : 1024² ou 896²,
RGB 8 bits. MPS fp32 attesté pour encodage, finition et décodage ; pas de fallback
CPU d'opérateur. La finition utilise trois étapes effectives et une addition de
bruit. Le témoin VAE n'utilise ni bruit ni débruiteur. Aucun redimensionnement
latent, Sesqui, masque, mélange ou filtre de netteté supplémentaire.

Durées totales observées, vérification des assets et chargement inclus :
54,3–104,4 secondes pour F ; 19,0–23,8 secondes pour V. Le contrôle du dépôt
tournait en parallèle : ces nombres ne sont pas une comparaison de vitesse
isolée. Les allocations MPS enregistrées ne sont pas des pics mémoire mesurés.

Les nouveaux runs de finition n'ont aucun motif de provenance non qualifiée.
Les runs parents SeedVR2 conservent toutefois leur exception de cache Metal
système non isolable. La seconde passe ne supprime pas cette limite de la chaîne.

## Lecture courte

`output/seedvr2-finish-readers-v1/reader-1/index.html` : **quatre paires F/A**,
une par portrait, côtés contrebalancés par strate, noms de modèles masqués.
La source affichée reste l'entrée LR initiale et les ROI sont celles fixées avant
le premier pilote. Le témoin V reste hors du lecteur ; aucune fiche supplémentaire.
Les anciens lecteurs et les dix réponses précédentes sont conservés séparément.

Contrôle du navigateur réel : les quatre paires et leurs huit vues cils/peau
chargent ; largeur affichée égale à la largeur native pour chaque ROI. Navigation
aller/retour vérifiée, retour à la première image entière, tous les champs vides.
Aucun vote d'essai dans cette nouvelle étude. Le serveur ne publie que `reader-1`,
sur localhost ; clé et références HR restent dans le dossier opérateur.

Lecture disponible quand le propriétaire le souhaite. L'essai réutilise des
portraits et une base déjà vus : masquer les noms n'efface pas cette familiarité.
Aucune préférence, amélioration visuelle ou admission produit n'est encore attestée.
Windows reste à qualifier. Le critère pilote fixé à l'avance décidera si une
validation distincte est justifiée ; aucun classement automatique n'est produit.

## Réalisation

Grok 4.7, effort demandé `low`, a rédigé la [fiche préalable](CD-08-finish-brief.md)
sur contrat textuel, sans image : [reçu CLI](evidence/CD-08-finish-grok.json).
Le parent a corrigé deux formulations et réalisé protocole, worker distinct,
runner, lecteur court et contrôles. Le modèle/effort effectif du parent n'est pas
attesté par un reçu de lancement ; aucune exécution Sol n'est revendiquée.

Tests ciblés : 49 réussites, dont 15 nouveaux contrôles du worker et du lecteur
court ; Ruff et mypy passent. [Contrôle complet réussi](evidence/CD-08-finish-source-gate.json) :
1 181 tests Python réussis, deux skips admis, 275 tests frontend, 98 Rust,
couverture 82,89 %, code de sortie 0. [QA du lecteur](evidence/CD-08-finish-reader.json).
