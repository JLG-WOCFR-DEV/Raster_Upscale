# Benchmark UX/UI des applications d’upscale — août 2026

Snapshot : **29 août 2026**. Ce document complète
[`STATE_OF_THE_ART_2026.md`](STATE_OF_THE_ART_2026.md) avec un angle strictement produit :
parcours, interface, fonctions utilisateur et qualité d’intégration macOS. Les capacités des
concurrents viennent de leurs documentations officielles ; elles ne prouvent aucune supériorité
de qualité d’image sans replay sur le corpus Raster Upscale.

La passe du 29 août combine des captures de pages officielles actuelles et une exécution réelle
du bundle macOS Raster Upscale 0.5.0. Les captures concurrentes prouvent les parcours publiés,
pas un audit exhaustif de leurs applications installées ni la qualité de leurs sorties. La passe
locale couvre l’état vide, la préparation 2×, un résultat PNG 320 × 240 → 640 × 480 marqué
`qualified · verified` en 1,4 s avec `pillow-lanczos`, le comparateur sur une sortie MLX/TIFF,
puis une file d’attente multi-image avec interruption, reprise et restauration après redémarrage.
La passe du 30 août ajoute deux variantes Lanczos réelles 2×/4× d’une même source, inspectées à
200 % sur une zone synchronisée dans le bundle macOS fraîchement reconstruit.

## Verdict

Raster Upscale est désormais une **alpha pratique crédible**, mais pas encore au niveau
fonctionnel des meilleures applications du marché.

- Le parcours principal est juste : glisser une image, voir la source, choisir 2× ou 4×,
  sélectionner une destination, produire localement, comparer avant/après et révéler le fichier.
- L’interface est déjà au-dessus de nombreuses apps techniques sur trois points : frontière locale
  lisible, runtime réellement résolu visible, et preuve reproductible attachée au résultat.
- La progression structurée, l’ETA prudente, l’annulation, la comparaison détaillée, la file d’attente
  reprenable et les profils orientés contenu sont désormais acquis. La parité professionnelle
  manque surtout sur les réglages de livraison avancés, l’historique qui rouvre un travail et la
  qualification d’un moteur Apple Silicon de qualité.
- Lanczos reste le mode fidèle par défaut. Un chemin SeedVR2 3B q8 sur MLX/Metal est désormais
  sélectionnable sur Apple Silicon, mais il reste explicitement `creative-experimental` et
  `unqualified` : il ne prouve aucune équivalence qualitative avec Gigapixel, Camera Raw ou
  Pixelmator Pro.

La stratégie recommandée n’est pas d’exposer tous les réglages du lab. Il faut conserver la
simplicité de Pixelmator/Krea au premier niveau, puis ouvrir progressivement la puissance de
Topaz/ON1 quand le besoin le justifie.

## Références observées

| Produit | Pattern UX/UI structurant | Fonctions confirmées utiles au benchmark |
| --- | --- | --- |
| [Topaz Gigapixel](https://www.topazlabs.com/topaz-gigapixel) | Preview centrale avec comparaison tap-and-hold, panneau de réglages et filmstrip | Rendu local ou cloud, neuf modèles annoncés, plugin ou standalone ; la [File List](https://docs.topazlabs.com/topaz-gigapixel/functions/file-list) expose batch, scale, taille de sortie, modèle et réglages par image |
| [Pixelmator Pro](https://support.apple.com/guide/pixelmator-pro/automatically-increase-image-resolution-pix1d6f0eac3/mac) | Une commande native et immédiate, puis outils d’export macOS cohérents | Le parcours publié tient en deux actions : ouvrir, puis Image > Super Resolution ; taille spécifique disponible séparément |
| [Adobe Camera Raw](https://helpx.adobe.com/fr/camera-raw/using/enhance.html) | Amélioration dans le contexte de la photo avec aperçu inspectable | Super Resolution 2× linéaire, estimation d’achèvement, annulation et press-and-hold de l’original dans l’aperçu ; DNG dans le flux historique |
| [Adobe Generative Upscale](https://helpx.adobe.com/lightroom-cc/using/enhance-images-with-generative-ai.html) | 2×/4× avec taille résultante annoncée avant lancement | Choix d’échelle, stack, progression, intégration Filmstrip ; consommation de crédits clairement indiquée |
| [Upscayl](https://upscayl.org/) | Promesse simple, comparaison avant/après par slider et options techniques reléguées | Desktop local, modèles multiples, batch et Double Upscayl ; le [dépôt officiel](https://github.com/upscayl/upscayl) confirme macOS 12+ mais conserve une dépendance GPU/Vulkan moins native que la cible Raster Upscale |
| [ON1 Resize AI 2026](https://www.on1.com/products/resize-ai/features/) | Workspace photo professionnel configurable | Avant/après, zoom, navigator, histogramme, batch/presets, largeur/hauteur/long edge, DPI, crop/fit, sharpening de sortie, formats et bit depth, soft proof/print |
| [Magnific](https://www.magnific.com/cn/ai/docs/image-upscaler) | Séparation explicite entre reproduction fidèle et invention créative | Precision vs Creative, presets, moteurs, prompt, Creativity/HDR/Resemblance, jusqu’à 16× |
| [Krea Quick Upscale](https://www.krea.ai/blog/how-to-quick-upscale-images-in-krea) | Une action rapide garde le résultat dans la même session | One-click dans le contexte, résultat ajouté sous la source, téléchargement direct, outil Enhancer séparé pour les réglages avancés |

## Matrice de parité

Légende : **oui** = utilisable dans l’app ; **partiel** = fondation présente mais parcours incomplet ;
**non** = absent de l’alpha.

| Capacité | Meilleures références | Raster Upscale 0.5 | Décision |
| --- | --- | --- | --- |
| Drag & drop + dialogue natif | Standard | **oui** | Conserver comme entrée principale. |
| Aperçu immédiat de la source | Standard | **oui** | Conserver la transformation en place de la drop zone. |
| Choix simple 2× / 4× | Adobe, Krea | **oui** | Bon premier niveau ; annoncer aussi les dimensions de sortie avant lancement. |
| Original préservé + destination explicite | Standard pro | **oui** | Garder le dossier et la non-écrasement visibles. |
| Exécution 100 % locale sans compte | Upscayl, ON1 en local | **oui** | Différenciation centrale, jamais cachée. |
| Premier lancement guidé | Pixelmator, Adobe, ON1 | **oui** | Trois repères en moins d’une minute : dépôt, intention, comparaison. Le guide est skippable, mémorisé localement, rouvrable et rend le focus à la vraie zone de dépôt. |
| Profondeur Simple / Lab | Pixelmator, Krea, Topaz, ON1 | **oui** | Simple garde profil, échelle, format et destination ; Lab révèle diagnostic, mémoire et moteur exact dans le même écran. Le choix est local, persistant et commun à l’upscale et à la file d’attente. |
| Runtime réellement utilisé visible | Rare | **oui** | Diagnostic repliable : version, source Python, mémoire unifiée, état et détail de chaque moteur, puis nouvelle vérification locale. |
| Diagnostic support partageable | Apps pro avec support local | **oui, expurgé** | Export JSON opt-in via la feuille macOS. Une liste blanche versionnée inclut seulement versions sûres, plateforme, mémoire et états codifiés ; huit catégories sensibles sont omises avant un scan fail-closed. Rien n’est envoyé ni ajouté aux preuves. |
| Avant/après côte à côte | Topaz, ON1 | **oui** | Zoom 100–300 % et pan synchronisé par glisser direct ou `Espace + glisser` ; une aide avec touche visible passe à `Main active`, et `Échap` annule le geste. Les libellés et dimensions restent ancrés pendant l’inspection. |
| Wipe draggable / press-and-hold | Topaz, Adobe | **oui** | La poignée déplace le Wipe, le reste de l’image se déplace directement et `Espace` force la main au-dessus du séparateur. Vue résultat et maintien de l’original restent réunis sans ouvrir un workspace séparé. |
| Progression structurée + annulation | Adobe, Topaz | **oui** | Canal JSONL, phases, temps écoulé, ETA seulement estimée et cancel SIGINT ; un spinner partagé rend aussi visibles vérification, lecture, reprise et arrêt en cours, avec repli statique en reduced motion. La sonde runtime est mutualisée entre écrans et bornée à 20 s. |
| Batch et file d’attente | Topaz, Adobe, Upscayl, ON1 | **oui** | Multi-sélection/drop, réordonnancement accessible avant lancement, vignettes locales, projection MP/charge pixels, une session modèle bornée, progression par item, arrêt, reprise après redémarrage et retry ciblé. |
| Modèles/presets orientés contenu | Topaz, Upscayl, Magnific | **oui** | `Fidèle`, `Photo`, `Texte/illustration` sont des recettes explicites ; le moteur exact reste visible dans une divulgation avancée, sans recommandation ni fallback silencieux. |
| Gestion des poids locaux | Topaz, InvokeAI, Upscayl | **oui, borné** | Le gestionnaire sépare app et Lab, expose licences, confiance, taille et espace, accepte un fichier local ou télécharge seulement les assets macOS allowlistés. Progression en octets, ETA estimée, interruption/reprise et SHA-256 avant publication restent visibles. |
| Import/export de recette locale | Lightroom, outils à presets partageables | **oui, canonique** | Upscale et File d’attente valident schéma, empreinte, manifeste et resolver avant d’appliquer une recette, conservent son domaine exact et l’exportent via la feuille macOS. Échelle, format et destination restent séparés ; aucun traitement ne démarre à l’import. |
| Moteur Apple Silicon neural | Topaz, Pixelmator | **oui, expérimental** | SeedVR2 3B q8/MLX est détecté seulement avec Metal, MFLUX 0.18 et poids vérifiés ; Lanczos reste le défaut fidèle, sans fallback silencieux. |
| Nom et format de sortie maîtrisés | Toutes les apps pro | **oui** | Nom source + suffixe 2×/4×, PNG/JPEG/WebP/TIFF, qualité 95 pour les formats avec perte et renommage anti-écrasement. |
| Metadata/ICC/alpha | Adobe, ON1, Upscayl | **partiel** | P1 : politique visible alimentée par le contrat de delivery existant. |
| Dimensions, long edge, MP, PPI | Topaz, ON1 | **partiel** | Dimensions et MP prévus sont visibles ; long edge et PPI restent P1 en divulgation progressive. |
| Historique qui rouvre/rejoue un run | Krea, Lightroom | **oui, sûr** | Un batch mono-image réussi ou son run imbriqué rouvre le résultat après vérification SHA-256, ou préremplit source, destination, format, échelle et recette. Un index natif privé relie aussi automatiquement la surface vide au dernier résultat sans choix de racine. Réouverture et relance restent toujours deux actions explicites. |
| Comparaison de 2–4 versions/moteurs | Topaz | **oui, durable** | Deux à quatre sorties gardent un ROI relatif, le zoom/pan synchronisé et leur runtime. Le déplacement se fait par glisser direct ou `Espace + glisser`, avec une aide visible. Jusqu’à huit zones nommées rappellent leur centre relatif et leur zoom après redémarrage. Le mode Différences montre l’écart RVB écran contre la version 1 et exporte les crops visibles en PNG légendé via la feuille macOS. Au-delà de 3 072 px, la grille utilise une copie ImageIO éphémère ; attente, échec/retry, plafond de 64 fichiers et 512 Mo restent explicites, hors preuves. Les preuves et empreintes sont revérifiées avant réouverture. Le Lab expose les axes scalaires séparés ; ce n’est jamais une comparaison de performances Mac/RTX. |
| Face recovery opt-in | Topaz, ON1 | **non** | P2 après métrique identité et avertissement d’invention. |
| Fidèle vs créatif explicite | Magnific | **oui** | `Photo` annonce `creative-experimental` et reste indisponible tant que le moteur MLX vérifié manque ; les deux autres profils restent fidèles. |
| Presets print/soft proof | ON1 | **non** | Après 1.0 ; ne pas transformer l’app en suite d’impression. |
| Preuve, hash et provenance | Rare | **oui** | Avantage distinctif à rendre ouvrable sans encombrer le chemin principal. |
| Navigation clavier et sémantique | Apps macOS natives | **partiel** | Contrôles, progression, états occupés et annulation sont sémantiques ; terminer un audit clavier, focus et VoiceOver sur le bundle. |
| Intégration macOS | Pixelmator, Adobe | **partiel** | Dialogue d’ouverture et accès Finder acquis ; Quick Look, services Finder et partage restent différés. |

## Ce qui doit guider la prochaine passe

### P0 — rendre le résultat réellement compétitif sur Mac

1. **Acquis le 29 août :** SeedVR2 3B q8 est branché via MLX/Metal comme moteur IA optionnel,
   entièrement hors ligne, tandis que Lanczos reste le mode rapide et fidèle.
2. **Acquis le 29 août :** l’appel natif diffuse des événements JSONL, une phase, la progression,
   le temps écoulé et une ETA seulement lorsqu’elle est estimable ; l’annulation coopérative est
   reliée à SIGINT et conserve la source pour réessayer.
3. **Acquis en U1.1 :** livrable nommé d’après la source, PNG/JPEG/WebP/TIFF, qualité enregistrée,
   renommage anti-écrasement et accès Finder ; la preuve est rangée dans
   `.raster-upscale-evidence` sans exposer `artifacts/output.png` comme livrable.
4. **Acquis le 29 août :** dimensions et mégapixels sont annoncés avant lancement. Un préflight
   compare le plancher vérifiable de trois surfaces RGBA à la mémoire unifiée du Mac et avertit à
   partir de 10 %. Il ne présente pas ce plancher comme un pic MLX : modèle, caches Metal et autres
   apps sont explicitement exclus. La file utilise sa plus grande image, pas le cumul séquentiel.

L’admission produit du moteur MLX est acceptée seulement si :

- il fonctionne entièrement hors ligne sur Apple Silicon/Metal, sans CUDA ni hypothèse NVIDIA ;
- le moteur, le modèle, son hash, le runtime, le device et le dtype réellement résolus sont
  enregistrés dans la preuve, sans fallback CPU silencieux ;
- un preset fidèle passe le corpus verrouillé face à Lanczos avant toute promesse utilisateur ;
- latence cold/warm et pic mémoire sont publiés par modèle de Mac, sans comparaison de vitesse
  avec une RTX 4080 ;
- progression, annulation, non-écrasement et livraison vérifiée restent identiques au chemin CPU.

Validation native de cette passe : une image PNG 320 × 240 a produit une sortie 640 × 480 en
72 s sur le Mac de développement. La livraison est `verified`, le runtime résolu est
`mflux-seedvr2` / `mlx-metal`, les deux poids sont hashés et vérifiés, et la recette enregistre
`creative-experimental`. La reproductibilité reste `unqualified` car le cache des kernels Metal
est géré par le système et n’est pas encore isolable ; ce run ne constitue donc pas une admission
produit ni un claim de qualité.

### P1 — atteindre la parité de workflow

1. **Acquis le 29 août :** comparateur `Résultat / Wipe / Côte à côte`, maintien de l’original,
   zoom 100–300 % et pan synchronisé sur les deux images.
2. **Acquis le 29 août :** file d’attente batch locale reprenable, progression par image, annulation et
   retry ciblé, bâtis sur le journal existant plutôt que sur un second orchestrateur frontend.
3. **Acquis le 29 août :** profils `Fidèle`, `Photo`, `Texte/illustration` avec recette durable et
   moteur exact en divulgation avancée. Le prochain tiroir doit couvrir dimensions, PPI, ICC et
   metadata sans surcharger le parcours principal.
4. **Acquis le 30 août :** depuis une racine locale, l’historique vérifie puis rouvre un résultat
   mono-image, ou prépare ses réglages sans lancer le traitement. Un pointeur natif privé complète
   ce parcours : la surface Upscale vide découvre le dernier résultat sans racine, vérifie ses
   preuves et SHA-256, puis laisse la réouverture au choix de l’utilisateur.
5. **Acquis le 30 août :** Upscale et File d’attente importent une recette canonique vérifiée,
   conservent son domaine exact et exportent le profil courant via la feuille macOS, sans confondre
   recette, échelle, format ou destination et sans exécution implicite.
6. **Acquis le 30 août :** le Lab exporte un diagnostic support `support-safe-v1` opt-in, sans
   image, chemin, identité hôte/utilisateur, environnement, secret, poids ni détail libre. Le scan
   bloque la création en cas de valeur sensible ; l’échec reste explicite et retentable.

Validation native du comparateur : le Wipe a été déplacé de 50 à 74, le zoom a été vérifié à
200 %, puis le pan horizontal d’une vue a maintenu l’autre sur le même ROI. Les libellés et les
dimensions restent ancrés dans chaque viewport pendant le déplacement. Le même parcours a été
rejoué sur une sortie SeedVR2/MLX TIFF 640 × 480, toujours marquée `unqualified · verified`.

Validation native de la grille multi-versions : une source 160 × 120 a produit une version
`Fidèle` 2× puis une version `Texte / illustration` 4× avec Lanczos CPU. Le zoom a été porté à
200 %, puis le pan vertical du premier panneau a recadré le second sur la même zone. `Escape` a
fermé le dialogue et rendu le focus à `Comparer les 2 versions`. Les fichiers et preuves sont
durables. Cette passe ajoute un index local du dernier groupe : au redémarrage, le backend
relit chaque batch mono-image, vérifie les empreintes SHA-256 de la source et du livrable, puis
restaure la grille. Le navigateur rejoue aussi la réouverture directe, le retour de focus et les
axes scalaires dépliables du mode Lab. Les axes restent bruts, sans score global.

Validation du dernier résultat : le test d’intégration Rust exécute un Lanczos réel, publie le
pointeur natif en `0600`, le relit, revérifie les deux empreintes puis refuse la sortie altérée.
Le navigateur couvre l’activité différée, une preuve invalide avec retry et la réouverture du
résultat valide sans sélecteur de racine ni appel à `run_upscale`.

Validation native de la file : deux images ont produit deux livrables 2× en 1,3 s avec Lanczos,
puis le résultat a été restauré après redémarrage. Une seconde passe de cinq PNG 3000 × 3000 a été
interrompue pendant le premier item ; les cinq états sont restés reprenables, puis la tentative 2
a livré cinq PNG 6000 × 6000 en 88 s sans répéter un succès durable. Les preuves et sorties restent
locales ; aucun job GitHub ni service distant n’intervient.

Cette passe recharge les aperçus depuis le scope asset Tauri sans élargir la permission à
un dossier entier. Sur cinq sources 3000 × 3000, l’écran annonce 3,1 Mo de sources, une charge
géométrique ×4 et 180 MP de sortie 2×. Ce calcul est explicitement présenté comme une projection,
sans inventer d’ETA ni de taille de fichier avant le préflight.

Le feedback d’activité suit désormais le même langage visuel dans l’upscale, la file d’attente et le
lecteur de preuves : roue compositor-only pendant le travail, libellé explicite dans une région
vivante et version statique lorsque macOS demande de réduire les animations.

Le premier lancement tient dans un seul dialogue accessible plutôt qu’un carrousel : durée et
coût sont annoncés, les trois repères restent visibles ensemble, le passage est toujours possible
et l’action principale ferme le guide sur la zone où déposer la première image. La préférence ne
quitte pas ce Mac et le bouton d’aide permet de rouvrir le parcours.

La profondeur suit désormais une séparation Simple/Lab persistante. Simple ne masque jamais le
moteur résolu ni une panne qui exige une action, mais retire le diagnostic Python/MLX et le contrôle
direct de la hiérarchie principale. Lab réintroduit ces faits sans changer d’écran, de source ou de
recette ; le sélecteur supporte Tab, les flèches et Espace grâce au groupe de toggles natif.

### P2 — dépasser le marché sans diluer le produit

1. **Acquis le 30 août, y compris après redémarrage :** grille de deux à quatre variantes sur une
   zone relative commune, avec zoom/pan synchronisé, profil, dimensions, runtime et axes scalaires
   par sortie. Les preuves et empreintes sont revérifiées avant réouverture. Jusqu’à huit zones
   nommées locales conservent un centre relatif et un zoom. La différence RVB écran contre la
   version 1, l’export PNG légendé de la vue visible et le cache d’aperçus ImageIO borné sont acquis.
2. Presets de destination enregistrables et raccourcis clavier macOS.
3. Face recovery seulement après gate identité/hallucination.
4. Cartes modèles/runtime avec provenance, licence, mémoire attendue et device réellement résolu.

## Règles de design retenues

- **Simple d’abord.** Un nouvel utilisateur ne choisit ni provider, dtype, tile ni worker.
- **Puissant sur demande.** Les dimensions pro, formats et modèles restent à un niveau de
  disclosure supplémentaire, pas dans la drop zone.
- **Comparer dans le même contexte.** La source ne disparaît jamais quand le résultat arrive.
- **Aucune magie silencieuse.** Un mode créatif explique qu’il peut inventer ; un mode Auto expose
  la recette finalement choisie.
- **Le long traitement libère l’interface.** File d’attente et historique remplacent les overlays bloquants
  dès l’arrivée de MLX.
- **macOS est une cible, pas un thème.** Dialogues système, Finder, raccourcis, Apple Silicon,
  focus clavier, reduced motion et VoiceOver restent des critères de sortie.
- **Équité inter-device.** Mac et RTX partagent seulement les comparaisons de qualité sur corpus
  verrouillé ; temps et mémoire restent attachés à leur hôte.

## Positionnement à viser

> Le moyen le plus simple d’obtenir sur Mac une sortie locale dont on peut expliquer le moteur,
> retrouver la preuve et comparer honnêtement la qualité.

Ce positionnement est plus défendable que « meilleur upscaler ». Il combine la simplicité des
meilleurs parcours grand public avec une transparence que les suites cloud ou boîtes noires
exposent rarement.
