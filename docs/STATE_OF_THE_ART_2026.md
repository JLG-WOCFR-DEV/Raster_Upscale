# État de l'art 2026 — upscaling et restauration d'images

Snapshot : 9 août 2026. Recherche menée sur les dépôts, papiers et documentations
officiels. Les descriptions commerciales ci-dessous établissent des capacités produit, pas
leur supériorité qualitative. Seul un replay dans Raster_Upscale peut produire un résultat
`measured` ou `qualified`. Ligne Clarity / Crystal ajoutée le 16 septembre 2026 : ce n’est
pas un re-snapshot du marché.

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
par domaine, runs hashés et evidence bundles. Au 30 août, la surface macOS couvre désormais
les trois premiers fondamentaux d'usage — **intention, batch et comparaison** — dans un flux
local. Une source peut conserver deux à quatre variantes, les retrouver après redémarrage depuis
leurs preuves hashées et les examiner sur une zone relative synchronisée. Le mode Lab expose les
axes scalaires enregistrés sans fabriquer de score global ; jusqu’à huit zones nommées rappellent
un centre relatif et son zoom sans modifier les preuves. Une différence RVB écran contre la
version 1 et l’export PNG légendé de la zone visible sont disponibles sans modifier les preuves.
Les grandes sorties sont décodées dans la grille depuis des copies ImageIO de 3 072 px maximum,
mises en cache hors preuves sous un plafond de 64 fichiers et 512 Mo.
L’historique local relie aussi un batch mono-image terminé ou son run à deux reprises explicites :
rouvrir le résultat vérifié, ou préparer la même recette sans démarrer de traitement. Les chemins,
la source et le livrable sont relus derrière le contrat Tauri et leurs empreintes doivent encore
correspondre. Upscale et File d’attente peuvent aussi importer une recette après validation de son
schéma, de son empreinte, du manifeste et du resolver local, conserver son domaine exact, puis
réexporter la recette courante par la feuille macOS sans lancer de traitement.
L'écart produit se concentre désormais
sur la livraison professionnelle et la gestion graphique des modèles.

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

| Projet officiel | Classe | Licence (vérifiée le) | Ce qu'il apporte | Décision Raster_Upscale |
| --- | --- | --- | --- | --- |
| Lanczos | Déterministe | N/A (filtre, pas de poids) | Vitesse, prévisibilité, absence de texture générée | Reste la baseline obligatoire et le mode archive/fidélité. |
| [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) | CNN/GAN pratique | code BSD-3-Clause ; licence des poids non clarifiée séparément ; conversion safetensors tierce pinnée mais `review-required` (20 août 2026) | Tiling, alpha, gris, 16 bits, x2/x4, exécutables ncnn/Vulkan | Contrôle de marché RTX préparé en `research-external-only`, sans téléchargement ni preuve d'exécution ; pas automatiquement un moteur produit. |
| [PLKSR / Real-PLKSR](https://github.com/dslisleedh/PLKSR) via [Spandrel](https://github.com/chaiNNer-org/spandrel) | CNN rapide | code Apache-2.0 / MIT selon dépôt ; poids Nomos CC-BY-4.0 déjà pinnés (13 août 2026) | Bon compromis de déploiement ; Spandrel unifie de nombreuses architectures | Priorité CUDA actuelle confirmée, sous réserve de la provenance et de la licence de chaque poids. |
| [SwinIR](https://github.com/JingyunLiang/SwinIR) / [HAT](https://github.com/XPixelGroup/HAT) | Transformers fidèles | Apache-2.0 (code) ; poids séparés (13 août 2026) | Références de plafond qualité pour SR classique | Ne les ajouter que si Real-PLKSR laisse un besoin mesuré non couvert. |
| [SeedVR2](https://github.com/ByteDance-Seed/SeedVR) | DiT génératif one-step, image/vidéo | Apache-2.0 amont ; assets HF à hasher (13 août 2026) | Très forte reconstruction ; chemin MLX déjà mesuré dans le projet | Conserver comme référence Mac ; l'upstream signale lui-même une sur-génération possible sur entrées peu dégradées. Le 7B q8 est un smoke exploratoire (R18), pas une recommandation. |
| [PiSA-SR](https://github.com/csslc/PiSA-SR) | Diffusion one-step contrôlable | README Apache-2.0 ; fichier `LICENSE` 404 (13 août 2026) | Sépare fidélité pixel et détail sémantique ; tiling | Worker CUDA de recherche **en service** ; pas un slot produit. Le `LICENSE` 404 et les assets SD2.1/RAM/checkpoint bloquent seulement le cache géré et le bundle de poids. |
| [OSEDiff](https://github.com/cswry/OSEDiff) | Diffusion one-step | à auditer fichier par fichier (13 août 2026) | Référence efficace dont dérivent plusieurs travaux suivants | Candidat de shootout, pas nouvelle intégration par défaut ; multi-assets et absence de release versionnée. |
| [VOSR](https://github.com/cswry/VOSR) | Génératif vision-only 0,5B/1,4B | code Apache-2.0 à `25fbf8e6` ; poids / VAE / DINOv2 à auditer (13 août 2026) | Variantes one-step, benchmark réel ScreenSR, attention au texte et aux structures | S0 exécuté : `research-external-only` (`docs/examples/vosr-admission-report-v1.json`). Pas d'intégration produit. |
| [ODTSR](https://github.com/RedMediaTech/ODTSR) | STISR / document, base Qwen-Image 20B | Apache-2.0 (13 août 2026) | Fort sur le texte ; CVPR 2026 | Watchlist texte ; S0 seulement si le wedge documentaire est accepté ; base 20B à auditer séparément. |
| [Thera](https://github.com/prs-eth/thera) | Arbitrary-scale anti-aliasé | Apache-2.0, TMLR 2025 (13 août 2026) | Échelle continue sans aliasing | Watchlist J9 ; pas d'intégration avant un besoin mesuré. |
| [AuraSR](https://github.com/fal-ai/aura-sr) / AuraSR-v2 | GAN 600M ×4 | CC-BY-SA-4.0 (13 août 2026) | Lane perceptuelle rapide, poids safetensors, architecture Spandrel ≥ 0.4.2 | Admission S0 puis slot conditionnel (R8) ; ShareAlike si redistribution des poids. |
| TinySR / IFCSR | CNN / recherche compacte | à auditer (13 août 2026) | Veille efficacité | Veille seulement ; pas de S0 avant audit licence. |
| [FluxSR](https://github.com/JianzeLi-114/FluxSR) | Diffusion, base FLUX.1-dev | exclu : base non commerciale (13 août 2026) | — | Exclu du produit distribuable, même statut que SUPIR/HYPIR. |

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
| [ComfyUI](https://github.com/Comfy-Org/ComfyUI) | File d’attente, exécution partielle, cache, gestion mémoire, plans/seeds réouvrables | Plugins arbitraires et marketplace difficiles à sécuriser. |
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
| [Clarity / Crystal (philz1337x)](https://github.com/philz1337x/clarity-upscaler) | Open Magnific : SD 1.5 img2img + ControlNet Tile ; Crystal / Flux fermés *(ligne ajoutée 16 sept. 2026)* | Deux passes visibles, masque qui protège, coutures et coût local (HY-I). Campagne SeedVR2 ×2→×2 vs ×4 figée (HY-25), sans inférence. | Juggernaut, UltraSharp, wrapping A1111, API cloud, slider 16×. |
| [Let's Enhance](https://help.letsenhance.io/en/article/which-operations-to-choose-1a75vsd/) | Presets Prime/Gentle/Balanced/Strong/Ultra, modes texte/photo/art, batch | Traduire les paramètres en intentions compréhensibles et documenter les limites texte | Faire passer une promesse marketing pour un domaine mesuré. |
| [Claid](https://docs.claid.ai/) | Job API déclaratif, chaînes d'opérations, async, batch et webhooks | Contrat de job orienté résultat et événements stables | Services distants et webhooks avant que le moteur local soit stable. |

Topaz documente lui-même que les outils très génératifs doivent être appliqués au bon domaine
et peuvent produire un résultat sur-traité ; Freepik distingue Precision et Creative. Le bon
choix n'est donc pas de cacher ce compromis, mais de le rendre explicite et mesurable.

## Écart produit et réponse de la roadmap

| Capacité | État du marché | Raster_Upscale aujourd'hui | Réponse |
| --- | --- | --- | --- |
| Intention | Presets orientés usage | Profils Fidèle, Photo et Texte / illustration résolus en recettes explicites sans fallback silencieux | Conserver le moteur réel, le domaine et l'intention dans chaque preuve. |
| Batch | Standard dans toutes les apps matures | File d’attente locale multi-image avec réordonnancement, vignettes, projection pixels, annulation, pause sûre, reprise et retry ciblé | Durcir les très gros lots et les erreurs partielles avant 1.0. |
| Comparaison | Wipe, side-by-side, parfois quatre candidats | Résultat, wipe et côte à côte, plus grille durable de 2–4 variantes avec zoom/pan synchronisé, zones nommées, différence RVB écran, export PNG légendé, cache ImageIO borné, runtime et axes scalaires du Lab | Préserver ce contrat sans réduire les axes à un score global. |
| Historique, recettes et support | Réouverture d’un résultat, relance depuis des réglages antérieurs, partage de presets et diagnostic support | Recherche locale et index natif privé du dernier résultat, reprise d’un batch mono-image vers le résultat vérifié ou une recette préremplie, import/export canonique sans exécution implicite, puis diagnostic `support-safe-v1` opt-in allowlisté et scanné avant écriture locale privée | Ajouter les exports de challenge prévus par U6. |
| Livraison | Dimensions, PPI, formats, ICC, metadata | PNG canonique solide, dérivé produit limité | J6/J9, P3 et S5. |
| Automation | CLI ou API déclarative | CLI riche mais sortie machine partielle | A1–A6 puis contrôleur de jobs. |
| Modèles | Cartes, compatibilité et téléchargement | Gestionnaire macOS graphique : inventaire/licences, install locale, vérification, retrait et téléchargement allowlisté reprenable | Étendre uniquement après admission et clarification des licences. |
| Preuve | Rarement exposée | Principal avantage existant | Préserver bundles, hashes, domaine et statut de preuve dans chaque écran. |

## Décisions de portefeuille

À construire :

- détails avancés séparés pour fidélité pixel et reconstruction sémantique ;
- cibles scale, dimensions, mégapixels, taille physique + PPI et restauration `1x` ;
- cartes modèle/runtime séparées, avec valeurs demandées et réellement appliquées ;
- profils de benchmark fidélité, perception, tâche, risque et coût ;
- challenge commercial importable avant tout claim comparatif.

À surveiller : VOSR (admission S0 lecture seule possible, R7), AuraSR (S0 conditionnel,
R8), ODTSR (texte), Thera (échelle arbitraire) et SeedVR2-7B (smoke Mac R18) ; OSEDiff/PiSA
restent dans un shootout unique dont la shortlist est recalculée à l'ouverture ; ncnn vs
ONNX Runtime / Windows ML pour le chemin portable ; libvips pour les très grandes images.
FluxSR reste exclu (base FLUX.1-dev non commerciale), comme SUPIR/HYPIR/StableSR.

À écarter : marketplace, modèles communautaires non curatés, éditeur nodal, éditeur photo
généraliste, cloud obligatoire, score qualité unique, prompts en mode fidèle, best-of-n avant
validation et nouveau moteur sans gate d'admission.

Le sidecar de preuve actuel reste la priorité de provenance. Les
[Content Credentials C2PA 2.4](https://spec.c2pa.org/specifications/) sont une piste
d'interopérabilité post-1.0, après définition de l'identité de signature et de la politique
de metadata ; elles ne remplacent pas les evidence bundles du lab.

## Addendum 13 août 2026

Ce snapshot du 9 août n'est pas réécrit. Les faits suivants ont été revérifiés le 13 août
2026 sur les sources primaires (voir aussi
[`ROADMAP_EXECUTION_2026H2.md`](ROADMAP_EXECUTION_2026H2.md) §1). Ils n'admettent aucun
moteur et ne changent aucune exclusion existante.

- [VOSR](https://github.com/cswry/VOSR) a publié code et checkpoints 0.5B/1.4B one-step le
  10 avril 2026, avec le benchmark ScreenSR. L'admission S0 lecture seule est possible
  immédiatement (paquet R7). Les licences des poids et du VAE SD 2.1 restent à auditer
  fichier par fichier.
- [mflux 0.18](https://github.com/filipstrand/mflux) expose `seedvr2-3b` **et**
  `seedvr2-7b`. Un smoke 7B q8 sur Mac est un paquet séparé (R18), statut exploratory.
- [ODTSR](https://github.com/RedMediaTech/ODTSR) (CVPR 2026, Apache-2.0) et
  [Thera](https://github.com/prs-eth/thera) (TMLR 2025, Apache-2.0) entrent en watchlist.
- [AuraSR / AuraSR-v2](https://github.com/fal-ai/aura-sr) : GAN ×4, poids safetensors,
  CC-BY-SA-4.0, architecture supportée par Spandrel ≥ 0.4.2. Admission S0 puis slot
  conditionnel (R8). Le ShareAlike se déclenche sur la redistribution des poids, pas sur
  l'inférence locale.
- [FluxSR](https://github.com/JianzeLi-114/FluxSR) est exclu : base FLUX.1-dev non
  commerciale, même statut que SUPIR/HYPIR.
- TinySR / IFCSR restent en veille ; licences non auditées.
- DirectML est en « sustained engineering » ; le chemin Windows actif est Windows ML
  (ONNX Runtime + EP constructeurs, Windows 11 24H2+). Recadrage bakeoff : paquet R17.
- Les gain maps HDR ISO 21496-1:2025 sont émises par défaut par iPhone/Pixel. Politique
  de détection + strip : paquet R3. JPEG XL reste différé après 1.0.
- IQA-PyTorch reste PolyForm Noncommercial 1.0.0 : ne jamais embarquer pyiqa ; implémenter
  depuis les dépôts d'origine (paquet R14).

Cette watchlist est revue chaque trimestre. Prochaine revue : novembre 2026. La shortlist
S12 est recalculée à l'ouverture du shootout ; aucun candidat n'est grandfathered.
