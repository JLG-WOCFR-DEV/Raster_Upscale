# Benchmark UX/UI des applications d’upscale — août 2026

Snapshot : **29 août 2026**. Ce document complète
[`STATE_OF_THE_ART_2026.md`](STATE_OF_THE_ART_2026.md) avec un angle strictement produit :
parcours, interface, fonctions utilisateur et qualité d’intégration macOS. Les capacités des
concurrents viennent de leurs documentations officielles ; elles ne prouvent aucune supériorité
de qualité d’image sans replay sur le corpus Raster Upscale.

## Verdict

Raster Upscale est désormais une **alpha pratique crédible**, mais pas encore au niveau
fonctionnel des meilleures applications du marché.

- Le parcours principal est juste : glisser une image, voir la source, choisir 2× ou 4×,
  sélectionner une destination, produire localement, comparer avant/après et révéler le fichier.
- L’interface est déjà au-dessus de nombreuses apps techniques sur trois points : frontière locale
  lisible, runtime réellement résolu visible, et preuve reproductible attachée au résultat.
- La parité professionnelle manque surtout sur la comparaison détaillée, la queue annulable, le
  batch, les profils de livraison et le choix d’un moteur Apple Silicon de qualité.

La stratégie recommandée n’est pas d’exposer tous les réglages du lab. Il faut conserver la
simplicité de Pixelmator/Krea au premier niveau, puis ouvrir progressivement la puissance de
Topaz/ON1 quand le besoin le justifie.

## Références observées

| Produit | Pattern UX/UI structurant | Fonctions confirmées utiles au benchmark |
| --- | --- | --- |
| [Topaz Gigapixel](https://docs.topazlabs.com/topaz-gigapixel/user-guide) | Preview centrale, panneau de réglages, filmstrip et modes Single/Split/Side by Side | Drop fichiers/dossiers, batch, Auto ou manuel, comparaison jusqu’à quatre modèles, zoom/navigation, échelles et dimensions, face recovery, export local ou cloud |
| [Pixelmator Pro](https://support.apple.com/guide/pixelmator-pro/automatically-increase-image-resolution-pix1d6f0eac3/mac) | Une commande native et immédiate, puis outils d’export macOS cohérents | Super Resolution automatique, taille spécifique, formats/qualité/profils de couleur, original non destructif |
| [Adobe Lightroom](https://helpx.adobe.com/lightroom-cc/using/enhance-details.html) | Amélioration dans le contexte de la photo et suivi en arrière-plan | Preview press-and-hold, déplacement dans le preview, Super Resolution, batch, pile original/résultat, progression globale |
| [Adobe Generative Upscale](https://helpx.adobe.com/lightroom-cc/using/enhance-images-with-generative-ai.html) | 2×/4× avec taille résultante annoncée avant lancement | Choix d’échelle, stack, progression, intégration Filmstrip ; consommation de crédits clairement indiquée |
| [Upscayl](https://upscayl.org/) | Parcours par étapes, surface accessible et options techniques reléguées | Local desktop, batch, plusieurs modèles, Double Upscayl, formats PNG/JPEG/WebP, largeur personnalisée, copie metadata et modèles custom |
| [ON1 Resize AI 2026](https://www.on1.com/products/resize-ai/features/) | Workspace photo professionnel configurable | Avant/après, zoom, navigator, histogramme, batch/presets, largeur/hauteur/long edge, DPI, crop/fit, sharpening de sortie, formats et bit depth, soft proof/print |
| [Magnific](https://www.magnific.com/cn/ai/docs/image-upscaler) | Séparation explicite entre reproduction fidèle et invention créative | Precision vs Creative, presets, moteurs, prompt, Creativity/HDR/Resemblance, jusqu’à 16× |
| [Krea Quick Upscale](https://www.krea.ai/blog/how-to-quick-upscale-images-in-krea) | Une action rapide garde le résultat dans la même session | One-click dans le contexte, résultat ajouté sous la source, téléchargement direct, outil Enhancer séparé pour les réglages avancés |

## Matrice de parité

Légende : **oui** = utilisable dans l’app ; **partiel** = fondation présente mais parcours incomplet ;
**non** = absent de l’alpha.

| Capacité | Meilleures références | Raster Upscale U1 | Décision |
| --- | --- | --- | --- |
| Drag & drop + dialogue natif | Standard | **oui** | Conserver comme entrée principale. |
| Aperçu immédiat de la source | Standard | **oui** | Conserver la transformation en place de la drop zone. |
| Choix simple 2× / 4× | Adobe, Krea | **oui** | Bon premier niveau ; annoncer aussi les dimensions de sortie avant lancement. |
| Original préservé + destination explicite | Standard pro | **oui** | Garder le dossier et la non-écrasement visibles. |
| Exécution 100 % locale sans compte | Upscayl, ON1 en local | **oui** | Différenciation centrale, jamais cachée. |
| Runtime réellement utilisé visible | Rare | **oui** | Avantage produit issu du lab. |
| Avant/après côte à côte | Topaz, ON1 | **oui** | Ajouter zoom synchronisé et inspection 100 %. |
| Wipe draggable / press-and-hold | Topaz, Adobe | **non** | P1 : mode de comparaison compact sur une seule image. |
| Progression structurée + annulation | Adobe, Topaz | **non** | P0 avant moteur MLX long : événements, phase, ETA prudente, cancel. |
| Batch et queue | Topaz, Adobe, Upscayl, ON1 | **non** | P1 : drop multiple/dossier, sélection, reprise et erreurs par item. |
| Modèles/presets orientés contenu | Topaz, Upscayl, Magnific | **non** | P0 : `Fidèle`, `Photo`, `Texte/illustration`; détails moteur secondaires. |
| Moteur Apple Silicon neural | Topaz, Pixelmator | **non** | P0 : SeedVR2/MLX derrière admission et garde-fous, Lanczos restant fallback. |
| Nom et format de sortie maîtrisés | Toutes les apps pro | **oui** | Nom source + suffixe 2×/4×, PNG/JPEG/WebP/TIFF, qualité 95 pour les formats avec perte et renommage anti-écrasement. |
| Metadata/ICC/alpha | Adobe, ON1, Upscayl | **partiel** | P1 : politique visible alimentée par le contrat de delivery existant. |
| Dimensions, long edge, MP, PPI | Topaz, ON1 | **partiel** | Dimensions et MP prévus sont visibles ; long edge et PPI restent P1 en divulgation progressive. |
| Historique qui rouvre/rejoue un run | Krea, Lightroom | **partiel** | P1 : lier automatiquement résultat, journal et action « Rejouer ». |
| Comparaison de 2–4 moteurs | Topaz | **partiel côté preuves** | P2 : comparer la qualité, jamais les performances Mac/RTX. |
| Face recovery opt-in | Topaz, ON1 | **non** | P2 après métrique identité et avertissement d’invention. |
| Fidèle vs créatif explicite | Magnific | **contrat seulement** | P1 : l’interface doit demander l’autorisation avant toute reconstruction créative. |
| Presets print/soft proof | ON1 | **non** | Après 1.0 ; ne pas transformer l’app en suite d’impression. |
| Preuve, hash et provenance | Rare | **oui** | Avantage distinctif à rendre ouvrable sans encombrer le chemin principal. |

## Ce qui doit guider la prochaine passe

### P0 — rendre le résultat réellement compétitif sur Mac

1. Brancher un moteur MLX admis avec un preset sûr, tout en conservant Lanczos comme mode rapide
   et fidèle.
2. Remplacer l’appel monolithique par le protocole d’événements existant : phase, progression,
   sortie, erreur et annulation coopérative.
3. **Acquis en U1.1 :** livrable nommé d’après la source, PNG/JPEG/WebP/TIFF, qualité enregistrée,
   renommage anti-écrasement et accès Finder ; la preuve est rangée dans
   `.raster-upscale-evidence` sans exposer `artifacts/output.png` comme livrable.
4. **Partiel en U1.1 :** dimensions et mégapixels sont annoncés avant lancement. Ajouter une
   estimation mémoire et un avertissement pour les très grandes images avant le moteur MLX.

### P1 — atteindre la parité de workflow

1. Comparateur `Single / Wipe / Côte à côte`, zoom synchronisé et raccourci press-and-hold.
2. Queue batch locale reprenable, progression par image, annulation et retry ciblé.
3. Presets `Fidèle`, `Photo`, `Texte/illustration`, puis tiroir avancé pour dimensions, PPI,
   format, ICC et metadata.
4. Historique relié automatiquement au dernier résultat avec `Afficher`, `Rejouer` et
   `Comparer`, sans rescanner manuellement une racine.

### P2 — dépasser le marché sans diluer le produit

1. Grille de comparaison de deux à quatre moteurs sur un ROI commun, avec axes qualité du lab.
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
- **Le long traitement libère l’interface.** Queue et historique remplacent les overlays bloquants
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
