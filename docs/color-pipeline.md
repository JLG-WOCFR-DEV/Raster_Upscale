# Protocole couleur exploratoire

Raster_Upscale ne possède pas encore une chaîne couleur professionnelle complète. Le protocole
`icc-lab-d50-deltae00-v2` remplace le chemin ImageCms Lab 8 bits par un transformateur
matrice float64. Ce n'est toujours pas un label « pro color », ni une raison d'activer la
livraison 16 bits.

## Ce que le protocole mesure

`scripts/evaluate_color_reference.py` compare une sortie et une référence de même géométrie.
Les deux images doivent être RGB 8 bits ou RGB 16 bits et posséder un profil ICC matrice
embarqué. Une image sans profil n'est jamais supposée sRGB silencieusement. Un profil LUT-only
est refusé.

```bash
python scripts/evaluate_color_reference.py \
  --output-image output.png \
  --reference-image reference.png \
  --report color-reference.json
```

Le rapport `color-reference-evaluation-v2` lie les SHA-256 des images et des profils, leur
description, espace couleur, PCS, version, classe `matrix-shaper` et encodage natif. Il conserve
séparément :

- moyenne, médiane, p95 et maximum de Delta-E 2000 après transformation matrice vers CIELAB D50
  en float64 ;
- MAE et RMSE dans XYZ D50, métrique linéaire wide-gamut ;
- MAE et RMSE après conversion XYZ D50 → sRGB linéaire (diagnostic d'affichage, sujet au
  clipping hors gamut) ;
- variation de la fraction de pixels hors de [0, 1] dans cette représentation sRGB.

L'implémentation CIEDE2000 est testée contre les paires de référence publiées par Sharma,
Wu et Dalal. Le lecteur relit les rapports v1 sans inventer les métriques XYZ absentes.

Les fixtures portables couvrent sRGB (profil LittleCMS), Display P3 et Adobe RGB (profils
matrice générés par le lab), en 8 et 16 bits. Pillow rétrograde un PNG RGB 16 bits vers 8 bits ;
le protocole lit donc ces fichiers nativement et `inspect_image` reporte la profondeur IHDR.

## Limites qui restent bloquantes

- L'intent est `relative-colorimetric` sans compensation de point noir.
- Le sRGB linéarisé reste un diagnostic d'affichage, pas une comparaison scène-linéaire
  wide-gamut complète ; XYZ D50 porte cette comparaison.
- Le Delta-E est `uncalibrated` : aucun seuil pass/fail, score global ou claim perceptuel n'en
  est dérivé.
- RAW, HDR, profils écran, soft proof, alpha et transformations de livraison restent hors scope.
- SeedVR2 et les moteurs CUDA n'ont pas encore d'aller-retour couleur.

## Aller-retour moteur (Lanczos)

`scripts/evaluate_color_engine_roundtrip.py` envoie une mire de pastilles profilée dans le
vrai pipeline `RunOrchestrator`, puis compare l'intérieur des pastilles à une référence
nearest-neighbor des mêmes codes RGB. Le sidecar `*.chart.json` permet de rescorer un run
existant (`--from-run`). Le rapport `color-engine-roundtrip-v1` reste `exploratory` /
`uncalibrated`.

```bash
python scripts/evaluate_color_engine_roundtrip.py \
  --output-dir /tmp/color-roundtrip-srgb \
  --profile srgb --bit-depth 8 --scale 2

# SeedVR2 q8, même protocole (nécessite RASTER_UPSCALE_MFLUX_PYTHON)
python scripts/evaluate_color_engine_roundtrip.py \
  --output-dir /tmp/color-roundtrip-seedvr2 \
  --model mflux-seedvr2-3b --device mlx --dtype fp16 \
  --param softness=0.0 --param quantize_bits=8 \
  --model-path "$HOME/.cache/huggingface/hub/models--numz--SeedVR2_comfyUI/snapshots/09ced71023636e9bc8cdf9cdecfb2625d1e691e8"
```

Mesures locales actuelles (tests) :

- pastilles sRGB, Display P3 et Adobe RGB 8 bits, ×1 et ×2 via **Lanczos** : ICC conservé, ΔE00 intérieur = 0 ;
- worker MFLUX : le profil ICC source est recopié sur la sortie (test hors poids) ;
- **SeedVR2 3B q8** sur Mac mini M4, mires 8 bits ×2, ICC conservé, noir/blanc ΔE00 = 0 :
  - sRGB `…4587af88` : chromatiques ΔE00 moyen 0,06–0,16 (max 0,61) ;
  - Display P3 : même ordre de grandeur (moyen 0,07, max 0,62) ;
  - Adobe RGB : idem (moyen 0,07) ;
  - replay sRGB seed=0 : **mêmes ΔE00 par pastille** et **pixels identiques** ; les
    SHA-256 PNG différaient uniquement parce que LittleCMS horodate le profil sRGB.
    Les mires, le corpus smoke et les fixtures I/O figent désormais cette date
    (2026-01-01) via `freeze_icc_creation_datetime`.
  Exploratoire, non calibré. Pas de correction Lanczos de taille (`exact_target_resize_applied=false`).
- source 16 bits : le chemin d'exécution **refuse** (`prepare_input`, préflight
  `input.bit_depth`) au lieu de quantifier silencieusement.

Deux à quatre rapports d'aller-retour se comparent sans classement :

```bash
python scripts/compare_color_engine_roundtrips.py \
  --report lanczos=evaluations/color-roundtrip-lanczos-srgb/color-engine-roundtrip.json \
  --report seedvr2=evaluations/color-roundtrip-seedvr2-q8/color-engine-roundtrip.json \
  --output evaluations/color-roundtrip-lanczos-vs-seedvr2.json
```

Le document `color-engine-roundtrip-comparison-v1` joint les pastilles et conserve les ΔE
par candidat. Il n'a ni score global ni gagnant. Des rapports sRGB, Display P3 et Adobe RGB
existent localement.

S5 reste ouvert pour CUDA, une calibration adaptée au domaine, et la livraison 16 bits.
`--color preserve|srgb` n'est pas activé.

## Profondeur native des TIFF — AE9.4.0

Le 6 septembre 2026, une fixture TIFF RGB 16 bits indépendante du writer Pillow a reproduit
une perte de précision silencieuse : le décodeur expose un mode RGB 8 bits, et l'inspection
fondée sur ce mode déclarait à tort la source en 8 bits. La garde existante était donc contournée.
L'inspection lit désormais le tag TIFF `BitsPerSample` avant normalisation et refuse une
déclaration incohérente. Le préflight et `prepare_input` rejettent les sources 16 bits sans
créer de dossier de sortie ni modifier les octets source. **Ce correctif n'active pas le
traitement 16 bits.** Les TIFF 8 bits gris, RGB et RGBA restent normalisés sans changer leurs pixels.

La matrice de régression couvre RGB/RGBA, TIFF classique little/big-endian et BigTIFF
little-endian, sans compression ou en Deflate. Les valeurs source contiennent des bits faibles
non nuls. Pillow 12.3 sur le Mac de développement refuse les quatre variantes BigTIFF
big-endian testées : les tests vérifient ce refus sans sortie, pas une prise en charge du format,
et ne sont pas ignorés. Le protocole couleur natif 16 bits reste limité au **PNG RGB** ;
l'évaluation TIFF 16 bits n'est pas qualifiée.

Validation locale : 24 nouveaux tests ; gate complet à 758 Python (2 skips autorisés,
4 avertissements du décodeur BigTIFF), 53 Rust et 121 Vitest. Le runtime du bundle macOS arm64
reconstruit et signé ad hoc refuse aussi les quatre commandes d'exécution TIFF/BigTIFF couleur
testées, avant inférence. Trois démarrages via le contrôleur Rust passent en 1,12/0,52/0,42 s
sans réparation. Aucun nouveau parcours graphique ni qualification Linux/Intel n'est revendiqué.

La suite nécessite un contrat de pixels haute précision, un codec et un redimensionnement
adaptés, puis une qualification ICC/alpha par format et moteur. Copier un profil ou réencoder
des pixels 8 bits dans un conteneur 16 bits ne suffirait pas.

Références du correctif : [modes et profondeur Pillow](https://pillow.readthedocs.io/en/stable/handbook/concepts.html)
et [métadonnées TIFF `tag_v2`](https://pillow.readthedocs.io/en/stable/handbook/image-file-formats.html#tiff).

## Transport et redimensionnement natifs — AE9.4.1

Le socle expérimental `image.png16` / `image.precision` transporte maintenant des tableaux
`uint16` gris, gris+alpha, RGB et RGBA sans passage par un mode couleur Pillow 8 bits.
`read_png16` / `write_png16` conservent les échantillons et les octets ICC ; les wrappers RGB
existants restent strictement RGB, pour ne pas élargir implicitement le protocole Delta-E à l'alpha.

`resize_native16` filtre chaque plan en float32 (Pillow mode F, Lanczos), arrondit une seule fois
vers uint16 en sortie et conserve le profil sans le convertir. L'alpha est prémultiplié avant
filtrage, puis désassocié ; sa couverture filtrée non écrêtée sert de diviseur pour conserver
la couleur des bords constants. Les couleurs deviennent nulles lorsque l'alpha de sortie est nul.
À taille identique, une copie uint16 exacte conserve aussi les couleurs cachées sous l'alpha nul.
Les nombres d'échantillons écrêtés sont exposés : Lanczos peut produire des dépassements.
**Le calcul porte sur les valeurs encodées, pas sur la lumière linéaire.** Ce n'est ni une
conversion ICC, ni un moteur de restauration IA, ni une activation du 16 bits dans l'application.

Le lecteur accepte les cinq filtres PNG et des IDAT consécutifs ; il vérifie CRC, ordre des
blocs, flux zlib complet unique et taille exacte des pixels. Il borne les fichiers à 256 MiB,
les profils décompressés à 4 MiB et les géométries à 16 777 216 pixels, côté source comme cible.
TIFF, entrelacement, animation, orientation EXIF, tRNS, sBIT et métadonnées HDR sont refusés
sur ce chemin. Les indications gamma/chromaticité/sRGB sans ICC sont refusées pour ne pas les
perdre à la réécriture. Cette restriction concerne aussi le lecteur RGB utilisé pour les
comparaisons couleur 16 bits. Les métadonnées textuelles et de résolution ne sont pas recopiées.

Le protocole local est reproductible dans un **nouveau dossier** :

```bash
python scripts/evaluate_native_precision.py --output-dir evaluations/native16-local
```

Le rapport `native16-transport-resample-v1` est `experimental-core-only`. Il contient 24 cas :
gris et gris+alpha sans profil, RGB/RGBA avec sRGB, Display P3 et Adobe RGB ; identité, ×2 et ×0,5.
Chaque sortie est relue nativement, liée aux hashes et vérifiée contre le tableau calculé.
L'occupation des bits faibles est descriptive : elle ne prouve pas, seule, la précision du calcul.
La preuve numérique vient aussi des tests indépendants : encodeur PNG couvrant les cinq filtres,
lecture brute des octets produits, références Lanczos float64 1D/2D à un code près, valeurs
constantes non représentables après quantification 8 bits et bords transparents sans fuite de couleur.

Le 6 septembre 2026, les 24 cas de `evaluations/native16-ae941-20260906/native-precision.json`
passent sur macOS arm64, Python 3.12.13, Pillow 12.3.0 et NumPy 2.5.1. Aucun poids ni paquet
n'a été téléchargé. Ce lot ne reconstruit pas le bundle installé et n'affirme pas une intégration
GUI/CLI de production : le refus 16 bits reste actif dans les runs et les livraisons.

Le gate final sur sources figées passe : **838 Python**, 2 skips autorisés, couverture 83,41 %,
53 Rust et 121 Vitest ; Ruff et mypy passent également. Les quatre avertissements Pillow
correspondent aux BigTIFF big-endian déjà refusés en AE9.4.0. Un premier passage dont le script
avait été modifié pendant l'exécution n'est pas compté comme validation complète.

Un smoke séparé sur des échantillons RGBA aléatoires 1280×720 → 2560×1440 (Display P3)
vérifie le transport à 3,69 MP : tableau de sortie et ICC identiques après écriture/relecture,
1,07 s pour calcul + PNG + relecture ; `/usr/bin/time -l` relève 411 959 296 octets de RSS maximal
sur ce Mac. Le test compte 1 181 446 échantillons couleur et 116 674 échantillons alpha écrêtés
sur ce bruit synthétique : cette mesure n'est donc pas une promesse de fidélité perceptuelle.
Elle ne qualifie ni la limite de 16,78 MP, ni les performances sur des photos ou un autre hôte.

**Suite requise :** choix et qualification du transport TIFF haute précision ; traitement
linéaire et contrat ICC/alpha par moteur ; préflight sélectif, métriques natives, master et exports
16 bits ; validation du bundle et des grandes images. Les mires de transport ne remplacent pas
les comparaisons perceptuelles et ne démontrent aucune supériorité sur Topaz.

Références d'implémentation : [PNG, filtres et alpha non associé](https://www.w3.org/TR/png-3/),
[mode F de Pillow](https://pillow.readthedocs.io/en/stable/handbook/concepts.html) et
[redimensionnement Pillow](https://pillow.readthedocs.io/en/stable/reference/Image.html#PIL.Image.Image.resize).

## RGB linéarisé dans le profil source — AE9.4.2

Le mode expérimental explicite `profile-linear-rgb` décode les trois courbes de tonalité ICC
en float64, filtre les plans RGB linéarisés en float32, puis réencode avec les mêmes courbes
en float64 avant l'unique arrondi uint16. Le mode `profile-encoded` reste le défaut inchangé.
Comme le profil de destination est identique au profil source, les primaires ne changent pas :
il n'est pas nécessaire d'effectuer une conversion vers un autre RGB ou XYZ pour ce filtrage.
Ce calcul n'est **pas** une récupération de radiance de scène ni une conversion entre profils.

L'alpha n'est jamais passé dans une courbe gamma. Il prémultiplie les couleurs **après** leur
linéarisation ; le résultat est désassocié avant réencodage. Une couleur cachée sous alpha nul
ne contribue donc pas au filtre. L'identité conserve toujours les codes exacts, mais n'évite
pas la validation du profil demandé. Les dépassements Lanczos sont comptés puis écrêtés dans
l'intervalle linéaire déclaré par chaque courbe, avant l'inverse.

L'admission `color.linear` est volontairement un contrat numérique borné, pas un validateur
ICC universel :

- profil embarqué obligatoire, RGB/XYZ, version 2 ou 4, classe écran ou entrée ;
- taille déclarée exacte, 4 MiB maximum, table et offsets bornés/alignés, signatures uniques ;
- refus des pipelines LUT A2B/B2A/D2B/B2D et des profils device-link ; une TRC tabulée monotone
  est distincte d'un pipeline LUT et peut être admise ;
- matrice finie, conditionnement au plus 10⁶ ;
- décodage des **65 536 codes** de chaque canal : fini, strictement croissant, borne basse
  positive ou nulle et borne haute au plus 1,0001 (tolérance de représentation ICC) ;
- inverse mesuré à un code uint16 près sur tout ce domaine. Les courbes plates, inverses
  absents et paramètres invalides sont refusés, sans hypothèse sRGB de remplacement.

L'inverse des courbes paramétriques ICC type 4 traite désormais ses deux offsets. Les types
paramétriques 0, 3 et 4, gamma, identité et TRC tabulées restent soumis aux contrôles ci-dessus ;
les types 1 et 2 ne sont pas implémentés sur ce chemin. Les profils gris ne sont pas admis
dans ce mode RGB, même si le transport PNG gris 16 bits existe.

```bash
python scripts/evaluate_native_precision.py \
  --working-space profile-linear-rgb \
  --output-dir evaluations/native16-linear-local
```

Le protocole distinct `native16-linear-icc-resample-v1` reste `experimental-core-only`.
Il produit 18 cas RGB/RGBA × sRGB/Display P3/Adobe RGB × identité/agrandissement/réduction,
avec espace de travail et erreur maximale d'inversion des courbes dans chaque observation.
Les 18 cas de `evaluations/native16-linear-ae942-20260906/native-precision.json` passent
le 6 septembre 2026. Les tests vérifient aussi les moyennes noir/blanc contre les fonctions
gamma et sRGB indépendantes, le filtrage 2D contre une référence float64, la couverture alpha
inégale, les couleurs cachées et les refus de profils. Aucune meilleure note perceptuelle
n'est déduite d'une différence entre moyenne linéaire et moyenne encodée.

Validation finale sur sources figées : **880 tests Python** (2 skips autorisés, couverture
83,54 %), 53 Rust et 121 Vitest ; Ruff et mypy passent. Les quatre avertissements Pillow
restent ceux des BigTIFF big-endian refusés. Les 42 nouvelles régressions passent après
correction d'une erreur de construction de fixture TRC tabulée, sans modifier le calcul testé.

Un smoke Display P3 RGBA 1280×720 → 2560×1440 vérifie les pixels calculés et l'ICC après
réécriture/relecture : 1,63 s pour ce seul essai, RSS maximal 508 198 912 octets sur le Mac de
développement. L'erreur maximale d'inversion TRC vaut 7,28×10⁻¹² code. Le bruit synthétique
produit 1 845 879 échantillons couleur et 116 674 alpha écrêtés ; cela reste un stress de
transport, pas une qualification photo ni une promesse de performance.

**Toujours ouvert :** TIFF natif, conversion de destination/intent/BPC, profils LUT complexes,
qualification photo/wide-gamut, traitement IA, métriques/export 16 bits et intégration dans
le bundle. Aucun run de production, export, interface ou bundle installé n'est activé par ce lot.
Références : [courbes et matrices ICC](https://www.color.org/specification/ICC1v43_2010-12.pdf)
et [alpha linéaire PNG](https://www.w3.org/TR/png-3/).

## TIFF et conversion CLI — AE9.4.3

Le [contrat de conversion native16](native16-conversion.md) ajoute TIFF/BigTIFF au conteneur
commun uint16 et une commande `export native16`. Les deux espaces de calcul sont disponibles
explicitement, avec sorties PNG/TIFF relues et reçu distinct d'un run IA. Orientation et alpha
associé sont normalisés et tracés. Ce transport TIFF ne remplace pas automatiquement le lecteur
RGB PNG du protocole Delta-E : l'évaluation TIFF couleur directe reste à intégrer.
Les contrôles 16 bits des runs IA, du batch et des livraisons depuis un master restent actifs.

## Contrat de précision — AE9.4.4 / R1

Le [contrat de précision](precision-contract.md) sépare profondeur source, espace de travail,
calcul, master et livraison. `request.dtype` reste une précision neuronale. Lanczos native16
est admis comme voie déterministe **future** (R2), pas comme exécution actuelle. Les workers
IA et le préflight `run` refusent toujours une source uint16 avant toute sortie.

Références : [jeu de données CIEDE2000 de Gaurav Sharma](https://hajim.rochester.edu/ece/sites/gsharma/ciede2000/),
[ICC.1:2010 matrix shapers](https://www.color.org/specification/ICC1v43_2010-12.pdf) et
[IEC 61966-2-1](https://webstore.iec.ch/en/publication/6169).
