# R16-03a — Contrat d’installation SeedVR2

16 octobre 2026. **Mode B choisi par le propriétaire dans cette session :
installation depuis l’app avec Python autonome.** Ordre :
[ROADMAP.md](../../ROADMAP.md). Aucun runtime installé, poids téléchargé ou licence
acceptée dans ce lot. Le contrat fixe le comportement ; les artefacts du runtime
et leur verrou sont à préparer et vérifier en R16-03b avant installation.

## Problème vérifié

Dans `app/src-tauri/src/upscale.rs`, `mflux_interpreter_candidate()` utilise
`RASTER_UPSCALE_MFLUX_PYTHON`, sinon un chemin calculé depuis
`env!("CARGO_MANIFEST_DIR")`. La sonde `scripts/mflux/probe.py` est également lue
depuis ce dépôt. `scripts/mflux/setup.sh` installe `raster-upscale` avec `pip -e` :
déplacer seulement l’environnement ne rend donc pas l’application indépendante.
L’environnement local observé utilise Python 3.12.13 de Homebrew ; ce n’est pas
une preuve de portabilité sur un compte vierge.

Le helper PyInstaller du paquet contient le cœur, pas un interpréteur Python
général utilisable pour créer cet environnement. Un compte sans Python doit être
couvert explicitement par le mode choisi.

## Décision du propriétaire

| Option | Résultat concret | Compromis |
| --- | --- | --- |
| A — commande à copier | Notice et commande vérifiée créant l’environnement géré avec un Python compatible fourni par l’utilisateur | Petite intervention ; terminal et prérequis Python. Ne satisfait pas le premier run sans terminal sur compte vierge de R16-05b. |
| **B — installation pilotée par l’app, recommandée** | L’app installe un Python autonome et les dépendances figées dans ses données, puis vérifie le runtime ; bouton, progression et annulation en R16-03c | Développement de l’installateur et accès réseau explicite ; aucun Homebrew ni dépôt nécessaire. |
| C — runtime complet embarqué | Python, MFLUX et worker inclus dans le paquet Mac, poids toujours séparés | Paquet plus gros ; reconstruction, signature et notices de toutes les dépendances à chaque mise à jour. |

Les trois options utilisent des composants gratuits et n’imposent aucun achat.
Le propriétaire a retenu **B**, après présentation des trois options. Elle inclut
la fourniture du Python autonome ; un script qui suppose Homebrew déjà installé
ne constitue pas cette option. Choisir B ou C n’accepte aucune licence et
n’autorise pas implicitement un téléchargement de plus de 1 Go.

## Contrat pour R16-03b

**Résolution.** Racine obtenue par `app.path().app_local_data_dir()`, avec
`runtimes/seedvr2-v1/` en dessous ; aucun chemin de compte ou de dépôt codé en dur.
Ordre : variable explicite absolue → installation gérée validée → environnement
du dépôt uniquement sous `cfg(debug_assertions)`. Une variable fournie mais
invalide produit une erreur, sans repli. Une installation gérée partielle ou
corrompue n’est jamais sélectionnée. Le diagnostic `source` expose
`environment`, `managed` ou `development` et la version réellement sondée.

**Contenu indépendant.** Worker installé depuis une roue du présent cœur,
versionnée et hashée, sans `pip -e`. Sonde embarquée avec l’app ou exposée comme
module de cette roue. Aucun accès obligatoire à `repo_root()`, `PYTHONPATH`
de développement, Homebrew ou un ancien chemin utilisateur. Le runtime MLX reste
séparé de l’environnement du cœur et des autres moteurs.

**Versions.** MFLUX reste `0.18.0`, comme le manifeste, la sonde et le worker.
Python 3.11/3.12 uniquement dans ce contrat initial ; 3.12.13 est la référence
locale observée, pas encore un artefact autonome qualifié. R16-03b doit fournir
avant installation un manifeste du Python choisi et un verrou de dépendances :
version exacte, URL HTTPS, taille, SHA-256, licence et notices pour chaque
archive/roue. Pas de `pip --upgrade` ouvert, de version `latest`, de compilation
de sources téléchargées ni de résolution flottante lors de l’installation.
L’artefact Python autonome proposé est
`cpython-3.12.13+20260807-aarch64-apple-darwin-install_only.tar.gz`, publié dans la
[release Astral 20260807](https://github.com/astral-sh/python-build-standalone/releases/tag/20260807).
L’API publique de cette release annonce 25 168 985 octets et SHA-256
`4201588fc5051c2ba988abbe1f033d318965ee378fadf7fb7ef79882ba7be84b`.
Ce sont les métadonnées amont, pas une vérification locale de l’archive : R16-03b
doit vérifier ses octets, ses notices et son fonctionnement hors dépôt.

**Compatibilité.** macOS arm64 natif et Metal disponible ; refus explicite sur
Intel, sous Rosetta ou en cas d’import MLX impossible. macOS 13 déclaré par le
paquet n’est pas une validation des roues MLX : le minimum effectif sera le plus
strict des artefacts verrouillés. Le diagnostic donne l’OS/architecture requis.
Le probe vérifie versions, imports et accès Metal sans charger les poids ; seul
un smoke d’inférence ultérieur permet de revendiquer un premier résultat.

**Installation transactionnelle.** Une opération à la fois. Créer le runtime
dans son répertoire de version définitif mais inactif ; ne pas renommer un venv
après création, ses chemins peuvent être absolus. Valider le contenu, lancer la
sonde hors réseau, écrire un reçu, puis basculer atomiquement un pointeur relatif
confiné sous la racine gérée. L’ancienne version reste sélectionnée jusqu’au
succès. Un arrêt de l’app laisse un état « installation interrompue », jamais
« prêt ». Aucun privilège administrateur.

**Annulation et reprise.** Arrêter le groupe de processus de l’opération et
attendre sa terminaison avant de retirer son installation inactive. Conserver
seulement les archives partielles munies d’un reçu de reprise ; revérifier hash
et identité avant réutilisation. Une installation Python interrompue se recrée
depuis les archives vérifiées, elle ne reprend pas un environnement à moitié
installé. Les poids réutilisent le mécanisme `.part`, ETag et SHA-256 existant.

**Retrait.** Actions distinctes « retirer le runtime » et « retirer les poids ».
Refus pendant une inférence ; ne supprimer que les chemins gérés désignés par
leur reçu. Ne jamais effacer un interpréteur externe, un cache Hugging Face,
le dépôt, les résultats ou une ancienne installation étrangère au contrat.

## Poids, provenance et espace

Les deux assets obligatoires restent ceux du
[manifeste](../../src/raster_upscale/manifests/builtin/mflux-seedvr2-3b.yaml),
révision HF `09ced71023636e9bc8cdf9cdecfb2625d1e691e8` :

| Asset | Octets | SHA-256 |
| --- | ---: | --- |
| Transformer `seedvr2_ema_3b_fp16.safetensors` | 6 783 018 808 | `2fd0e03a3dad24e07086750360727ca437de4ecd456f769856e960ae93e2b304` |
| VAE `ema_vae_fp16.safetensors` | 501 324 814 | `20678548f420d98d26f11442d3528f8b8c94e57ee046ef93dbb7633da8612ca1` |

Total : **7 284 343 622 octets (7,28 Go)**. Réutiliser
`models/cache.py` : HTTPS, acceptation explicite, plafond pendant le transfert,
taille et hash avant promotion. Le cache géré conserve son emplacement actuel
(`~/Library/Caches/Raster_Upscale/models` par défaut, ou override explicite) ;
les environnements sont des données persistantes, pas ce cache de poids.
Importer un asset déjà présent passe aussi par la vérification gérée. L’inférence
utilise les deux chemins vérifiés avec les variables hors ligne existantes ;
aucun téléchargement MFLUX implicite au premier run.

Avant d’afficher « espace suffisant », calculer **sur chaque volume** les octets
restant à télécharger, les archives temporaires conservées, l’espace décompressé
du nouveau runtime, une éventuelle copie d’import et une réserve de 2 Gio.
Les anciens runtimes conservés occupent déjà l’espace libre mesuré. Les tailles
du Python et des roues doivent figurer au manifeste d’installation ; tant
qu’elles manquent, l’espace runtime est « non déterminé », pas une estimation
présentée comme garantie. Recontrôler avant chaque écriture importante ; disque
plein conserve l’ancien runtime et propose libérer de l’espace puis reprendre.

Licences **séparées**, sources consultées le 16 octobre :

- Code MFLUX 0.18.0 : MIT selon la
  [fiche de cette version PyPI](https://pypi.org/project/mflux/0.18.0/).
- Transformer et VAE : Apache-2.0 déclarée dans le manifeste et la
  [carte HF à la révision figée](https://huggingface.co/numz/SeedVR2_comfyUI/blob/09ced71023636e9bc8cdf9cdecfb2625d1e691e8/README.md).
  Le [modèle de base officiel](https://huggingface.co/ByteDance-Seed/SeedVR2-3B)
  et le [dépôt de recherche](https://github.com/ByteDance-Seed/SeedVR/blob/main/LICENSE)
  déclarent également Apache-2.0 ; cela ne remplace pas les hashes des deux fichiers.
- Python autonome et toutes les dépendances transitives : inventaire de licences
  et textes à archiver séparément avec les artefacts choisis en R16-03b.

Une licence ou un hash absent bloque l’asset concerné. L’acceptation conserve
identité, révision et texte présenté ; aucun agent n’accepte pour le propriétaire.
La note [licensing historique](../seedvr2-licensing.md) décrit encore un cache HF
non géré : cette section ancienne ne doit pas réintroduire de téléchargement
implicite dans le parcours produit actuel.

## États, erreurs et preuves de sortie

L’écran Modèles distingue hôte compatible, runtime présent, runtime vérifié,
poids présents, poids vérifiés et capacité à lancer. « Prêt » exige les contrôles
de runtime et les deux hashes valides ; il ne signifie pas qualification native
R16-05b acquise. Réseau indisponible, licence refusée, espace insuffisant, hash
invalide, environnement incompatible et annulation donnent chacun une cause et
une action, sans repli silencieux vers Lanczos ou vers un autre Python.

R16-03b doit couvrir : trois sources de résolution, chemin relatif refusé,
override invalide, runtime partiel, hôte incompatible, sonde en échec, hash
invalide, interruption/reprise et retrait limité. Le build release est lancé
sans override depuis un dossier hors dépôt, avec runtime géré ; tous les accès
obligatoires aux sources sont éliminés ou provoquent un refus testable. Ne pas
déplacer le dépôt pour ce test sans accord. La qualification sans Python préalable
et le premier résultat depuis l’app restent en R16-05b.

## Remise

Tâche Codex ; affectation prévue Astra `high`, modèle/effort effectifs non attestés
par l’interface de cette session. Lecture des sources sur la base `cd431dd` ;
aucun changement d’implémentation R16-03. Choix **B** reçu directement du
propriétaire. Prochaine action : R16-03b, verrouiller les artefacts et implémenter
l’installation selon ce contrat. Les acceptations et gros téléchargements restent
des gestes distincts du propriétaire. La preuve documentaire de clôture est
[R16-03a.md](R16-03a.md).
