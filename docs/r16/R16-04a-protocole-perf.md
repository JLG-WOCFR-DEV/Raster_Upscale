# R16-04a — Baseline locale Lanczos / SeedVR2

Préenregistrement du 16 octobre 2026, avant toute mesure R16-04b.
Ordre : [ROADMAP.md](../../ROADMAP.md). Affectation prévue Astra `high` ;
modèle/effort effectifs non attestés par l’interface ; tâche Codex.

## Question et périmètre

Décrire le coût observé des deux moteurs existants sur un hôte Mac arm64 déclaré,
pour des sorties carrées de 1 024, 2 048 et 4 096 pixels de côté. Ces tailles
désignent la **sortie**, à facteur ×2 ; les entrées font respectivement 512, 1 024
et 2 048 pixels de côté. Les chiffres ne décident ni de la qualité, ni de
l’admission d’un moteur, ni d’une équivalence avec une offre commerciale.

Un seul hôte et une seule inférence lourde à la fois. Aucun lancement RTX, aucun
mélange Mac/RTX, aucun téléchargement supplémentaire implicite. Poids et runtime
doivent être présents et vérifiés avant le chronomètre ; sinon le cas est refusé.

## Identité figée avant exécution

R16-04b remet un manifeste de campagne avant le premier essai : commit du code,
versions Python/MFLUX/MLX/Pillow, provenance et hashes du runtime et des poids,
OS/build/architecture native, modèle du Mac, RAM physique, alimentation secteur,
espace libre et paramètres. Conserver `doctor --json`, les reçus du runtime et des
poids, le reçu matériel d’exécution, ainsi que le SHA-256 du présent protocole.
Un hôte ou runtime changé crée une campagne distincte.

Corpus : une mire synthétique RGB 8 bits, sans alpha, orientation normalisée,
avec dégradés, textures déterministes, lignes fines et texte généré. Seed de
génération `42`, aucun fichier personnel. La mire maître 4 096² produit les trois
entrées par Lanczos ; chaque PNG, son profil ICC sRGB et le manifeste de corpus
sont hashés et conservés localement. Même entrée et cible pour les deux moteurs.
Les trois cas ont des IDs `r16-output-1024`, `r16-output-2048`,
`r16-output-4096`, des géométries explicites et passent `corpus validate`.
Le corpus ne sert pas à une conclusion de fidélité ou de préférence humaine.

| Moteur | Exécution figée | Paramètres |
| --- | --- | --- |
| Lanczos | `lanczos`, CPU, `uint8` | paramètres résolus du manifeste ; aucun filtre ajouté |
| SeedVR2 | `mflux-seedvr2-3b`, MLX/Metal, dtype CLI `fp16` | `seed=42`, `quantize_bits=8`, `softness=0.0`, `mlx_cache_limit_gb=0` ; libellé de l’app `fp16-q8` |

Aucune recherche de seed, de réglage ou de meilleur essai. Un refus de capacité
est un résultat ; ne pas relever une limite pour compléter la table.

## Ordre et répétitions

Ordre fixe : 1K Lanczos, 1K SeedVR2, 2K Lanczos, 2K SeedVR2, 4K Lanczos,
4K SeedVR2. Chaque combinaison démarre un nouveau processus de mesure et un
nouveau worker, avec **un seul cas** sélectionné. Le même worker effectue ensuite
un premier passage chronométré, un passage de chauffe exclu, puis trois passages
mesurés (`--warmup 1 --repeats 3`). Soit cinq inférences par combinaison, trente
au maximum dans la campagne initiale. Pas de relance automatique d’un échec.

Utiliser `raster-upscale benchmark measure --corpus <manifeste> --case <id>
--model <moteur> --device <cpu|mlx> --dtype <uint8|fp16> --seed 42
--warmup 1 --repeats 3 --output-root <racine>` ; ajouter le chemin des poids
vérifiés via `RASTER_UPSCALE_MFLUX_MODEL_PATH` (dossier ; l’option actuelle
`--model-path` attend un fichier) et `RASTER_UPSCALE_MFLUX_PYTHON` absolu. Ajouter
`--param quantize_bits=8 --param softness=0.0 --param mlx_cache_limit_gb=0` ;
imposer `HF_HUB_OFFLINE=1` et `TRANSFORMERS_OFFLINE=1`. Lancer via Portly. Conserver les argv
exacts, stdout/stderr et les heures, sans interpoler une valeur manquante.

Le premier passage est « premier du worker », pas « disque froid ». Le cache
fichiers macOS n’est pas vidé ; son état est déclaré non contrôlé. Les poids
restent sur disque. Consigner l’identité du cache d’exécution, son état et la
réutilisation du worker ; ne pas réutiliser une image de sortie en cache comme
une inférence. Aucun effacement des caches personnels ou du système.

## Chronométrage et mémoire

Les échantillons de `benchmark measure` chronomètrent l’appel d’inférence de
l’adapter, incluant ses échanges avec le worker et son écriture PNG ; le décodage
initial et le chargement du modèle sont séparés. Conserver `load_seconds`, les
échantillons `first`, `warmup`, `measured` et leurs hashes, ainsi que la durée
murale du processus complet. Ne pas confondre ces valeurs avec la « Durée du
traitement » persistée d’un run de l’app, ou la durée d’un téléchargement.

L’adapter MLX réalise la sortie avant de répondre ; toute modification future
de cette frontière doit être explicitée avant une nouvelle campagne. CUDA est
« non applicable ». Archiver les métriques mémoire MLX du worker (active/peak/cache)
et échantillonner RSS du propriétaire et de ses descendants toutes les 100 ms.
Le moniteur existant de `runs/memory.py` ne suit que le processus appelant :
R16-04b doit le compléter par un suivi de l’arbre avec `psutil`, archiver PID,
parenté et échantillons, et vérifier cette instrumentation sur un enfant connu
avant la campagne. Le maximum RSS observé est une mesure échantillonnée, pas une
garantie de pic absolu ; la somme des RSS peut compter des pages partagées
plusieurs fois. Conserver RSS et mémoire
MLX séparément : elles se recouvrent en mémoire unifiée et ne s’additionnent pas.

Une instrumentation manquante produit « non mesuré » et garde la case mémoire
partielle ; ne pas attribuer au moteur le RSS du seul client CLI. Aucun plafond
produit ne peut être déduit d’une seule image synthétique par taille.

## Budget et règles d’arrêt

Budget initial maximal de processus, chargement compris : 120 s pour chaque
combinaison Lanczos ; 900 s pour SeedVR2 1K, 1 800 s pour 2K et 3 600 s pour 4K.
Budget total maximal 6 660 s. Ce sont des plafonds de campagne, pas de nouveaux
timeouts de l’app ni des estimations de performance. Un timeout conserve tous les
échantillons déjà écrits et l’état incomplet ; aucune projection vers les cinq
passages attendus. L’exécution de R16-04b doit être explicitement affectée avant
de consommer ce budget ; ce document ne lance aucun calcul.

Le runner actuel écrit la mesure complète à la fin du cas : R16-04b doit ajouter
un journal durable après chaque échantillon avant d’exécuter ces plafonds. Si un
arrêt tue le processus avant une écriture, indiquer « durée manquante » ; ne pas
déduire un temps depuis la date d’un fichier de sortie. Le budget peut laisser
2K/4K incomplets ; cela constitue une limite publiée, sans prolongation silencieuse.

Relever la RAM avant exécution. Sur cet hôte, arrêter l’opération si le RSS total
de son arbre dépasse 80 % de la RAM physique pendant trois échantillons de suite,
si la pression mémoire macOS devient critique, ou si le seuil interne du worker
se déclenche. Conserver la raison, le seuil en octets, les séries et les logs.
Après OOM/timeout/refus à une taille SeedVR2, ne pas lancer une taille supérieure
pour ce moteur. Les autres lignes sont « non exécutées après arrêt », jamais
assimilées à une réussite ou à une durée nulle.

Une autre inférence, une mise en veille ou une forte charge étrangère rendant
l’attribution impossible marque la tentative « environnement perturbé ». Garder
ses données ; une éventuelle reprise crée une tentative nommée et préannoncée,
sans remplacer les valeurs initiales ni choisir la plus rapide.

## Publication R16-04c

Publier chaque tentative, ses effectifs attendus/obtenus, erreurs/refus et limites.
Avec trois passages mesurés complets, publier la médiane descriptive (`p50`) et
min–max, sans intervalle de confiance ni affirmation de latence garantie.
Avec moins de trois passages complets ou une identité non vérifiée : échantillons
bruts seulement, agrégats « non estimés ».

**p95 : « non estimé » dans cette campagne initiale.** L’outil calcule un quantile
linéaire même pour trois valeurs ; conserver cette sortie brute, mais ne pas la
reprendre comme p95 publié. Une extension doit être préenregistrée séparément,
avec au moins 40 passages mesurés de la même combinaison, sans changement
d’identité, sans échec ni censure. Son quantile linéaire à 0,95 reste descriptif,
sans garantie statistique sur la population des images. Ne pas regrouper les
tailles, moteurs, sessions perturbées ou hôtes pour atteindre cet effectif.

Table finale par moteur/taille : source/cible, hôte/runtime, état, chargement,
premier passage, n mesurés/attendus, p50 ou « non estimé », min–max, p95 ou
« non estimé », RSS échantillonné, pic MLX, erreurs et lien vers preuves brutes.
Toute proposition de limite mémoire/taille doit nommer son périmètre et les cas
non testés. R16-05a attend le tableau ; aucun résultat n’est préjugé ici.
