# Audition locale d’une zone

AE4 compare deux à quatre traitements sur une petite zone avant de préparer un rendu complet.
Le contrat `audition-roi-plan-v1` fige d’abord la géométrie et l’identité de calcul ; il ne
constitue ni un classement, ni une recommandation, ni une preuve que le rendu complet sera
identique hors de la zone inspectée.

## Géométrie figée

- La sélection est convertie en coordonnées entières de la source après application de son
  orientation EXIF. Les pourcentages d’interface ne sont jamais une identité de calcul.
- Chaque côté de la zone mesure de 32 à 1 024 pixels source.
- Une marge de contexte de 16 à 128 pixels entoure la zone. Par défaut, elle vaut un huitième du
  plus grand côté, arrondi vers le haut puis borné. Aux bords de l’image, seule la marge est
  tronquée ; la zone demandée ne se déplace pas.
- `crop` décrit l’entrée réellement envoyée au moteur. `output_roi` décrit exactement la partie à
  extraire de sa sortie agrandie pour comparer les candidats sans leur marge de contexte.
- Les quatre rectangles restent exprimés dans la même orientation visuelle. Un changement de
  source, de dimensions ou de SHA-256 invalide le plan avant tout calcul.

Le crop local est écrit en PNG privé `0600`. Les pixels sont normalisés selon l’orientation EXIF,
l’alpha et le profil ICC sont conservés, tandis que l’EXIF, le GPS et les miniatures sont retirés.
Cette copie est un artefact temporaire de calcul, pas une sortie utilisateur ni une preuve de
livraison.

## Identité de cache

Une sortie d’audition ne peut être réutilisée qu’après résolution du runtime. Sa clé SHA-256
canonique comprend :

1. le SHA-256 et les dimensions orientées de la source ;
2. l’échelle, la zone, le crop de contexte et la zone de sortie ;
3. le modèle et le SHA-256 de la recette candidate ;
4. l’identifiant, le provider, le device, le dtype et l’empreinte du runtime résolu.

Le label `A/B/C/D`, le nom de fichier et le chemin absolu n’entrent pas dans la clé. Deux candidats
ayant la même identité moteur-recette sont refusés : leur présenter deux lettres différentes
fabriquerait une comparaison sans différence de traitement.

## États attendus

Le futur propriétaire desktop expose `préparation`, `calcul`, `partiel`, `terminé`, `annulé` et
`échec récupérable`. Chaque candidat garde son propre résultat ou erreur. Une annulation conserve
les sorties de cache déjà vérifiées ; un nouvel essai ne recalcule que les candidats absents ou
invalides. Le choix d’un gagnant ne lance jamais le rendu complet : il prépare seulement la même
recette dans l’écran Upscale.

AE4.0 couvre le contrat, la géométrie, l’identité de cache et le crop local. L’orchestration des
deux à quatre moteurs, l’interface de sélection et la préparation du gagnant restent nécessaires
avant de marquer AE4 terminé.
