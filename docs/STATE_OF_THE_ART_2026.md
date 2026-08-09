# État de l'art 2026 — upscaling et restauration d'images

Snapshot : 9 août 2026. Recherche menée sur les dépôts, papiers et documentations
officiels. Les descriptions commerciales ci-dessous établissent des capacités produit, pas
leur supériorité qualitative. Seul un replay dans Raster_Upscale peut produire un résultat
`measured` ou `qualified`.

## Conclusion exécutive

Le marché n'a pas convergé vers un moteur universel. Il a convergé vers trois familles :

1. le redimensionnement déterministe et les moteurs rapides, utiles quand l'invention est
   indésirable ;
2. la restauration neuronale, qui corrige bruit, compression et détails sans assumer une
   génération libre ;
3. la reconstruction générative, désormais souvent one-step et contrôlable, qui optimise le
   réalisme au prix d'un risque d'invention.

La frontière produit se déplace moins vers « encore un modèle » que vers une orchestration
fiable : intention explicite, batch reprenable, comparaison visuelle, export professionnel,
gestion des modèles et preuve de ce qui a réellement tourné.

Raster_Upscale possède déjà sa différenciation la plus rare : corpus versionnés, métriques
par domaine, runs hashés et evidence bundles. Il lui manque surtout la parité d'usage sur les
quatre fondamentaux du marché : **intention, batch, comparaison et livraison**.

## Ce que dit la recherche

| Constat | Source primaire | Conséquence produit |
| --- | --- | --- |
| Fidélité et réalisme perceptuel sont en tension structurelle | [Perception–Distortion Tradeoff, CVPR 2018](https://openaccess.thecvf.com/content_cvpr_2018/html/Blau_The_Perception-Distortion_Tradeoff_CVPR_2018_paper.html) | Ne jamais afficher un « meilleur moteur » universel. |
| NTIRE 2026 maintient des classements restauration et perception séparés ; son composite reste un profil de concours nommé | [NTIRE 2026 Image SR](https://ntire-sr.github.io/2026/) | Registre multi-axes ; un composite n'existe que dans un profil explicite et conserve ses composantes. |
| Le SR mobile est jugé sur qualité et speedup | [NTIRE 2026 Mobile Real-World SR](https://arxiv.org/abs/2604.17306) | Publier cold/warm load, latence par mégapixel, débit, RAM/VRAM et taille disque. |
| Paramètres et FLOPs ne prédisent pas à eux seuls la latence réelle | [NTIRE 2026 Efficient SR](https://arxiv.org/abs/2604.03198) | Mesurer sur Mac, RTX et CPU cibles, avec tailles, dtype, tiles et power mode fixés. |
| La restauration de visages exige réalisme et conservation d'identité | [NTIRE 2026 Real-World Face Restoration](https://arxiv.org/abs/2604.10532) | Face recovery opt-in, métrique identité et avertissement contre les changements de personne. |
| Une moyenne absolue masque les régions de dégradation où un modèle échoue | [SEAL, ICLR 2024](https://github.com/XPixelGroup/SEAL) | Résultats par tranche de scale, compression et famille ; réel et synthétique séparés. |
| Les dégradations synthétiques doivent refléter le pipeline de capture et réserver des appareils/domaines non vus au test | [RAW-Domain Degradation Models, CVPR 2026](https://openaccess.thecvf.com/content/CVPR2026/html/Mosleh_RAW-Domain_Degradation_Models_for_Realistic_Smartphone_Super-Resolution_CVPR_2026_paper.html) | Versionner la distribution, publier le pire décile et geler un test hors distribution. |
| Une belle sortie SR n'est pas nécessairement meilleure pour la tâche aval | [SR4IR, CVPR 2024](https://github.com/JaehaKim97/SR4IR) | Conserver OCR, identité et futures métriques métier séparées des métriques perceptuelles. |
| La restauration de documents peut être évaluée jusqu'à l'extraction et au raisonnement, pas seulement par OCR | [NTIRE 2026 Financial Receipt Restoration and Reasoning](https://openaccess.thecvf.com/content/CVPR2026W/NTIRE/papers/Guan_NTIRE_2026_Challenge_on_End-to-End_Financial_Receipt_Restoration_and_Reasoning_CVPRW_2026_paper.pdf) | Ajouter champs, chiffres et tâche aval ; nommer l'OCR utilisé et en exiger un second pour un claim générique. |
| Les hallucinations génératives ne sont pas bien résumées par fidélité ou qualité no-reference | [Hallucination Score](https://arxiv.org/abs/2507.14367) | Tout scorer d'hallucination reste expérimental avant corrélation humaine sur le corpus cible. |
| Une hallucination doit être testée par type, position, sévérité, ajout et suppression | [HalluGen, CVPR 2026](https://github.com/edshkim98/HalluGen) | Stress suite avec masques GT, métriques locales, plusieurs seeds et pire quantile. |
| Les études humaines récentes en SR emploient de nombreux jugements par paire ; « trois raters » n'est pas une règle de puissance | [Bridging the Perception Gap, CVPR 2026](https://openaccess.thecvf.com/content/CVPR2026/html/Su_Bridging_the_Perception_Gap_in_Image_Super-Resolution_Evaluation_CVPR_2026_paper.html), [supplément](https://openaccess.thecvf.com/content/CVPR2026/supplemental/Su_Bridging_the_Perception_CVPR_2026_supplemental.pdf) et [ITU-R BT.500-15](https://www.itu.int/rec/R-REC-BT.500-15-202305-I/en) | Préenregistrer l'endpoint, calculer la puissance, randomiser/aveugler et traiter images et évaluateurs comme des groupes. |
| Les toolboxes IQA ajoutent rapidement de nouveaux scorers, y compris VLM | [IQA-PyTorch](https://github.com/chaofengc/IQA-PyTorch) | Registre extensible, mais aucune métrique nouvelle ne reçoit un badge pass/fail sans calibration locale ; revoir sa licence non commerciale avant tout embarquement. |

Le protocole du lab est donc bien orienté. Il doit être complété par une enveloppe de coût,
des profils distributionnels et un vrai gate d'admission des moteurs ; il ne doit pas être
remplacé par un score unique. Le rapport cible est un **front de Pareto** : fidélité,
perception, tâche aval, risque d'hallucination et coût restent visibles séparément.

Chaque évaluateur doit aussi devenir un artefact versionné : code et poids, prétraitement,
espace couleur, transfert, crop/alignement, dtype/device, agrégation et licence. Par exemple,
un PSNR RGB full-frame et un PSNR Y avec crop ne sont pas deux observations directement
comparables. Les métriques exploratoires sont calibrées sur un split de développement ; le
test final reste gelé. Un MLLM/VLM peut aider au diagnostic, jamais servir seul de vérité
scientifique.

## Moteurs et projets à code ouvert

### Moteurs à mesurer

| Projet officiel | Classe | Ce qu'il apporte | Décision Raster_Upscale |
| --- | --- | --- | --- |
| Lanczos | Déterministe | Vitesse, prévisibilité, absence de texture générée | Reste la baseline obligatoire et le mode archive/fidélité. |
| [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) | CNN/GAN pratique | Tiling, alpha, gris, 16 bits, x2/x4, exécutables ncnn/Vulkan | Ajouter comme contrôle de marché au benchmark RTX ; pas automatiquement comme moteur produit. |
| [PLKSR / Real-PLKSR](https://github.com/dslisleedh/PLKSR) via [Spandrel](https://github.com/chaiNNer-org/spandrel) | CNN rapide | Bon compromis de déploiement ; Spandrel unifie de nombreuses architectures | Priorité CUDA actuelle confirmée, sous réserve de la provenance et de la licence de chaque poids. |
| [SwinIR](https://github.com/JingyunLiang/SwinIR) / [HAT](https://github.com/XPixelGroup/HAT) | Transformers fidèles | Références de plafond qualité pour SR classique | Ne les ajouter que si Real-PLKSR laisse un besoin mesuré non couvert. |
| [SeedVR2](https://github.com/ByteDance-Seed/SeedVR) | DiT génératif one-step, image/vidéo | Très forte reconstruction ; chemin MLX déjà mesuré dans le projet | Conserver comme référence Mac ; l'upstream signale lui-même une sur-génération possible sur entrées peu dégradées. |
| [PiSA-SR](https://github.com/csslc/PiSA-SR) | Diffusion one-step contrôlable | Sépare fidélité pixel et détail sémantique ; tiling | Recherche externe seulement : le `LICENSE` lié par le README renvoie 404 au snapshot et les assets SD2.1/RAM/checkpoint restent à résoudre. |
| [OSEDiff](https://github.com/cswry/OSEDiff) | Diffusion one-step | Référence efficace dont dérivent plusieurs travaux suivants | Candidat de shootout, pas nouvelle intégration par défaut ; multi-assets et absence de release versionnée. |
| [VOSR](https://github.com/cswry/VOSR) | Génératif vision-only 0,5B/1,4B | Variantes one-step, benchmark réel ScreenSR, attention au texte et aux structures | Watchlist prioritaire 2026 après les candidats actuels ; audit séparé du code, poids, VAE et benchmark. |

La tendance 2025–2026 est le génératif **one-step contrôlable**. Cela ne rend pas les
pipelines plus fidèles ; cela les rend seulement plus plausibles économiquement. Le shootout
doit donc porter sur fidélité, perception, tâche, hallucination et coût.

### Code visible mais non distribuable tel quel

[SUPIR](https://github.com/Fanghua-Yu/SUPIR),
[HYPIR](https://github.com/XPixelGroup/HYPIR) et
[StableSR](https://github.com/IceClear/StableSR) sont utiles pour la veille scientifique,
mais leurs conditions actuelles restreignent l'usage commercial ou les composants neuraux.
Ils ne doivent pas être décrits comme des dépendances produit open source. DiffBIR reste un
benchmark de recherche possible, pas une priorité d'intégration.

### Apps, catalogues et runtimes

| Projet | Leçon utile | Ce qu'il ne faut pas copier |
| --- | --- | --- |
| [Upscayl](https://github.com/upscayl/upscayl) | Onboarding simple, doctor GPU, batch, Lens Viewer, modèles décrits ; local cross-platform via Real-ESRGAN/ncnn | Backend monolithique, dépendance Vulkan supposée universelle, réutilisation de code AGPL sans analyse. |
| [chaiNNer](https://github.com/chaiNNer-org/chaiNNer) | Workflows sérialisés, capacités multi-runtime, Python isolé | Éditeur nodal et surface de configuration avant 1.0. |
| [ComfyUI](https://github.com/Comfy-Org/ComfyUI) | Queue, exécution partielle, cache, gestion mémoire, plans/seeds réouvrables | Plugins arbitraires et marketplace difficiles à sécuriser. |
| [InvokeAI](https://github.com/invoke-ai/InvokeAI) | Historique qui rouvre un run et gestionnaire de modèles mature | Suite générative générale hors du scope SR. |
| [OpenModelDB](https://openmodeldb.info/) | Fiches riches par architecture, domaine et échelle | Catalogue communautaire chargé sans revue de licence, hash et sérialisation. |
| [ncnn](https://github.com/Tencent/ncnn) | Runtime C++ compact, CPU/Vulkan, FP16/INT8 | Conversion supposée équivalente sans test modèle par modèle. |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) | Providers CPU/CUDA/DirectML/OpenVINO/CoreML | Fallback silencieux sur CPU ; provider demandé et réel doivent être enregistrés. |
| [libvips](https://github.com/libvips/libvips) | I/O paresseuse, faible mémoire, ICC et haute profondeur | Remplacement du pipeline canonique avant tests alpha/ICC/16 bits et revue LGPL. |
| [Tauri](https://github.com/tauri-apps/tauri) | Shell desktop cross-platform, sidecars et permissions par capacités | Logique métier dans le frontend ou parsing de la sortie CLI humaine ; le shell doit rester un client du contrat de jobs. |

Un seul runtime rapide portable devrait être choisi initialement après un bakeoff ncnn vs
ONNX Runtime. MLX et le worker CUDA restent des voies spécialisées. TensorRT ne doit jamais
ingérer un plan arbitraire : tout cache compilé doit être reconstruit localement et lié au
modèle, runtime, pilote, GPU, précision et profil de formes.

Spandrel documente aussi que les `.pth` fondés sur pickle gardent un risque d'exécution de
code malgré ses restrictions. Le produit doit préférer `safetensors`, quarantainer les
formats à risque dans un worker sans réseau, vérifier le hash avant chargement et interdire
`trust_remote_code`.

## Produits commerciaux comparables

Le 25 juin 2026, Adobe a [annoncé un accord définitif pour acquérir Topaz
Labs](https://news.adobe.com/news/downloads/pdfs/2026/06/06252026-adobetoacquiretopazlabs-1.pdf).
L'annonce ne vaut pas preuve de clôture de l'opération ; les deux offres restent donc
comparées séparément. Elle confirme néanmoins une consolidation entre modèles spécialisés
sur l'appareil et suite créative intégrée, ce qui renforce l'intérêt d'une alternative locale,
ouverte sur ses preuves et indépendante d'un écosystème d'édition.

| Produit | Capacités officielles structurantes | À retenir | À ne pas copier |
| --- | --- | --- | --- |
| [Topaz Photo / Gigapixel](https://docs.topazlabs.com/topaz-photo/enhancements/upscale-and-resize) | Modèles locaux ou cloud, photo/texte/visage, batch, [comparaison de 2 à 4 modèles](https://docs.topazlabs.com/gigapixel-ai/functions/compare), [CLI Pro](https://docs.topazlabs.com/gigapixel-ai/gp-command-line-interface) et [nouvelle génération 2026](https://www.topazlabs.com/news/the-next-gen-release---april-2026) | Preview ROI, intentions spécialisées, grille comparative, automatisation, moteur réel visible | Auto silencieux, claims boîte noire et dépendance cloud. |
| [Adobe Photoshop / Camera Raw](https://helpx.adobe.com/photoshop/desktop/repair-retouch/clean-restore-images/enhance-image-quality-with-generative-upscale.html) | Super Resolution, modèles génératifs partenaires, RAW/DNG, calques, métadonnées, ICC, [batch](https://helpx.adobe.com/photoshop/desktop/automate-tasks/process-a-batch-of-files/convert-files-with-the-image-processor.html) | Pipeline couleur et metadata, traitement non destructif, modèle sélectionné explicitement | Devenir un agrégateur de modèles ou un éditeur généraliste. |
| [ON1 Resize AI](https://www.on1.com/products/resize-ai/) | Standard rapide vs diffusion haute qualité, batch, dimensions physiques, DPI, ICC, soft proof, impression | Taille physique + PPI, profils de livraison et préflight mémoire | Impression directe, gallery wraps et outils photo annexes avant 1.0. |
| [Magnific / Freepik](https://www.freepik.com/ai/image-upscaler) | Precision vs Creative, créativité/ressemblance, prompt, batch, API cloud | Rendre l'autorisation d'inventer explicite et réversible | Prompt au cœur du flux fidèle, best-of-n et upload obligatoire. |
| [Let's Enhance](https://help.letsenhance.io/en/article/which-operations-to-choose-1a75vsd/) | Presets Prime/Gentle/Balanced/Strong/Ultra, modes texte/photo/art, batch | Traduire les paramètres en intentions compréhensibles et documenter les limites texte | Faire passer une promesse marketing pour un domaine mesuré. |
| [Claid](https://docs.claid.ai/) | Job API déclaratif, chaînes d'opérations, async, batch et webhooks | Contrat de job orienté résultat et événements stables | Services distants et webhooks avant que le moteur local soit stable. |

Topaz documente lui-même que les outils très génératifs doivent être appliqués au bon domaine
et peuvent produire un résultat sur-traité ; Freepik distingue Precision et Creative. Le bon
choix n'est donc pas de cacher ce compromis, mais de le rendre explicite et mesurable.

## Écart produit et réponse de la roadmap

| Capacité | État du marché | Raster_Upscale aujourd'hui | Réponse |
| --- | --- | --- | --- |
| Intention | Presets orientés usage | Paramètres surtout moteur | J7 + A9 : intention/domaine → recette explicite. |
| Batch | Standard dans toutes les apps matures | Corpus/campagnes, pas vrai batch utilisateur | J1–J5 : journal, backpressure, reprise et destination. |
| Comparaison | Wipe, side-by-side, parfois quatre candidats | Rapports lab, pas workspace produit | P1 puis U4 : original + 2–4 candidats, ROI et métriques. |
| Livraison | Dimensions, PPI, formats, ICC, metadata | PNG canonique solide, dérivé produit limité | J6/J9, P3 et S5. |
| Automation | CLI ou API déclarative | CLI riche mais sortie machine partielle | A1–A6 puis contrôleur de jobs. |
| Modèles | Cartes, compatibilité et téléchargement | Gestionnaire headless partiel | I9, A7/A9, J8 et U5. |
| Preuve | Rarement exposée | Principal avantage existant | Préserver bundles, hashes, domaine et statut de preuve dans chaque écran. |

## Décisions de portefeuille

À construire :

- intentions `faithful`, `restore`, `creative-experimental` combinées à un domaine explicite ;
- détails avancés séparés pour fidélité pixel et reconstruction sémantique ;
- cibles scale, dimensions, mégapixels, taille physique + PPI et restauration `1x` ;
- queue bornée et reprenable, preview ROI et comparaison de deux à quatre candidats ;
- cartes modèle/runtime séparées, avec valeurs demandées et réellement appliquées ;
- profils de benchmark fidélité, perception, tâche, risque et coût ;
- challenge commercial importable avant tout claim comparatif.

À surveiller : VOSR en priorité, puis OSEDiff/PiSA dans un shootout unique ; ncnn vs ONNX
Runtime pour le chemin portable ; libvips pour les très grandes images.

À écarter : marketplace, modèles communautaires non curatés, éditeur nodal, éditeur photo
généraliste, cloud obligatoire, score qualité unique, prompts en mode fidèle, best-of-n avant
validation et nouveau moteur sans gate d'admission.

Le sidecar de preuve actuel reste la priorité de provenance. Les
[Content Credentials C2PA 2.4](https://spec.c2pa.org/specifications/) sont une piste
d'interopérabilité post-1.0, après définition de l'identité de signature et de la politique
de metadata ; elles ne remplacent pas les evidence bundles du lab.
