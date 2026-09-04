# Dimensions desktop — contrat AE9.0

Le lot AE9.0 prépare les dimensions personnalisées pour macOS puis Linux. Il étend le
contrôleur Python local et la CLI, **pas encore les commandes Tauri ni les contrôles React**.
L’app livrée conserve donc ses boutons ×2/×4. Aucun modèle n’est installé ou téléchargé.

## Un seul calcul de géométrie

La source de vérité reste `BatchGeometryRequest` → `build_batch_plan`, déjà utilisée par
`batch run`. Ni JavaScript ni Rust ne doivent recalculer les pixels, l’orientation EXIF,
le nom disponible ou le hash du plan.

| Cible exclusive | Options desktop | Règle existante du cœur |
| --- | --- | --- |
| Facteur | `--scale 2` ou `--scale 4` | Multiplication des deux dimensions |
| Pixels | `--width`, `--height`, ou les deux | Une seule valeur conserve les proportions ; deux valeurs imposent le rectangle exact |
| Bord long | `--long-edge` | Conservation des proportions, arrondi au pixel |
| Mégapixels | `--megapixels` | Surface cible, proportions conservées, surface réelle consignée |
| Impression | `--physical-width` et/ou `--physical-height`, `--physical-unit`, `--ppi` | Conversion en pixels puis même règle que les dimensions |
| Dimensions d’origine | `--restore-1x` | Même largeur et hauteur après orientation |

Le contrôleur exige une cible explicite, des valeurs positives finies et, pour l’impression,
une unité explicite (`cm`, `mm` ou `in`). Les options répétées, les modes mélangés et les
champs incomplets sont rejetés. Les facteurs libres ne sont pas ajoutés à l’app dans ce lot.
Le cœur utilise l’arrondi **au plus proche, demi-entier vers l’entier pair** : 8×6 demandé en
largeur 6 donne 6×4, pas 6×5. Les dimensions de calcul sont celles de l’image orientée.

`restore-1x` est une cible, pas une promesse de restauration : son effet dépend du traitement.
Lanczos fidèle à taille inchangée ne devient pas un restaurateur neuronal. Le manifeste du
moteur décide si une géométrie arbitraire est admissible ; les capacités déclarées de SeedVR2
ne constituent pas une qualification matérielle obtenue dans ce lot.

## Prévisualiser puis confirmer le même plan

Le transport reste `DesktopExecutionRequest` v1, commande `batch.run`, avec les chemins
absolus, limites de requête et contrôles d’environnement existants. Les arguments terminent
toujours par `--json --progress jsonl`.

1. Envoyer les arguments complets du traitement avec `--dry-run` avant ce suffixe. La réponse
   contient `result.dry_run: true` et `result.plan`. Un plan inexécutable conserve ses contrôles
   et renvoie `preflight.failed`, code de sortie 2. Le contrôleur écrit ses fichiers de transport
   habituels ; aucun dossier de preuve ou fichier livré n’est créé et aucun modèle n’est chargé.
2. Afficher `plan.intent.inputs[*].geometry`, `destination`, `conflict_action`, les contrôles et
   `can_execute`. Le hash est `plan.plan_hash` ; ce n’est pas un hash calculé par l’interface.
3. Au lancement, envoyer les mêmes arguments sans `--dry-run`, avec
   `--expected-plan-hash <plan.plan_hash>`. Ce hash est **obligatoire pour l’exécution desktop
   des cibles autres que `scale`**. Les anciens clients ×2/×4 restent compatibles ; la CLI
   conserve l’option facultative pour ses usages directs.
4. Le cœur reconstruit le plan. Un hash différent renvoie `batch.configuration`, code 2, avant
   création d’une session ou d’une sortie. L’app devra proposer une nouvelle prévisualisation
   et une nouvelle confirmation ; elle ne doit pas remplacer le hash puis relancer en silence.

L’empreinte lie notamment source et métadonnées, dimensions, recette, manifeste, destination,
format, qualité et politique de conflit. Elle exclut le caractère « dry-run » et les sondes
volatiles comme l’espace disque disponible. Elle n’est ni une signature ni un verrou de fichier :
une concurrence après le contrôle reste régie par les vérifications d’entrée et la livraison
atomique existantes. Elle ne fige pas le contenu d’un fichier déjà présent à une destination
explicitement autorisée à être écrasée. Le parcours simple doit conserver `rename`.

## Livraison et preuves

- Le `plan_hash` de la réponse exécutée et du `batch.json` doit correspondre au plan confirmé.
- `items[*].input.geometry` conserve demande, source orientée, cible et facteurs effectifs.
- L’alias historique `scale` vaut `null` pour une cible autre que `scale` : ne jamais lui
  substituer ×2 ou ×4, y compris dans l’historique ou le comparateur.
- PNG/JPEG/TIFF conservent le PPI vérifié quand demandé ; WebP est refusé pour une taille
  physique. Les autres règles existantes restent applicables, notamment refus de l’alpha en
  JPEG et livraison vérifiée 8 bits uniquement. Voir [métadonnées](delivery-metadata.md).

## Prochain lot : branchement macOS, toujours ouvert

Le pont Tauri doit partager un constructeur d’arguments entre prévisualisation et exécution,
vérifier les réponses et restituer le plan exact. React doit garder ×2/×4 accessibles et ranger
les autres cibles sous une divulgation progressive, avec labels, validation et dimensions finales
lisibles. Toute saisie, nouvelle source ou nouveau dossier invalide le plan précédent ; les
réponses asynchrones périmées ne peuvent réactiver le lancement.

Avant de rendre les contrôles disponibles :

- vérifier que le sidecar livré comprend cette extension du protocole ; un ancien binaire doit
  donner une erreur bornée et une action de mise à jour/réparation, pas un calcul ×2 par défaut ;
- remplacer l’hypothèse `scale: 2 | 4` dans résultat, reprise, historique et comparaisons, sans
  perdre la géométrie ni casser les anciens runs ; les recettes restent des traitements séparés
  de la livraison, comme aujourd’hui ;
- expliciter la déformation si largeur **et** hauteur sont imposées, ainsi que les réductions ;
- garder l’audition ROI limitée à ses ×2/×4 qualifiés et expliquer son indisponibilité pour les
  autres cibles, sans tester un facteur différent en silence ;
- dériver l’estimation de ressources des pixels réellement planifiés, sans promesse de mémoire
  ou de vitesse équivalente aux RTX ;
- tester gestes, clavier, fenêtre étroite, erreurs, annulation et vrai rendu depuis le bundle.

Les livraisons multiples, presets de destination, noms à tokens et qualification couleur/16 bits
restent dans AE9. Ce contrat ne ferme ni AE9 ni le challenge Topaz AE5.

## Validation locale du contrat

`tests/test_desktop_geometry.py` lance le contrôleur réel et son processus CLI. La matrice
compare les intentions et hashes de prévisualisation CLI/desktop, puis le fichier Lanczos et
la preuve livrés. Elle couvre les six modes, les arrondis demi-entiers, l’orientation, l’alpha,
le PPI, les requêtes invalides et les plans périmés (source, taille, recette, qualité, collision).
Toutes les images sont de petites fixtures synthétiques locales ; ce sont des tests de contrat,
pas des mesures de qualité, de performance Apple Silicon ou de supériorité sur Topaz.
