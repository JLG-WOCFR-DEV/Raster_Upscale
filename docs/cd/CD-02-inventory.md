# CD-02 — inventaire préalable

Date : 25 septembre 2026. Lot : inventaire seulement. Le manifeste des 12 portraits n'est pas écrit.

**Statut : corpus incomplet.** Aucune source réelle éligible démontrée dans cet inventaire. Le lot entier reste non livré tant que le manifeste des 12 vraies photos et leurs droits n'existent pas.

## Modèle

| Champ | Valeur |
| --- | --- |
| Modèle effectif | `grok-4.7-build-fast`, attesté par le reçu CLI du parent |
| Effort | Réglage fournisseur par défaut, non explicitement fixé |
| Hors périmètre | Aucun service payant, téléchargement, appel d'API d'image, inférence ou sous-agent |

## Méthode et limites

Lectures utilisées : `docs/ROADMAP_CREATIVE_DETAIL_2026-09-25.md`, `CONTRIBUTING.md`, `.grok/skills/upscale-lab-protocol/SKILL.md`, le préenregistrement CD-01, les générateurs de corpus, les notes de licence et `PROVENANCE.json` des formulaires, le plan A05, puis le parse local `docs/cd/evidence/CD-02-local-metadata.json`.

Ce parse est limité aux `corpus.json`. Il n'ouvre aucun octet d'image. Cette session n'a pas décodé de pixels, n'a pas recalculé de hash fichier et n'a pas parcouru les sorties de modèles. Une recherche d'identifiant de modèle par variable d'environnement a été annulée (`cancelled`) et n'a pas été relancée ; le modèle ci-dessus vient du reçu parent.

Limite assumée : l'absence de preuve dans ces sources ne vaut pas un contrôle visuel de chaque fichier du dépôt. Une photo réelle sans manifeste pourrait exister hors des six corpus parsés. Elle n'a pas été ouverte, et elle n'est pas comptée comme éligible.

Les sorties de campagnes et les arbres `benchmarks/` n'ont pas été consultés comme sources CD. Le holdout `corpus/degradation-distribution-v1/holdout.json`, lu comme texte, réserve une liste vide (`sources: []`, `consumed: false`) pour un autre protocole. Ce n'est pas le jeu réservé de cette étude.

## Chemins vérifiés

| Chemin | Rôle constaté | Cas | Famille nommée portrait |
| --- | --- | ---: | ---: |
| `corpus/smoke-v0.2/corpus.json` | Manifeste parsé. Titre : « Upscale Lab synthetic smoke corpus v0.2 ». Identifiant `smoke-v0-2` | 36 | 4 (`portrait`) |
| `src/raster_upscale/corpus/generate.py` | Générateur : toile dessinée, `_draw_portrait` par ellipses | — | famille `portrait` |
| `corpus/degradation-matrix-v1/corpus.json` | Matrice d'échelle × JPEG. Titre : « Controlled scale × JPEG degradation matrix v1 » | 36 | 12 (`deg-portrait`) |
| `src/raster_upscale/corpus/degradation_matrix.py` | Copie des références d'un corpus source, puis Lanczos et JPEG | — | sources prévues `portrait-01`, `portrait-02` |
| `corpus/degradation-distribution-v1/corpus.json` | Distribution synthétique. Titre : « Representative composed degradation distribution v1 » | 48 | 6 (`dist-portrait`) |
| `src/raster_upscale/corpus/distribution.py` | Même mécanisme : référence source, puis chaîne de dégradation | — | famille source `portrait` |
| `src/raster_upscale/corpus/builtin/degradation-distribution-v1.yaml` | Spécification : développement synthétique ; FUNSD et XFUND exclus | — | — |
| `corpus/french-text-v1/corpus.json` | Titre : « French synthetic text/UI corpus v1 » | 4 | 0 |
| `scripts/corpus/generate_french_text.py` | Texte français dessiné | — | — |
| `corpus/scanned-forms-v1/corpus.json` | FUNSD, formulaires. Titre : « Scanned forms v1 (FUNSD subset + lab degradations) » | 24 | 0 |
| `corpus/scanned-forms-v1/PROVENANCE.json` | Provenance et note de droits FUNSD | 12 pages, 24 cas | — |
| `corpus/scanned-forms-v1/LICENSE_NOTE.txt` | Même note de droits | — | — |
| `corpus/scanned-forms-fr-v1/corpus.json` | XFUND `fr.val`. Titre : « Scanned French forms v1 (XFUND fr.val subset + lab degradations) » | 16 | 0 |
| `corpus/scanned-forms-fr-v1/PROVENANCE.json` | Provenance et note de droits XFUND | 8 pages, 16 cas | — |
| `corpus/scanned-forms-fr-v1/LICENSE_NOTE.txt` | Même note de droits | — | — |
| `src/raster_upscale/corpus/builtin/a05-hybrid-rois-v1.yaml` | ROI cils, raie et peau : split `synthetic`, placement `smoke-portrait-640x480`. Split `real` : mots FUNSD et XFUND | — | — |
| `docs/preregistrations/2026-09-25-creative-detail.md` | Contrat des 12 personnes. Aucun manifeste de photos CD à côté de ce texte | — | — |

Le générateur smoke actuel écrit le titre « Raster_Upscale synthetic smoke corpus v0.2 ». Le manifeste parsé porte « Upscale Lab synthetic smoke corpus v0.2 ». Les deux textes indiquent un corpus synthétique. Cette différence n'a pas été réconciliée par une nouvelle lecture du JSON brut.

## Synthétique, copies et résultats

Le nom `portrait` ne classe pas une image comme une photographie de personne.

Les quatre cas `portrait` du smoke sont produits par `_draw_portrait` : ellipse de peau, cheveux en secteur, yeux et bouche dessinés, points de texture. Ce sont des portraits dessinés. Le titre de manifeste le dit synthétique. L'essai latent du 20 septembre, sur `degradation-distribution-v1`, repose sur le même type de portrait dessiné.

Exemples parsés, hashes d'entrée seulement :

| Cas | Dimensions d'entrée | SHA-256 d'entrée |
| --- | --- | --- |
| `portrait-01` | 160×120 | `8853e2b653d6b2c70638871b740ea884ba436a652e2226072a52fd4323806473` |
| `portrait-02` | 160×120 | `fc312758857837e2da16b5c17adb653cb093982a652ad3e31dbca49b3888922a` |

La famille en contient quatre. Le parse n'a publié que ces deux identifiants. Largeur et hash de référence ne figurent pas dans l'extrait. Le code déclare une toile de 640×480 et une échelle par défaut de 4 ; ce n'est pas une mesure relue sur les PNG.

Les 12 cas `deg-portrait` et les 6 cas `dist-portrait` sont des dégradations enregistrées de ces références dessinées, pas de nouvelles personnes. Exemples d'entrées :

| Cas | Origine décrite | Entrée | SHA-256 d'entrée |
| --- | --- | --- | --- |
| `portrait-01-s2-j30` | matrice depuis `portrait-01`, Lanczos ×2, JPEG 30 | 320×240 | `0ba8d54b5e28ec4cde2219fc04b147d35de8c6e7973286c7a91f12be6a2ba0a4` |
| `portrait-01-s2-j50` | matrice depuis `portrait-01`, Lanczos ×2, JPEG 50 | 320×240 | `aca8c658de5e29c345f14d254b0c1b2f41ce17fed50ae2273859632664cd4d26` |
| `portrait-01-s2-sevmild-m1` | distribution depuis `portrait-01`, ×2, mild | 320×240 | `0ac46f226d90de25908cb7e10be4e0937b461827c14fe95de7776d1adc04034a` |
| `portrait-01-s2-sevmoderate-m1` | distribution depuis `portrait-01`, ×2, moderate | 320×240 | `bfe9798616656e0b6be9afcc6354e8c4de7a97566b121e936331ed0777d3ee06` |

`clean-photo`, `phone-jpeg`, `archive-grain`, `illustration`, `oversharpened`, `ai-cgi`, `technical` et `french-text` sont des familles dessinées ou techniques. Leur nom ne crée pas une source portrait.

Les fichiers sous `inputs/` et `references/` de la matrice et de la distribution sont des dérivés de laboratoire. Les sessions de modèles restent hors de cet inventaire : ce sont des résultats, pas des sources CD.

## Sources réelles examinées

Les seuls corpus dont le manifeste et la provenance décrivent des images externes réelles sont les formulaires :

- FUNSD, 12 pages, 24 cas labo (`×2` et `×4`, JPEG 50). Famille `scanned-form`. Compte portrait parsé : 0.
- XFUND français `fr.val`, 8 pages, 16 cas. Famille `scanned-form-fr`. Compte portrait parsé : 0. Note de provenance : références plafonnées au grand côté 1600 px.

Ce sont des scans de formulaires pour l'OCR. A05 place leur part réelle sur le premier mot alphanumérique, et garde cils, cheveux et peau sur le portrait smoke synthétique. Aucun champ parsé ne documente une personne, une carnation, un âge, des lunettes, du maquillage ou une lumière de portrait.

**Aucune source réelle éligible démontrée dans cet inventaire.** Le nombre éligible démontré est 0. Il reste inconnu au-delà des manifestes et notes lus, précisément parce que les pixels n'ont pas été inspectés.

## Droits

| Ensemble | Droits constatés dans les textes lus |
| --- | --- |
| Smoke, matrice, distribution, texte français | Générés dans le labo. Aucun droit de photographie de tiers n'est enregistré. La licence du code n'est pas convertie en droit sur une photo |
| FUNSD | Recherche, enseignement, usage non commercial. Citer Jaume et al., ICDAR-OST 2019. Images issues de RVL-CDIP / IIT-CDIP. Pas de redistribution commerciale sans vérifier l'amont. URL notée : `https://guillaumejaume.github.io/FUNSD/` |
| XFUND `fr.val` | Benchmark de recherche (Xu et al., Findings of ACL 2022 / LayoutXLM). Usage recherche et évaluation ; vérifier l'amont avant une redistribution commerciale. Dépôt noté : `https://github.com/doc-analysis/XFUND` |
| Portraits réels CD | Inconnus : aucune photo, aucune autorisation, aucune provenance de personne |

Les chemins de génération FUNSD et XFUND pointent vers un cache d'un autre checkout (`/Users/legoussejerome/Code/ChatGPT-Upscale_Lab/.cache/external-datasets`). Ce répertoire n'a pas été ouvert.

La licence du code, celle d'un checkpoint et celle d'une photo restent des faits séparés.

## Pilote et réservé

CD-01 demande 12 personnes distinctes : dans chaque strate, 2 pilotes et 4 réservés. Strates prévues : 6 références haute résolution dégradées de façon enregistrée, et 6 sources basse résolution natives sans référence. Une identité n'appartient qu'à un groupe.

Avec 0 source éligible démontrée, aucune partition n'est possible. Aucun `case_id`, `identity_group` ni ROI yeux/cils ou peau n'est fabriqué. Les 4 + 12 + 6 cas nommés portrait restent des cellules synthétiques des études déjà publiées. Ils ne deviennent pas les pilotes ni les réservés de CD.

## Lacunes

- Pas de manifeste creative-detail et pas de 12 photos locales documentées.
- Pas de hash, dimensions, mode ou cadre CD-01 sur une vraie photo. Le contrat vise, pour une référence, un cadre RGB 8 bits multiple de 64 entre 512 et 1024 pixels par côté, et pour une source LR native un cadre multiple de 32 entre 256 et 512 pixels par côté.
- Couverture cils, peau, carnations, âges adultes, lunettes, maquillage et lumière : non observée. L'inspection visuelle reste à faire localement, sur les fichiers que le propriétaire fournira.
- Droits d'usage des personnes : absents.
- Les formulaires réels ont une provenance écrite et ne remplissent pas ce corpus.
- La diversité manquante est une limite du corpus. Elle n'est pas comblée par des cas inventés.

## Prochaine action

Le propriétaire dépose localement, selon leurs conditions d'usage et hors du dépôt public si les images sont privées, au moins 12 photographies d'adultes distincts : 6 références haute résolution exploitables dans la géométrie CD-01, et 6 captures basse résolution natives, sans identité partagée entre les 4 pilotes et les 8 réservés. Chaque fichier arrive avec sa provenance et une autorisation d'usage écrite.

L'étape suivante, toujours sans service payant, enregistre chemin, SHA-256, dimensions, mode, droits et la partition, puis fixe les ROI avant toute inférence. La lecture des visages se fait sur la machine, par une personne. D'ici là, les tests techniques du worker ne sont pas bloqués par ce manque, et ce document ne marque pas le corpus comme livré.

## Suite datée — corpus public autorisé

Après cet inventaire initial, le propriétaire a choisi « Constituer un corpus public ».
L'absence de portraits dans les anciens corpus ne bloque plus l'acquisition :
[lock des nouvelles sources](../../scripts/creative_detail/public-corpus-lock.json).
Le dépôt de photos personnelles demandé ci-dessus est donc remplacé par ce choix.
Les nouvelles images sont traitées localement et exclues des échanges avec Grok.
