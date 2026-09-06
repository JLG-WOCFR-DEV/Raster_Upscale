# Conversion native 16 bits — AE9.4.3

`export native16` est une commande locale **expérimentale**, sans moteur IA. Elle charge
une source PNG/TIFF 16 bits, la normalise, la redimensionne si nécessaire et produit deux
copies natives vérifiées : PNG et TIFF. Elle ne crée pas de `run.json` ni de journal de
livraison depuis un master IA ; la Bibliothèque ne l'indexe pas comme un résultat IA.

```bash
raster-upscale export native16 \
  --input photo-16bits.tif \
  --output-dir exports/photo-native16 \
  --width 3840 --height 2560 \
  --working-space profile-linear-rgb \
  --json
```

Le dossier de destination doit être nouveau. Les dimensions sont exactes : fournir les
deux dimensions souhaitées, en tenant compte de l'orientation normalisée. Le mode par défaut
`profile-encoded` ne linéarise pas les codes ; `profile-linear-rgb` exige un profil RGB ICC
admis par [le contrat couleur](color-pipeline.md). Aucune hypothèse sRGB ni conversion vers
un autre profil n'est appliquée implicitement. À taille identique, les codes déjà normalisés
sont recopiés sans filtrage. Une entrée 8 bits est refusée, pas artificiellement promue en 16 bits.

## Fichiers et vérification

- `output.png` : PNG natif 16 bits, ICC et alpha non associé conservés ;
- `output.tif` : TIFF little-endian, 16 bits, Deflate, bandes de 64 lignes, alpha non associé ;
- `native16-conversion.json` : reçu v1 avec hashes source/fichiers/échantillons, dimensions,
  versions, espace de travail, normalisations et comptages d'écrêtage.

Les encodeurs travaillent dans un dossier temporaire du même parent. Les deux fichiers sont
relus nativement et comparés au tableau calculé et aux octets ICC, sans décodage couleur 8 bits.
Le hash source est revérifié après calcul et avant publication. Le dossier final est réservé
exclusivement, les fichiers sont publiés par liens physiques exclusifs et le reçu arrive en dernier.
Aucun écrasement n'est prévu. En cas d'échec, seuls les liens encore identiques aux fichiers
créés par cette opération sont retirés ; un fichier concurrent ou modifié est conservé.

Cette publication nécessite un système de fichiers acceptant les liens physiques. Il n'y a
pas de remplacement silencieux par une copie écrasante sur un volume incompatible. Un crash
peut laisser un dossier incomplet : pas de reprise automatique, ni de qualification `succeeded`
sans le reçu final. Le hash source décrit l'entrée vérifiée, pas ses modifications futures.

## Contrat TIFF

Le transport s'appuie sur `tifffile==2026.3.3`, verrouillé dans `uv.lock`. C'est la dernière
version amont qui conserve Python 3.11, encore dans le contrat du projet ; les versions à partir
de 2026.4.11 l'ont retiré. Aucun `imagecodecs`, libvips, modèle ou nouveau Python n'est installé.
Deflate et la prédiction entière utilisent les chemins de repli fournis avec tifffile.
La sélection concerne ce transport haute précision, pas le remplacement du backend général
Pillow ni la clôture du [comparatif I/O libvips](delivery-metadata.md).

La lecture couvre une seule image ordinaire :

- TIFF classique et BigTIFF, little- et big-endian ;
- uint16 uniforme, gris noir-à-zéro ou RGB, avec alpha facultatif déclaré ;
- échantillons contigus ou plans séparés, bandes ou tuiles ;
- brut ou Deflate, sans prédiction ou avec prédicteur horizontal entier ;
- huit orientations TIFF, normalisées sans quantification couleur 8 bits ;
- alpha associé ou non associé. L'alpha associé est désassocié par calcul entier arrondi,
  avec rejet des couleurs dépassant leur couverture ; cette transformation ne recrée pas
  une précision absente des échantillons prémultipliés d'origine.

`Native16Image.normalizations` conserve les transformations d'orientation et d'alpha ; le
redimensionneur les propage dans le reçu. Le nom historique `Native16Png` reste un alias
compatible du conteneur commun. Les octets ICC sont conservés. EXIF/GPS/XMP, textes, résolution
et autres métadonnées ne sont pas recopiés dans les sorties.

La lecture fige une copie bornée des octets source avant validation et décodage. Limites :
256 MiB de fichier, 16 777 216 pixels, 4 MiB d'ICC et 65 536 segments. Les longueurs et offsets
de chaque segment sont vérifiés. Deflate est décompressé avec une borne issue de sa géométrie
avant tout appel au décodeur de pixels, sur la même copie immuable. Les segments clairsemés,
tronqués ou trop grands sont refusés. Les piles, pyramides, volumes, DNG, CMYK, blanc-à-zéro,
alpha ambigu, autres codecs et indications couleur sans ICC ne sont pas admis par ce contrat.

## Preuves locales et limites produit

La matrice utilise notamment l'encodeur indépendant déjà employé pour reproduire le défaut
TIFF 16 bits, des comparaisons d'orientation avec Pillow, et des valeurs non réductibles au
8 bits. Les tests de commande couvrent PNG/BigTIFF big-endian × RGB/RGBA × deux espaces de
travail, avec contrôle des deux sorties et de la source. Ils couvrent aussi les erreurs
d'encodeur, changements de source, collisions et modifications concurrentes.

Le build macOS comporte désormais un smoke permanent `export native16` sur un BigTIFF
big-endian RGBA Display P3, dans le vrai helper. Cela n'active pas encore un réglage 16 bits
dans le formulaire, la file d'attente ou les exports depuis un run. Les moteurs IA restent
soumis à leur contrat 8 bits actuel ; aucune équivalence macOS/RTX ni qualité Topaz n'est déduite.

Les avertissements de dépréciation tifffile/NumPy 2.5 sur l'affectation de `array.shape` sont
conservés dans les tests. Ils ne signifient pas une perte de pixels observée, mais imposent
de requalifier cette dépendance avant un futur changement majeur NumPy/Python.

Qualification du 6 septembre 2026, sur le Mac de développement arm64 :

- validation locale complète : 957 tests Python réussis, deux skips documentés,
  couverture 83,56 %, 53 tests Rust et 121 tests frontend ; Ruff et mypy passent ;
- 152 avertissements Python : 148 dépréciations tifffile/NumPy et les quatre avertissements
  existants du décodeur Pillow BigTIFF ; aucun n'est masqué pour cette qualification ;
- build macOS avec signatures ad hoc strictement vérifiées ; trois démarrages du helper
  final par le contrôleur Rust en 1,12 / 0,38 / 0,40 seconde, sans réparation ;
- huit conversions CLI PNG/BigTIFF × RGB/RGBA × espace encodé/linéaire réussies sur le
  helper signé dans le bundle final, avec relecture native des sorties et contrôle ICC/hash ;
- quatre refus d'entrées TIFF 16 bits dans les parcours ordinaires passent également
  sur ce même helper : la nouvelle commande n'affaiblit pas les protections des moteurs IA.

Ces essais embarqués utilisent de petites images synthétiques. Ils ne constituent pas une
qualification visuelle de l'interface, un benchmark de grandes images, une notarisation ou
une validation Linux/Intel. Les mesures mégapixel précédentes concernent le cœur PNG et le
redimensionneur, pas cette nouvelle commande TIFF complète.

Références : [tifffile 2026.3.3](https://pypi.org/project/tifffile/2026.3.3/) et
[historique amont](https://github.com/cgohlke/tifffile).
