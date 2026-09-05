# Dimensions desktop — contrat AE9.0 et intégration macOS AE9.1

AE9.0 expose les dimensions personnalisées dans le contrôleur Python local et la CLI.
AE9.1 les raccorde au parcours mono-image macOS : réglages, vérification, rendu, historique et
comparateur. Les boutons ×2/×4 restent directs ; les autres modes se trouvent sous
`Dimensions personnalisées`. La file d’attente et l’audition ROI restent limitées à ×2/×4.
Aucun modèle n’est installé ou téléchargé par cette extension.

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
   création d’une session ou d’une sortie. L’app demande une nouvelle vérification et une
   nouvelle confirmation ; elle ne remplace pas le hash pour relancer en silence.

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

## Intégration macOS AE9.1

`preview_upscale` reçoit la requête et un `operationId`. Le pont partage son constructeur
d’arguments avec `run_upscale` et valide la source, la destination, la géométrie et le hash
renvoyés. La vérification appelle la CLI du runtime sélectionné dans un sous-processus en
lecture seule limité à 20 secondes ; les sondes préalables ont leurs propres délais bornés.
`cancel_upscale` peut interrompre cette vérification sans exposer de PID. Le rendu utilise
ensuite le contrôleur persistant et le hash confirmé. Aucun calcul de pixels n’est dupliqué.

Le bouton principal passe de `Vérifier la sortie` à `Créer la version W × H`. Choisir le dossier
ne lance que la vérification. Une modification de source, cible, recette, format ou destination
invalide immédiatement l’approbation ; un aller-retour A → B → A ne ressuscite pas une réponse
asynchrone. Un rendu échoué ou annulé exige également une nouvelle vérification.

Les champs ont des labels, une validation après interaction et une soumission par Entrée.
La virgule décimale française est acceptée. La demande d’un rectangle exact et les réductions
sont signalées ; le plancher de ressources utilise les pixels réellement planifiés. La roue,
l’annulation et le nouvel essai accompagnent la vérification. Le bouton principal reste
accessible sous la barre d’outils, y compris en fenêtre étroite.

## Presets et nommage macOS AE9.2

Le volet `Nommage et presets de livraison` conserve le parcours automatique et propose un
nom personnalisé avec `{name}`, `{width}`, `{height}` et `{index}`. Le cœur Python est l’unique
autorité pour le nom final. La requête Tauri transmet `nameTemplate`, le plan et le résultat
vérifient cette valeur contre la preuve ; l’historique la restaure sans inférer une règle depuis
le nom de fichier. Tout changement invalide la confirmation, y compris un aller-retour A → B → A.

Les presets enregistrent dimensions, format, dossier et règle, jamais la source, le moteur,
la recette ni le hash d’approbation. Leur application prépare les champs et demande une nouvelle
vérification ; elle ne crée aucun fichier. Le registre local versionné v1 contient au plus
20 presets, accepte création/remplacement explicites et suppression annulable. Une donnée
invalide, un stockage refusé ou un conflit entre fenêtres conserve le registre et affiche une
erreur avec rechargement possible. Le dossier est revérifié par le pont natif à chaque plan.
Il s’agit du stockage local de l’app, sans synchronisation cloud ni export intermachines.

Les tests de pont réel parcourent les six modes de dimensions avec un nom à jetons, encodent
les pixels attendus et rouvrent leur preuve. Les tests du contrôleur couvrent aussi les noms
non portables, les règles modifiées, les collisions et l’absence de mutation en cas de refus.
La file d’attente et les livraisons multiples depuis un master restent des lots distincts.

Les résultats et reprises conservent la demande de géométrie. L’alias `scale` devient nullable,
sans substitution ×2 dans les légendes ou le comparateur. Les anciens runs ×2/×4 restent lisibles.
Les recettes importées/exportées restent des traitements, séparés de la taille de livraison.
Une réponse d’un ancien sidecar incompatible échoue explicitement, sans rendu de secours.

Les livraisons multiples, presets de destination, noms à tokens et qualification couleur/16 bits
restent dans AE9. Ce contrat ne ferme ni AE9 ni le challenge Topaz AE5.

## Validation locale du contrat

`tests/test_desktop_geometry.py` lance le contrôleur réel et son processus CLI. La matrice
compare les intentions et hashes de prévisualisation CLI/desktop, puis le fichier Lanczos et
la preuve livrés. Elle couvre les six modes, les arrondis demi-entiers, l’orientation, l’alpha,
le PPI, les requêtes invalides et les plans périmés (source, taille, recette, qualité, collision).
Toutes les images sont de petites fixtures synthétiques locales ; ce sont des tests de contrat,
pas des mesures de qualité, de performance Apple Silicon ou de supériorité sur Topaz.

Le 5 septembre 2026, la validation AE9.1 comprend :

- gate local complet : 654 tests Python, 2 skips autorisés, couverture 82,93 % ; 47 tests Rust
  et 86 tests Vitest ;
- 16 parcours Playwright existants, avec contrôle de la cible personnalisée et du bouton
  sticky en fenêtre étroite ; l’attente de disponibilité du bouton de vérification des modèles
  remplace une frappe prématurée sur un bouton désactivé pendant le rafraîchissement ;
- contrôles navigateur à pont simulé : modes de saisie, Entrée, annulation, réponses périmées,
  changement de format, échec/reconfirmation, géométrie/hash transmis et nouvelle version ;
- tests Rust avec vrais rendus et réouvertures pour les six modes, les arrondis, les collisions
  après prévisualisation et l’annulation du sous-processus ;
- bundle reconstruit avec sidecar intégré, signature ad hoc vérifiée et parcours natif réel :
  fixture 160×120, largeur demandée 600, plan 600×450 sans création de fichier, rendu PNG
  600×450 vérifié par ImageIO/sips, puis `Rouvrir le résultat` avec la largeur 600 restaurée,
  aucun facteur inventé et le comparateur à 600×450 ;
- revue visuelle large/étroite, thèmes clair/sombre, détecteur Impeccable sans signalement sur
  les composants modifiés ; React Doctor reste à 75/100, avec dette structurelle préexistante.

Ces validations ne qualifient ni les dimensions arbitraires de SeedVR2/MLX, ni le 16 bits, ni
la couleur de bout en bout. Une signature ad hoc locale n’est pas une notarisation Apple.
