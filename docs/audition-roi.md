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

Après un upscale macOS, si un plan d’audition hashé existe déjà pour la même source, le run
recopie `audition-roi-plan.json` et `audition-roi-lab.json` à côté de `run.json` (géométrie,
candidats, runtime, cache hit). Le mode Lab les affiche. Aucun score n’y est ajouté. Un
chercheur reconstitue la zone depuis le dossier de preuve / le ZIP, sans l’UI.

## Identité de cache

Une sortie d’audition ne peut être réutilisée qu’après résolution du runtime. Sa clé SHA-256
canonique comprend :

1. le SHA-256 et les dimensions orientées de la source ;
2. l’échelle, la zone, le crop de contexte et la zone de sortie ;
3. le modèle et le SHA-256 de la recette candidate ;
4. l’identité du traitement qui ne retient que la graine et les opérations pouvant changer les
   pixels ;
5. l’identifiant, le provider, le device, le dtype et l’empreinte du runtime résolu.

Le label `A/B/C/D`, le nom de fichier et le chemin absolu n’entrent pas dans la clé. Le SHA-256 de
recette reste enregistré pour la provenance, mais une différence purement descriptive de domaine
ne suffit pas à fabriquer un candidat. Deux recettes qui exécutent le même modèle, les mêmes
opérations et les mêmes paramètres ont la même identité de traitement et sont refusées : leur
présenter deux lettres différentes fabriquerait une comparaison sans différence de pixels.

## Orchestration et interface macOS

La commande locale `audition run` exécute séquentiellement deux à quatre candidats via le même
orchestrateur que les rendus complets. Chaque candidat garde son résultat ou son erreur ; une
réponse partielle reste donc inspectable. Une annulation coopérative conserve les sorties de cache
déjà vérifiées et un nouvel essai ne recalcule que les candidats absents, altérés ou produits par
un autre runtime. Le cache est borné en nombre d’auditions et en octets, et sa purge refuse les
arbres symboliques ou sans plan vérifiable.

Dans l’application macOS, `Tester une zone` ouvre un dialogue local après chargement de l’image.
La zone carrée se déplace au pointeur, au clic ou au clavier, par pas de 1 pixel source et de
10 pixels avec `Maj`. L’utilisateur choisit au moins deux traitements distincts : `Fidèle`, `Net`
et, si SeedVR2 est réellement disponible, `Photo IA`. Cette dernière reste explicitement
expérimentale et générative. Le calcul affiche une activité, une progression bornée et une action
d’annulation. Les sorties réussies sont présentées avec l’original exact, `Côte à côte`, `Wipe`
et `Différences RVB écran`, en `Ajuster` ou vrai `1:1`. À 1:1, le glisser direct et
`Espace + glisser` déplacent les images et le pan reste synchronisé dans la grille.

Le mode aveugle mélange les candidats sous les lettres A/B/C/D et masque leur durée ainsi que
l’état du cache. Il ne choisit aucun gagnant automatiquement et n’extrapole aucune métrique à
l’image complète. L’utilisateur peut désigner un résultat réussi ; l’app prépare alors le profil
exact et rend les réglages complets visibles, mais ne lance jamais le rendu complet.

AE4.0 couvre le contrat, la géométrie, l’identité de cache et le crop local. AE4.1 ajoute
l’orchestration, le cache vérifié, la commande machine, le pont Tauri et l’interface macOS de
sélection/comparaison. AE4.2 ajoute la zone source exacte hashée, l’aveugle A/B/C/D, les vues
original/wipe/différence, le pan synchronisé et la préparation explicite du traitement choisi.
AE4 est terminé ; aucun claim de supériorité sur Topaz n’en découle.
