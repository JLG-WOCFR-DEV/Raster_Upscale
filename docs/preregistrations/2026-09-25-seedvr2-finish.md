# Essai ciblé : SeedVR2 puis finition SDXL à taille constante

25 septembre 2026, avant toute sortie de cette nouvelle recette. Le propriétaire
accepte l'orientation issue des dix fiches du pilote précédent. Ces fiches sont
connues ; aucun résultat de la présente recette ni cas réservé n'a été consulté.

## Contrat fixé

- Quatre pilotes existants uniquement : hr-01, hr-02, lr-01, lr-02. Réutiliser
  leurs quatre sorties SeedVR2 A déjà hashées ; ne pas les recalculer.
- A : sortie SeedVR2 originale, 1024² ou 896².
- F : A → VAE SDXL (mode) → finition SDXL img2img 0,10 → décodage, même taille.
- V : A → même VAE SDXL (mode) → décodage, sans bruit ni débruiteur. Témoin
  technique pour distinguer la reconstruction VAE de la finition générative.
- Aucun Sesqui ni agrandissement supplémentaire dans F/V. Aucun masque,
  mélange de pixels, retouche faciale, netteté ajoutée, recadrage ou tuilage.
  La finition reste plein cadre ; cils et peau sont les zones d'évaluation.
- SDXL base et VAE : révision 462165984030d82259a11f4367a4eed129e94a7b,
  assets locaux vérifiés et runtime épinglé du pilote précédent. Aucun téléchargement.
- MPS fp32, pas de fallback CPU d'opérateur ; stockage CPU entre phases GPU.
  Facteur VAE 0,13025 appliqué une fois à l'encodage, retiré une fois au décodage.
- Euler, 30 pas nominaux, intensité unique 0,10 (3 pas effectifs), guidance 1,
  prompts vides. Seed déjà fixée pour chaque cas, RNG CPU transféré vers MPS.
  V : zéro pas, zéro bruit, aucun UNet ni encodeur de texte chargé.
- RGB 8 bits, dimensions multiples de 32, entrée/sortie 256–1024, exactement ×1.
  Formats, géométrie ou paramètres hors contrat refusés avant chargement lourd.
- Une sortie F et une V par cas, sans retry automatique ni choix de seed.
  Échec conservé, campagne arrêtée en cas d'erreur. Smoke synthétique 1024²
  avant portraits ; toute correction technique est datée avant la reprise.

## Lecture courte et décision

Quatre comparaisons F/A seulement, une par portrait ; modèles masqués, un F à
gauche et un à droite dans chaque strate. Seed de présentation 2026092508.
Source LR et mêmes ROI cils/peau fixées avant le premier pilote. Les images
entières restent disponibles à 1:1. Champs existants conservés ; l'importeur
valide quatre réponses grâce au manifeste propre à cette nouvelle étude.

Le témoin V est conservé pour le diagnostic technique, sans ajouter quatre
fiches au lecteur. Ne pas exposer les noms des côtés ni classer F avant les votes.
Pas d'obligation de lecture immédiate ; aucun vote automatique. Un lecteur
donne un signal de mise au point, jamais une admission produit.

Orientation favorable seulement si F est préféré globalement sur au moins trois
des quatre cas, avec majorité stricte pour cils et peau sur au moins trois cas
jugeables par axe, et aucun changement majeur d'identité/expression signalé pour
F. Les absences et égalités ne sont pas des victoires ; sous-ensemble incomplet
rapporté tel quel. Sinon suspendre cette recette sans ouvrir les huit réservés.
Un résultat favorable appelle une validation indépendante préenregistrée sur
les huit réservés et une qualification Windows ; il ne les remplace pas.

## Coût et preuves

Huit nouveaux runs maximum (quatre F, quatre V), hors smoke synthétique.
Conserver entrée et sortie, hashes des runs parents A, assets et code, paramètres,
durées par phase, précision/device effectifs, erreurs et allocations MPS nommées
comme telles (pas un pic). Images locales uniquement, pas de redistribution FEI.
Ancien prototype, lecteurs et votes intacts ; nouveau modèle externe au Lab,
hors catalogue app. Cette recette remplace pour cet essai l'hypothèse d'une
chaîne SeedVR2 → Sesqui avec second agrandissement : conserver la bonne base
à sa résolution finale réduit les transformations à évaluer.
