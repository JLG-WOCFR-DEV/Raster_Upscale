# Raster Upscale · macOS U1

Application Tauri 2 locale pour agrandir une image depuis un Mac sans passer par le terminal.
Le [guide utilisateur](../docs/GUIDE_UTILISATEUR.md) décrit le premier résultat, la reprise,
le cache d’aperçus et les limites actuelles. Quatre objets restent distincts : le **résultat**
dans le dossier choisi, la **preuve** dans `.raster-upscale-evidence` à côté, l’**aperçu**
écran (cache `comparison-previews-v1`, hors preuves) et les **poids** (écran Modèles). Oublier
un raccourci n’efface aucun livrable. Ne vide pas le dossier de preuve pour réparer un incident.
Au premier lancement, un guide local en trois repères explique le dépôt, l’intention et la
comparaison en moins d’une minute ; il est mémorisé sur ce Mac, reste skippable et peut être
rouvert depuis la barre d’outils. Le mode `Simple`, actif par défaut, conserve les décisions
produit ; le mode `Lab` ajoute le diagnostic local, le détail mémoire et le contrôle direct du
moteur. Cette profondeur est mémorisée localement et partagée par l’upscale et la file d’attente.
L’écran principal accepte ensuite un glisser-déposer, prépare une sortie 2×, 4× ou personnalisée avec Lanczos CPU,
annonce son nom et ses dimensions, livre en PNG/JPEG/WebP/TIFF, affiche l’avant/après et conserve
le journal de preuve. Jusqu’à quatre versions successives de la source active restent disponibles
dans un index local : une grille compare leurs sorties sur la même zone relative avec un mode
`Adapter`, un vrai `1:1`, des paliers ou une valeur de zoom personnalisée et un pan synchronisé,
par glisser direct ou `Espace + glisser` comme dans les outils d’image de macOS,
avec jusqu’à huit zones nommées qui rappellent leur centre relatif et leur zoom, tout en gardant
moteur, profil, dimensions et runtime visibles par version. Le mode `Différences` compose chaque
candidat contre la version 1 avec l’opération RVB `difference` du rendu écran. Il sert à localiser
un écart, pas à le classer. `Exporter la vue` capture les crops actuellement visibles, leur zoom,
leurs légendes et identifiants de runs dans un PNG ; la destination est choisie dans la feuille
Enregistrer de macOS et l’écriture est bornée à 48 Mo. L’export reste un aperçu d’interface séparé
des preuves. Avant d’ouvrir la grille, ImageIO prépare pour chaque sortie dépassant 3 072 px de
côté une copie PNG éphémère limitée à cette dimension. L’écran conserve son squelette, affiche
l’activité après 200 ms et propose un retry précis si la préparation échoue ; il ne retombe jamais
silencieusement sur le livrable volumineux. Après
redémarrage, l’écran relit chaque dossier de preuve, vérifie les empreintes de la source et du
livrable, puis rouvre directement le comparateur. En mode `Lab`, chaque panneau peut déplier les
axes qualité scalaires enregistrés ; ils restent séparés et ne deviennent jamais un score global. Trois
profils orientés contenu rendent la recette explicite : `Fidèle` et
`Texte / illustration` utilisent la lane déterministe Lanczos avec leur domaine enregistré ;
`Photo` n’est sélectionnable que si le moteur SeedVR2 MLX/Metal expérimental est réellement
disponible. Le moteur exact reste visible dans les options avancées et aucun repli silencieux
n’est autorisé. La file d’attente locale accepte plusieurs images ou un dossier choisi, jusqu’à 200 fichiers,
avec des formats mixtes par item. **Monter / Descendre** est l’ordre d’exécution ; le filtre
n’est que de consultation. Une file indisponible affiche Relocaliser / Réessayer / Oublier
sans lancer de traitement. Elle affiche des vignettes et une
projection géométrique du lot, reste annulable, reprend après
interruption ou redémarrage, se met en pause à la frontière sûre suivant l’image active et permet
de retenter un échec précis. Chaque sortie terminée rouvre le même comparateur résultat, wipe ou
côte à côte avec zoom/pan synchronisé et la même commande `Espace + glisser`. Le viewer U0 reste disponible
pour inventorier les sessions, journaux et workspaces locaux. Dans `Historique`, un batch
mono-image réussi ou son run associé peut être rouvert dans `Upscale`, ou seulement préparer
sa source, sa destination, son format, son échelle et sa recette. Le backend revérifie auparavant
la structure de preuve ainsi que les SHA-256 de la source et du livrable ; aucun traitement ne
démarre au clic depuis l’historique et une preuve ancienne ou incompatible échoue avec sa raison
exacte. Le dernier résultat mono-image dispose aussi d’un pointeur natif privé dans les données
locales de l’app. Sur la surface vide, macOS le découvre sans sélecteur de racine, revérifie les
mêmes preuves et empreintes, puis propose `Rouvrir le résultat`. La recherche reste invisible
sous 200 ms ; au-delà, son activité, son erreur précise, sa relance et l’oubli du seul raccourci
restent explicites. Cette découverte ne relance jamais un traitement et l’oubli ne supprime ni
livrable ni preuve. Dans `Upscale` comme dans la `File d’attente`, la divulgation `Recette locale` importe un
JSON uniquement après validation canonique du schéma, de son SHA-256, du manifeste et du resolver
installé ; elle conserve le domaine exact, même s’il n’a pas de profil simplifié dédié. Elle peut
aussi exporter la recette courante via la feuille Enregistrer de macOS. Le facteur, le format et
la destination restent explicitement hors recette, et aucun traitement ne démarre à l’import.

`Dimensions personnalisées` ouvre les cibles largeur/hauteur, bord long, mégapixels, taille
d’impression (cm/mm/pouces et PPI) et dimensions d’origine (1×). Un seul côté conserve les
proportions ; deux côtés imposent le rectangle exact. Le bouton `Vérifier la sortie` calcule le
plan local sans produire d’image, puis `Créer la version W × H` confirme ce même plan. Modifier
un réglage invalide la confirmation ; la vérification est annulable et peut être relancée.
Les réductions sont signalées, les décimales françaises sont acceptées et les dimensions
personnalisées sont conservées lors d’une réouverture. La taille physique reste réservée à
PNG/JPEG/TIFF ; WebP est refusé. La file d’attente et l’audition ROI restent à 2×/4× dans ce lot.
Voir le [contrat et les validations AE9.1](../docs/desktop-output-geometry.md).

`Nommage et presets de livraison` permet de réutiliser dimensions, format, dossier et nommage
sans changer le moteur. La règle `{name}-{width}x{height}` reçoit les pixels réellement livrés
et l’extension du format choisi. Enregistrer un preset ou l’appliquer ne lance aucun traitement ;
le bouton principal demande la vérification du nouveau plan. Les presets restent sur cet
appareil et leur suppression est annulable. Le nommage personnalisé exige aussi une vérification
à ×2/×4, reste protégé contre l’écrasement et se restaure depuis l’historique.

Dans le Wipe, un glisser hors de la poignée déplace l’image. La touche `Espace` transforme
temporairement toute la vue, séparateur compris, en main ; l’aide affiche alors `Main active`.
`Échap` annule le déplacement en cours sans modifier le zoom. Les flèches déplacent la vue,
`+`/`-` changent de palier, `0` revient à `Adapter` et `1` active le vrai 1:1. Le trackpad peut
zoomer autour du pointeur. Chaque vue affiche ses dimensions, un mini-navigateur, un damier alpha
et une sonde locale x/y, RGBA et luminance. À 100 %, un pixel image correspond à un pixel logique
de l’interface ; l’aide distingue explicitement ce repère des pixels physiques d’un écran Retina.

Les vérifications, lectures,
traitements et annulations en cours partagent un indicateur d’activité animé ; avec
`prefers-reduced-motion`, l’activité essentielle conserve une rotation linéaire ralentie tandis
que les mouvements décoratifs disparaissent. La sonde runtime est mutualisée entre les écrans et chaque
sous-processus de vérification est arrêté après 20 secondes au lieu de laisser une roue tourner
indéfiniment. Un diagnostic repliable expose Python, la source du runtime, la mémoire unifiée et
l’état exact de chaque moteur, avec une action de nouvelle vérification en mode Lab. Il expose aussi
le contrôleur Python persistant comme `Actif` ou `Relancé automatiquement`, après un handshake
JSONL v1 borné à 64 Kio ; les PID, chemins et variables d’environnement restent masqués. Une panne
reste néanmoins visible et récupérable en mode Simple. Le même panneau peut créer, sur demande et
via la feuille Enregistrer, un diagnostic support JSON conforme à
`schemas/support-diagnostic-v1.schema.json`. Sa liste blanche conserve seulement les versions
sûres, macOS et son architecture, la mémoire unifiée ainsi que la disponibilité et les codes de
panne des moteurs. Images, chemins, nom de machine, utilisateur, variables d’environnement,
identifiants, poids et détails libres sont omis avant un second scan fail-closed. Le fichier est
écrit atomiquement avec des permissions `0600`, reste hors preuves et n’est jamais transmis.
Après lecture des
dimensions, le préflight compare un plancher de trois surfaces RGBA à la mémoire du Mac ; il
précise que modèle MLX, caches Metal et autres apps restent hors calcul. Pour une file, cette
projection porte sur la plus grande image puisque le traitement est séquentiel. Aucun service
réseau n’est contacté pendant le traitement des images. L’écran `Modèles` peut, après acceptation
explicite de la licence, acquérir les deux poids SeedVR2 depuis leurs URLs et révisions épinglées.
Il affiche octets, pourcentage et ETA estimée ; une interruption conserve le `.part` valide et le
prochain essai reprend avec HTTP Range/ETag. Taille, plafond dur, SHA-256 et Safetensors sont vérifiés
avant publication atomique. Les fichiers, preuves et le raccourci vers le dernier groupe de versions
restent locaux. Les zones nommées sont des repères d’interface associés à ce raccourci ; elles ne
modifient jamais les images ni les preuves. Oublier ce raccourci ne supprime aucun livrable ni aucune preuve.
Le PNG comparatif est créé uniquement à l’emplacement choisi par l’utilisateur et n’est jamais
ajouté silencieusement aux preuves.
Le cache d’aperçus vit dans le dossier de cache de l’app macOS, hors dossiers de preuve. Chaque
copie est limitée à 96 Mo ; l’ensemble conserve au plus 64 fichiers et 512 Mo en évinçant les plus
anciens fichiers non actifs. Sa clé dépend du chemin canonique, de la taille, de la date du
livrable et du plan de réduction. Toute copie peut être régénérée depuis le livrable intact.

## Prérequis de construction macOS

- Node.js et npm ;
- Rust stable ;
- Xcode Command Line Tools ;
- l’environnement Python du dépôt, préparé dans `../.venv` avec l’extra `release`.

Ces prérequis servent à développer et construire. Une fois créé, le paquet macOS exécute le cœur
Lanczos, le catalogue et les actions locales sur les modèles avec son sidecar intégré ; il ne
dépend plus du `.venv` du dépôt. Le moteur MLX/Metal expérimental reste un worker de recherche
optionnel installé séparément.

## Développement local

```bash
npm install
npm run typegen
npm run check
npm run test:e2e
npm run tauri dev
```

`npm run test:e2e` construit d’abord le frontend, puis Playwright utilise `vite preview`.
Les tests portent ainsi sur le build de production ; la compilation des modules à la demande
du serveur de développement ne consomme plus leur budget de navigation. Les seuils Playwright
restent inchangés.

Le navigateur valide le premier lancement, les modes Simple/Lab, leur persistance, l’état
vide, la préparation d’une fixture, deux rendus successifs, leur comparaison synchronisée puis sa
réouverture après rechargement avec les axes du mode Lab, la
comparaison d’une sortie batch persistée, ainsi que les deux reprises depuis l’historique sans
exécution implicite, la découverte/reprise du dernier résultat sans racine et le round-trip d’une
recette locale sans lancement implicite. Les tests de l’inspecteur couvrent aussi DPR 1/2,
portrait/paysage, conservation du centre, zoom clavier/trackpad, pan direct ou avec `Espace`,
mini-navigateur, dissociation et sonde native. La fenêtre Tauri utilise
les dialogues système pour choisir une ou plusieurs images
et la destination. Le backend Rust confie `batch run` au contrôleur Python persistant avec des
arguments allowlistés et parse uniquement l’enveloppe JSON machine ; il ne passe jamais par un shell. Une file
charge le modèle une seule fois, diffuse son item actif, conserve chaque résultat durable et
reconstruit les paramètres figés avant une reprise. Les fichiers nommés sont écrits directement
dans le dossier choisi, tandis que les preuves restent associées dans
`.raster-upscale-evidence`. Un conflit ajoute un suffixe numérique au lieu d’écraser.

Le plan de contrôle U1 démarre désormais paresseusement le module fixe
`raster_upscale.desktop.controller` avec un environnement vidé puis limité à `PATH` et aux trois
drapeaux Python nécessaires. En développement, il utilise l’environnement du dépôt ; dans le
paquet macOS, Tauri choisit le runtime prêt à l’emploi dans
`Contents/Helpers/Raster Runtime.app`. Les anciens paquets à sidecar adjacent restent reconnus,
mais un runtime intégré incomplet ou absent ne sélectionne jamais silencieusement le Python de
développement. Le module
annoncé, les commandes
`ping`/`execute`/`pause`/`cancel`/`shutdown`, le schéma, les capacités et les tailles maximales sont
vérifiés avant tout état `Actif`. Les listes de chemins restent dans le dossier privé de l’app :
l’IPC JSONL ne transporte que des identifiants corrélés et une progression typée. Si le processus
meurt ou répond hors contrat, Tauri le ferme, recrée une nouvelle génération et vérifie un nouveau
handshake avant d’annoncer la récupération. Les traitements mono-image, la file d’attente et les
téléchargements reprenables de modèles utilisent ce worker persistant ; les commandes courtes de
catalogue, vérification, installation manuelle et suppression restent des processus distincts, mais
passent par le même runtime intégré. À la fermeture, Tauri demande
d’abord l’arrêt typé, attend au plus 500 ms, puis termine et récolte le groupe contrôleur/worker si
celui-ci ne répond pas.

## Build macOS local autonome

```bash
npm run tauri:build
```

Le script construit d’abord `Raster Runtime.app` avec PyInstaller 6.22.2 et
`scripts/macos/runtime.spec`, exécute un vrai upscale Lanczos par le contrôleur figé, puis laisse
Tauri embarquer ce bundle auxiliaire dans `Raster Upscale.app/Contents/Helpers`. Le contrôleur
conserve ses entrées/sorties de console ; code, bibliothèques et données suivent la disposition
macOS, sans réextraction à chaque lancement. Il produit un binaire fin pour l’architecture du Mac de build
(`arm64` ou `x86_64`), puis applique une signature ad hoc locale au paquet complet. Cette signature
n’est pas une notarisation de distribution. PyTorch n’est pas embarqué. Le moteur neural MLX/Metal
est optionnel, hors ligne et explicitement expérimental ; Lanczos CPU reste le choix fidèle par
défaut, sans hypothèse NVIDIA sur macOS.

Le source gate racine `scripts/check-local.sh` rejoue le contrôle frontend, `cargo check` et
`cargo test`. Le bundle complet et son smoke sans `.venv` restent une vérification macOS explicite
avec `npm run tauri:build`.
Ce build vérifie aussi trois démarrages indépendants du runtime final signé avec le propriétaire
Rust réel : aucun retry ni réparation et moins de cinq secondes par démarrage sur la machine de
validation, sans allonger le timeout de handshake de dix secondes. Cela ne remplace pas une
qualification d’installation sur un Mac ou un compte neuf. Diagnostic et limites :
[`docs/macos-runtime-startup.md`](../docs/macos-runtime-startup.md).

## Contrats

`npm run typegen` génère les types TypeScript depuis les JSON Schemas suivis du dépôt.
`npm run typegen:check` refuse toute dérive. Le lecteur accepte les versions historiques
documentées et refuse les versions futures inconnues.

Le pont d’upscale renvoie un résultat typé contenant les sorties livrées, leurs dimensions, poids,
formats, états de vérification, le profil, l’intention et le domaine de recette, le moteur et le
runtime résolus, la durée, les métriques et le journal. `cargo test` exécute aussi la vraie lane
Lanczos, sa relecture avec vérification SHA-256, le refus d’une sortie modifiée, une file de deux
images et son rechargement depuis les preuves quand le `.venv` du projet est disponible.
Il vérifie également un export/import réel de recette canonique et le refus d’un fichier altéré,
ainsi que le contrat allowlisté, le scan de confidentialité, l’écriture atomique `0600` et le refus
des liens symboliques pour le diagnostic support.
