# CD-02 — corpus public pour les détails créatifs

**Livré et vérifié localement le 25 septembre 2026.** Douze portraits réels,
quatre pilotes et huit cas réservés, avec source, droits, SHA-256, recadrage et
ROI yeux/cils et peau fixés avant toute inférence. Aucune préférence humaine
ni amélioration du modèle n'est encore mesurée.

Corpus local : `corpus/creative-detail-public-v1/corpus.json`.
[Lock versionné](../../scripts/creative_detail/public-corpus-lock.json) ·
[préparateur](../../scripts/creative_detail/prepare_public_corpus.py) ·
[protocole](../preregistrations/2026-09-25-creative-detail.md) ·
[reçu de vérification](evidence/CD-02-corpus-validation.json).

## Sources et droits

| Strate | Sources | Préparation |
| --- | --- | --- |
| Six références | Portraits officiels de Michelle Obama, Barack Obama, Kamala Harris, Ketanji Brown Jackson, Lloyd Austin et Joe Biden ; auteurs/crédits/URL/révisions dans le lock | Cadre natif 1024 × 1024 ; entrée 512 × 512 par Lanczos puis JPEG75, 4:2:0, décodé en PNG |
| Six sources LR natives | [FEI Face Database](https://fei.edu.br/~cet/facedatabase.html), participants 1 à 6, photos originales `1-11.jpg` à `6-11.jpg` en 640 × 480 | Cadre 448 × 448, sans interpolation ; sortie attendue 896 × 896, référence absente |

Les portraits officiels sont déclarés domaine public en tant qu'œuvres du
gouvernement fédéral américain par leurs sources. Le portrait de Kamala Harris
a aussi été acquis depuis la [source officielle archivée](https://bidenwhitehouse.archives.gov/administration/vice-president-harris/) : mêmes octets que Commons, politique de droits archivée localement.
Les crédits sont conservés ; l'étude n'implique aucun soutien des personnes
représentées et ne les utilise pas dans la promotion de l'application.

FEI autorise la recherche et interdit la distribution/reproduction de sa base.
L'étude conserve donc ses images, crops et éventuels paquets lecteurs sur la
machine locale. Les images du corpus mixte sont exclues du dépôt et des exports
publics ; seuls les métadonnées, scripts et reçus sont versionnés. Aucun portrait
n'est envoyé à Grok. Les originaux et pages de provenance téléchargées restent
également dans `.cache/creative-detail/corpus-sources`.

## Partition et limites

Dans chaque strate, les cas 01/02 sont pilotes ; 03 à 06 sont réservés.
Les identifiants FEI servent au regroupement, sans identification nominative.
Les rectangles sont fixés sur les sources, en coordonnées de sortie, et restent
identiques pour tous les moteurs. Les lunettes de `hr-04` et `lr-05` sont
conservées ; « non jugeable » reste une réponse possible.

C'est un petit échantillon de convenance, sans représentativité démontrée.
Les portraits officiels peuvent avoir figuré dans des données d'entraînement ;
cette exposition n'est pas mesurée. Les conditions FEI sont contrôlées, avec
fond uni. L'inspection des sources par l'assistant ne constitue pas une lecture
humaine de qualité, et aucune sortie générative n'a guidé la sélection.

## Formats et reproduction

`corpus.json` utilise `creative-detail-study-v1`. Les six sources LR ont des
champs de référence nuls : aucun agrandissement classique ne leur sert de fausse
vérité terrain. `reference-corpus.json` est compatible avec le `CorpusManifest`
du cœur pour les six vraies références seulement. Le futur runner CD-06 doit
traiter explicitement le format mixte et exclure les métriques de fidélité HR
pour les cas LR natifs.

Les artefacts image sont sous `sources/`, `reference/` et `input/` ; le lock est
archivé dans `source-lock.json`. Les champs `provenance.metadata_path` conservent
les chemins du lock, relatifs au cache source initial, pas au dossier d'entrée
PNG. Le manifeste porte versions Python/Pillow, paramètres, hashes du script,
du lock, des originaux et de chaque image construite.

Reconstruction hors ligne dans une **nouvelle** destination :

```bash
.venv/bin/python scripts/creative_detail/prepare_public_corpus.py \
  --source-root .cache/creative-detail/corpus-sources \
  --lock scripts/creative_detail/public-corpus-lock.json \
  --output corpus/creative-detail-public-rebuild
```

Le préparateur refuse toute destination existante. Il vérifie les sources avant
la construction, écrit dans un dossier temporaire frère puis publie le dossier
au succès. Il nettoie ce dossier temporaire en cas d'échec.

## Vérifications et attribution

Grok `grok-4.7-build-fast`, effort fournisseur non fixé, a écrit le préparateur et
la première note ([reçu](evidence/CD-02-public-grok-execution.json)). Le parent a
corrigé `Path.lexists` en `os.path.lexists`, les appels de synchronisation et le
renommage pour Windows, puis passé Ruff et construit le corpus sur macOS.
La voie Windows n'a pas été exécutée nativement.

Contrôles réussis : douze originaux inchangés, pixels LR identiques au crop,
références et recette de dégradation vérifiées, ROI/splits/seeds identiques au
lock, schéma cœur accepté pour les six références. Refus vérifiés : sortie
existante, mauvais hash, chemin ou symlink sortant, ROI hors cadre, identité
partagée. Une panne d'écriture simulée ne laisse aucun corpus final ni staging.
Python 3.12.13, Pillow 12.3.0 ; empreintes finales dans le reçu.

Le gate source antérieur passe aussi : 275 tests frontend, 98 Rust, 1 132 Python
et 2 skips. Le nouveau préparateur a reçu les contrôles ciblés ci-dessus ; aucune
campagne GPU ou qualification produit n'est déduite de ces résultats.
