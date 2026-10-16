# Roadmap hybride — cils, texte, détails fins

> **Historique depuis le 16 octobre 2026.** L'ordre des travaux est fixé uniquement
> par [ROADMAP.md](../ROADMAP.md). Cette page conserve les lots HY.

**Amendement du 25 septembre 2026 :** la [roadmap détails créatifs](ROADMAP_CREATIVE_DETAIL_2026-09-25.md)
complète cette feuille et précise son périmètre génératif. Inventer des cils ou une
texture de peau plausibles est un bénéfice recherché, évalué séparément de la fidélité.
Une finition SDXL/Sesqui conditionnée par la photo entre dans la recherche autorisée ;
la formulation historique « pas de second générateur T2I » ci-dessous ne l'exclut pas.
Les lots CD réutilisent HY-A/HY-B, sans attendre un collage HY-F ni renuméroter HY.
L'ordre produit actuel est celui de [M18](ROADMAP_APP_2026-09-18.md).

**Statut :** feuille **satellite**. Elle ne remplace pas la
[roadmap active Astra / Grok](ROADMAP_ASTRA_GROK_2026-09-08.md) ni le
[plan R13 du 13 septembre](audits/2026-09-13/PLAN_GROK.md).  
**Date :** 15 septembre 2026 ; **révision 16 septembre 2026** (craft local
Clarity / Crystal, sans leur prior).  
**Fondement :** revue papiers 2024–2026 (DiffBIR, PiSA-SR, TIGER/TiGeSR,
GlyphSR/NCAP, PortraitSR, CodeFormer++), mesures lab SeedVR2 q8 vs Lanczos,
et lecture du pipeline ouvert Clarity (SD 1.5 img2img, pas un candidat).  
**Rédiger cette page ne signifie pas que les lots sont implémentés.**

Ordre de vérité (jamais inverser) :

```text
qualité mesurée
→ sélection de moteur
→ port matériel
→ hybridisation et garde-fous
→ UI produit
```

H0–H2 (stabilisation, file, candidate Mac) restent devant toute hybridisation
produit. Les lots HY-01 à HY-05 (exposer ce qui existe déjà) peuvent avancer en
parallèle des lots UI R13-06 à R13-11, **sans nouveau moteur**. HY-23 à HY-25
(craft local : coutures, trop restaurer, ×2 puis ×2) viennent **après HY-A**,
toujours sans nouveau réseau.

---

## 1. Décision

Une voie hybride a du sens **localement** (cils, cheveux, glyphes illisibles),
pas comme un second générateur T2I (Flux, Krea, MiniMax).

| Intention | Traitement | Risque |
| --- | --- | --- |
| Archive / document peu abîmé | Lanczos seul | Lissage, zéro invention |
| Photo, texture, cils | Restaurer puis, si l’utilisateur l’autorise, générer | Invention d’identité / de texture |
| Texte très dégradé (×4 dur) | Neural mesuré (aujourd’hui SeedVR2) | Lettres réécrites si prior OCR |
| Texte peu dégradé (×2) | Lanczos | Over-restore déjà mesuré comme pire pour l’OCR |

Deux livrables distincts (Fidèle et Photo IA) sont le hybride **défendable**
aujourd’hui. Un **collage spatial** dans une seule image est de la recherche,
pas un preset Simple.

---

## 2. Ce qui existe déjà (ne pas reconstruire)

| Brique | Où | Conséquence |
| --- | --- | --- |
| Recette créative à deux passes | `recipes/` : Lanczos → `artifacts/faithful-intermediate.png` hashé, puis SeedVR2 | HY-01 n’a pas à recalculer Lanczos : il doit **montrer** l’artefact |
| Audition ROI | AE4, `AuditionDialog` : Fidèle / Net / Photo IA, 32–1024 px | HY-02 relie cette géométrie aux zones nommées |
| 2–4 variantes + 8 ROI nommés | `comparisonRois.ts` (`MAX_NAMED_COMPARISON_ROIS = 8`) | Assez pour cils / texte / texture, sans nouveau schéma de masque |
| PiSA `lambda_pix` / `lambda_sem` | `manifests/builtin/pisasr.yaml`, worker CUDA isolé | Mesure (HY-11), pas slot Mac |
| Juges | OCR EN/FR, LPIPS, redgrad, FaceNet proxy, glyphe S6, traits S6 | Réutiliser ; S6 n’est pas fermé |
| Import commercial | challenge existant | HY-19 = même ROI, pas un nouveau protocole |

Trou produit n°1 du marché (audit 13 sept.) : **CNN de restauration**, pas Flux.
C’est le stage 1 DiffBIR. Il est déjà le lot **A05 / R13-13**.

Clarity / Crystal (philz1337x) : alternative Magnific **générative**. Le dépôt
ouvert est de l’img2img SD 1.5 + ControlNet Tile. Crystal / Flux sont fermés,
sans hash. On vole le **craft** (deux passes visibles, masque qui protège,
coutures, coût local). On n’importe **pas** le prior. Lots **HY-I**.

---

## 3. Portes d’arrêt (non négociables)

1. Aucun nouveau moteur parce qu’il est populaire.
2. Aucun collage spatial dans le livrable Simple avant HY-18 (A/B aveugle du
   composite vs moteur unique).
3. Aucun prior OCR qui peut changer une lettre (NCAP / GlyphSR).
4. Aucun GFPGAN / CodeFormer / Flux / Krea / MiniMax en enhance silencieux.
5. Aucun Advisor qui choisit « plus de détail ici » (A06/G27 seulement après
   calibration).
6. Aucun best-of-n sur cils ou texte.
7. Photo IA reste interdit sur `document-text` tant que S6 + OCR ×2 ne disent
   pas le contraire.
8. Licences code / checkpoint / base / assets restent **séparées**.
9. CUDA et Mac restent des hôtes distincts : un `λsem` RTX n’est pas un résultat
   MFLUX.
10. Ne pas éditer le bloc généré de `STATUS.md` pour ces lots ; ils n’entrent
    pas dans `roadmap-state.yaml` tant qu’ils ne sont pas des items Terra/Luna.
11. Aucun wrapping A1111 / ComfyUI, aucun checkpoint Civitai, aucun
    4x-UltraSharp, aucun poids Crystal / Flux, même « en local ».
12. Aucun libellé Magnific (`creativity`, `resemblance`, `HDR`, `fractality`)
    dans l’UI. Invention = mot vrai, ou silence.

---

## 4. Jalons hybrides (après H0, pas à la place)

| Jalon | Résultat utilisateur | Sortie | Peut rester absent |
| --- | --- | --- | --- |
| **HY-A** Exposer | Après Photo IA, on compare Lanczos et SeedVR2 **sur les cils** sans relancer | HY-01–HY-05 | CNN, PiSA, masque |
| **HY-B** Inspecter | Crop 1:1 du master + zone d’audition mémorisée | HY-06–HY-08 | Nouveau moteur |
| **HY-I** Craft local | Coutures / N tuiles, trop restaurer, ×2→×2 figé (pas 16×) | HY-23–HY-25 | Prior SD, Crystal, 16× produit |
| **HY-C** Restaurer | Un CNN conservateur admis **ou** rejet documenté | HY-09–HY-10 = A05/R13-13 | Génératif local |
| **HY-D** Régler | Preuve PiSA : cils vs texte, `λpix`/`λsem` | HY-11–HY-13 | Slot produit PiSA |
| **HY-E** Juger | Protocoles cils + glyphes assez durs pour dire non | HY-14–HY-15 | Fermeture S9 identité |
| **HY-F** Coller | Composite masqué **recherche** ; décision admettre / rejeter | HY-16–HY-18 | Produit Simple |
| **HY-G** Comparer | Topaz/Krea sur le **même** ROI | HY-19 = A07 | Claim « mieux que » |
| **HY-H** Produit | Uniquement si une porte HY-D ou HY-F passe | HY-20–HY-22 | Mélange auto |

```text
R13-01…05 (H0) ──► R13-06/08 ──► HY-A ──► HY-B ──► HY-I (craft local)
                         │
A05 / R13-13 ────────────┴──► HY-C
A03 (multi-moteur) ──► seulement HY-21
PiSA CUDA existant ──► HY-D ──► (si positif) HY-H Lab knobs
S6 + ROI cils ──► HY-E ──► HY-F recherche
A07 import ──► HY-G
```

HY-I n’avance pas A05, n’ouvre pas A06 et n’est pas un slider 16×.

---

## 5. Lots

Taille : **S** une session, **M** 1–2, **L** 3–5, **XL** matériel / protocole.
Statuts initiaux : `ready` seulement si les dépendances listées sont réellement
livrées. Rédiger ≠ livrer.

Répartition : **Grok** = UI/CLI sur contrat existant ; **Astra** = nouveau
contrat (masque, multi-moteur, Advisor) ; **Propriétaire** = CUDA, votes
humains, sorties commerciales, licences.

### HY-A — Exposer l’hybride déjà calculé

#### HY-01 — Intermédiaire fidèle dans le comparateur · Grok · M · P1

- **Dépendances :** recette créative actuelle ; R13-06 si l’audition est encore
  illisible. Pas A03.
- **Problème :** `run.json` porte `artifacts.faithful_intermediate` et son
  SHA-256. L’UI Simple ne le propose pas comme variante.
- **Travail :**
  1. Lire l’artefact depuis le pont desktop existant (relecture hash +
     géométrie identique au livrable).
  2. L’injecter comme variante **non exécutée** dans `useVariantComparison`
     lorsque l’intention est `creative-experimental`.
  3. Libellé explicite : « Fidèle (intermédiaire) » vs « Photo IA ». Jamais
     « original agrandi » (l’original n’a pas la géométrie cible).
  4. Ne pas relancer Lanczos si le hash correspond.
- **Fichiers probables :** `recipes/artifacts.py` (lecture seule), pont Rust
  résultat, `app/src/upscale/types.ts`, `useVariantComparison.ts`,
  `VariantComparisonDialog.tsx`, `variantHistory.ts`, tests recettes + E2E.
- **Tests :** run créatif avec intermédiaire présent ; hash divergent → refus
  d’afficher, pas de fallback silencieux ; run Fidèle sans intermédiaire →
  aucune fausse variante ; 2–4 variantes, plafond inchangé ; reprise après
  quit : la paire revient si les preuves sont intactes.
- **Done :** après un Photo IA, l’utilisateur compare cils/texte en 1:1 entre
  Lanczos cible et SeedVR2, sans nouvelle inférence.
- **Hors lot :** masque, troisième moteur, PiSA.
- **Livré (16 sept. 2026) :** variante non exécutée **Fidèle (intermédiaire)**
  dans le comparateur Photo IA ; hash + géométrie relus ; refus si divergence.
  Pas de relance Lanczos.

#### HY-02 — Audition → zone nommée du comparateur · Grok · M · P1

- **Dépendances :** HY-01 utile mais pas bloquant ; AE4.
- **Travail :** au choix explicite (« Retenir cette zone »), convertir le ROI
  source d’audition en `NamedComparisonRoi` (centre relatif + zoom 1:1
  approximé). Plafond 8 inchangé. Label éditable, défaut « Zone testée »,
  jamais auto-détecté « cils ».
- **Fichiers :** `AuditionDialog.tsx`, `useAudition.ts`, `comparisonRois.ts`,
  `useVariantComparison.ts`, persistence `LAST_UPSCALE_COMPARISON_KEY`.
- **Tests :** ROI 32 px et 1024 px ; bord d’image (marge tronquée AE4) ; source
  changée invalide la zone ; aveugle d’audition ne fuit pas le nom du moteur
  dans le label ; clavier.
- **Done :** une zone cils testée en audition se retrouve dans le wipe plein
  cadre, même centre relatif.
- **Livré (16 sept. 2026) :** **Retenir cette zone** (label éditable, défaut
  « Zone testée », jamais « cils ») ; centre relatif + zoom 1:1 ; plafond 8 ;
  source changée → zone invalidée ; aveugle d’audition sans nom de moteur.

#### HY-03 — Vocabulaire d’intention et de risque · Grok · S · P1

- **Dépendances / overlap :** [R13-08](audits/2026-09-13/PLAN_GROK.md). Si
  R13-08 n’est pas fait, le faire **ici avec le même contrat** (identifiants
  internes inchangés). S’il est fait, n’ajouter que les microcopies hybrides.
- **Proposition d’affichage :** Fidèle · Netteté douce · Créatif IA · Texte /
  illustration.
- **Travail :** trois profils Lanczos le disent ; Texte n’est pas une
  restauration OCR ; Créatif IA annonce l’invention **avant** lancement ;
  Photo IA reste refusé sur document. **Interdit** dans l’UI : `creativity`,
  `resemblance`, `HDR`, `fractality` (noms Magnific / Clarity). Unsharp de
  livraison reste un **post** divulgué, jamais fondu dans SeedVR2.
- **Fichiers :** `presets.ts`, `useAudition.ts`, `FirstRunGuide.tsx`,
  `GUIDE_UTILISATEUR.md`, tests presets/E2E.
- **Done :** aucun libellé « Photo » ou « Texte » qui cache le moteur. Recettes
  historiques se rouvrent. Aucun slider qui imite Magnific.
- **Livré (16 sept. 2026) :** Fidèle · Netteté douce · Créatif IA · Texte /
  illustration ; invention annoncée avant lancement ; Créatif IA refusé sur
  document. Pas de `creativity` / `resemblance` / `fractality`.

#### HY-04 — Deux passes visibles dans le résumé de résultat · Grok · S · P2

- **Dépendances :** HY-01.
- **Travail :** résumé Simple : « 2 passes · intermédiaire fidèle conservé ».
  Lab : `recipe_hash`, `invention_allowed`, chemins et SHA-256 des deux
  artefacts. Finder sur l’intermédiaire **et** le livrable.
- **Done :** l’utilisateur comprend qu’il peut revenir au Lanczos cible sans
  relancer. Aucune promesse de fidélité certifiée (R13-07).
- **Livré (16 sept. 2026) :** résumé « 2 passes · intermédiaire fidèle conservé » ;
  Lab : empreinte recette, invention, chemins et SHA-256 des deux artefacts ;
  Finder sur l’intermédiaire **et** le livrable.

#### HY-05 — Guide : quand tester les cils, quand rester Lanczos · Grok · S · P2

- **Overlap :** G23.
- **Travail :** une page courte dans le guide : cils/texture → audition puis
  comparaison HY-01 ; document lisible → Texte/Fidèle ; document illisible →
  Créatif IA **et** relecture OCR humaine. Aucun claim vs Topaz.
- **Done :** les instructions se déroulent sur des comportements existants.
- **Livré (16 sept. 2026) :** [GUIDE_UTILISATEUR.md](GUIDE_UTILISATEUR.md)
  § « Cils, texture, texte : que lancer » ; aucun claim commercial.

---

### HY-B — Inspecter sans inventer

#### HY-06 — Audition dans les preuves Lab · Grok · M · P2

- **Travail :** si le plan d’audition est déjà hashé (AE4), l’afficher dans le
  panneau Lab du run : géométrie, candidats, runtime, cache hit. Pas de
  nouveau score.
- **Done :** un chercheur reconstitue la zone cils depuis le ZIP sans l’UI.
- **Livré (16 sept. 2026) :** Lab relit le plan d’audition hashé (géométrie,
  candidats, runtime, cache hit). Pas de nouveau score.

#### HY-07 — Crop master 1:1 sur zone haute fréquence · Grok · L · P2

- **Overlap :** [R13-14](audits/2026-09-13/PLAN_GROK.md). Ne pas dupliquer :
  **exécuter R13-14** avec critère d’acceptation hybride : un cil / un glyphe
  connu est inspectable sans la copie 3072 px.
- **Contrat Astra si le crop change l’identité d’aperçu :** préciser espace
  couleur, profondeur, cache borné (déjà dans R13-14).
- **Done :** motif haute fréquence réellement vu ; diff RVB reste un outil
  visuel, pas un score.
- **Livré (15 sept. 2026) :** bouton **Lire le master 1:1** dans le comparateur ;
  extract ImageIO borné à 1 024 px, cache `master-crops-v1` ; espace et
  profondeur d’aperçu et du fichier affichés ; la copie 3 072 px n’est plus
  l’identité 1:1.

#### HY-08 — Carte de difficulté en Lab, lecture seule · Grok · M · P3

- **Dépendances :** signaux existants (`face_art`, residual HF, redgrad,
  clipping). Pas de nouvel évaluateur non calibré.
- **Travail :** overlay Lab optionnel : « zones où un génératif est le plus
  tentant » à partir de grandeurs **déjà** dans `postprocess.json` /
  métriques ROI. Légende : non calibré, pas un masque de mixage.
- **Stop :** si ça ressemble à un Advisor, couper. A06 n’est pas ouvert.
- **Done :** un humain peut viser les cils plus vite. Zéro action automatique.
- **Livré (16 sept. 2026) :** Lab, **Lecture haute fréquence** (détails fermés) relit
  clipping / redgrad / `face_art_*` déjà présents dans `postprocess.json` et les
  `roi_metrics` du run ; overlay des boîtes ROI existantes, sans fausse couleur ;
  légende non calibrée, pas un masque de mixage, aucune action. Hash sidecar
  divergent → carte omise. A06 reste fermé.

---

### HY-I — Craft local (Clarity sans le prior)

Volé chez philz1337x : deux passes visibles (déjà HY-A), masque qui **protège**
(HY-F), coût d’échelle lisible, ×2 successifs **mesurés**. Pas leur SD, pas
leur 38K marketing, pas leur API.

#### HY-23 — Frontières de tuiles et coût local · Grok · M · P2

- **Dépendances :** HY-A utile (wipe) ; métriques déjà écrites
  (`tile_vertical_boundaries_px`, `tile_horizontal_boundaries_px`,
  `seam_analysis_preview`) ; préflight mémoire existant. Pas A03.
- **Problème :** Crystal vend le gigapixel. Nous avons les coutures dans
  `run.json` mais l’app ne les montre pas sur le wipe, et le préflight ne dit
  pas « N tuiles » quand le plan en impose.
- **Travail :**
  1. Overlay Lab optionnel des frontières enregistrées sur le wipe / 1:1
     (même géométrie cible). Lanczos plein cadre → overlay absent, pas un
     faux grillage.
  2. Préflight : si le plan connaît une taille de tuile, afficher N tuiles
     prévues + mémoire unifiée déjà calculée. Ce n’est pas un pic MLX.
  3. Aucune phrase 38K / 1,5 GP / 23 $.
- **Stop :** ne pas inventer un tuilage pour un moteur full-frame ; ne pas
  calibrer un pass/fail couture (déjà interdit sans humain).
- **Done :** après un SeedVR2 tuilé, un humain voit où chercher la couture
  sans ouvrir le ZIP. Simple inchangé si overlay replié.
- **Livré (16 sept. 2026) :** Lab relit `tile_*_boundaries_px` déjà dans
  `run.json` ; overlay des frontières sur le wipe et le crop 1:1 ; absent si
  plein cadre ou liste malformée. Préflight : N tuiles seulement si le plan
  impose une taille de tuile pixel (Lanczos : aucune). Pas un verdict de
  couture. Simple inchangé.
- **Hors lot :** changer l’algo de tuilage, MultiDiffusion, ControlNet.

#### HY-24 — Trop restaurer, lecture seule · Grok · S · P2

- **Dépendances :** OCR ×2 vs ×4 déjà mesuré ; Photo IA déjà refusé sur
  `document-text` ; HY-03 pour le vocabulaire. **Pas** de changement de
  géométrie du plan (ça serait A02 / Astra).
- **Travail :** en Lab, si les signaux existants disent « JPEG léger / ×2 /
  document encore lisible », afficher que le neural **peut empirer** la
  lecture. Lien vers audition. Aucun pré-downscale silencieux (recette
  Clarity). Aucun bouton qui réécrit `scale`.
- **Done :** un document ×2 n’incite plus à lancer Photo IA. Simple n’ajoute
  pas de downscale. Une option qui **change** la géométrie reste hors lot.
- **Livré (16 sept. 2026) :** Lab, lecture `over-restore-reading-v1` sur
  domaine document/illustration à ×2 ; JPEG nommé si l’extension l’est ;
  SeedVR2 reste disabled sur ces domaines. Simple inchangé. Pas de
  pré-downscale, pas de réécriture de `scale`.

#### HY-25 — Campagne ×2 puis ×2 vs ×4 · Grok scripts · L · P2 scientifique

- **Dépendances :** SeedVR2 expérimental déjà branché ; ROI HY-09
  (`a05-hybrid-rois-v1`). Hôte Mac MLX uniquement. Pas un nouveau moteur.
- **Problème :** Clarity enchaîne des ×2 et baisse le denoise. Nous n’avons
  pas mesuré SeedVR2 ×2→×2 contre un seul ×4 sur cils/texte.
- **Travail :** YAML de campagne + préenregistrement : mêmes cases, mêmes
  ROI, une seed déclarée par cellule, **pas** de best-of-n. Deux sessions :
  (a) ×4 direct ; (b) ×2 puis réinjecter le livrable en source ×2. Juges
  existants, axes séparés. Durées Mac **non** comparées à une RTX.
- **Done :** note `docs/` : `admis pour produit` n’est **pas** une issue
  possible ici. Issues possibles : `sans écart utile` | `×2→×2 pire` |
  `à revoir avec humain`. Pas de slider 8×/16× dans Simple.
- **Hors lot :** UI d’échelle continue, second palier automatique dans Photo IA.
- **Livré (16 sept. 2026) :** YAML
  [`campaigns/hy25-seedvr2-2x2-vs-4x-v1.yaml`](../campaigns/hy25-seedvr2-2x2-vs-4x-v1.yaml)
  + préenregistrement ; deux bras MLX q8, une seed chacun ; `campaign run`
  refuse le bras chaîné (un passage vers la référence ×4 serait un mensonge).
  Issues possibles : `sans écart utile` | `×2→×2 pire` | `à revoir avec humain`.
  `admis pour produit` n’en est pas une. Pas de slider Simple 8×/16×. Zéro
  inférence dans ce lot.

---

### HY-C — Stage 1 DiffBIR (restauration conservatrice)

#### HY-09 — Corpus cils + glyphes dans le bakeoff conservateur · Astra+Grok · L · P1 scientifique

- **Overlap :** **A05 / R13-13**. Ce lot **spécialise le corpus**, il n’ajoute
  pas de candidat.
- **Travail :** avant toute mesure CNN, figer des ROI :
  - portrait : œil/cils, raie/cheveux, peau plane (contrôle) ;
  - document : glyphe S6, ligne S6, mot réel FUNSD/XFUND, aplat logo.
- **Préenregistrement :** échelles, JPEG, exclusions, juges. Synthétique et
  réel séparés (SEAL / NTIRE).
- **Done :** le protocole A05 contient ces ROI. Pas de ranking publié ici.
- **Livré (16 sept. 2026) :** préenregistrement et catalogue
  `a05-hybrid-rois-v1` (`lashes`, `hair-part`, `skin-control`, `glyph-s6`,
  `line-s6`, `word-funsd`, `word-xfund`, `logo-flat`). ×2/×4 et synthétique/réel
  séparés. Aucun candidat ajouté, aucun ranking.

#### HY-10 — Un CNN ou un rejet · Astra · XL + matériel · P1

- **C’est A05 / R13-13.** Candidats déjà sur la table : Real-PLKSR, contrôle
  Real-ESRGAN. R4 a refusé Nomos : ne pas requalifier les vieux chiffres.
- **Juges extra (hybride) :** OCR ×2 et ×4 séparés ; glyphe S6 ; face_art ;
  redgrad. Une moyenne qui « améliore le look » n’admet pas Texte.
- **Done :** `admis` | `rejeté` | `preuves insuffisantes`. Un rejet ferme
  HY-C. HY-A reste valable sans CNN.
- **Livré (16 sept. 2026) :** décision **`preuves insuffisantes`**
  ([a05-conservative-decision.md](a05-conservative-decision.md)). Pas d’enveloppe
  CUDA/MPS, pas de contrôle Real-ESRGAN (licence unresolved, pas de fetch),
  PaddleOCR non prêt, cellules HY-09 non observées. R4 Nomos **non retenu**
  inchangé, chiffres non recopiés. HY-C n’est **pas** fermé par un rejet CNN.
  HY-A reste valable. A06 fermé.

---

### HY-D — PiSA, curseurs globaux (pas spatiaux)

#### HY-11 — Protocole `λpix` / `λsem` préenregistré · Astra · M · P1 scientifique

- **Dépendances :** worker PiSA existant ; licences/hashes checkpoint et
  SD 2.1 **enregistrés ou exception documentée** (trou A7). Pas de cache
  géré tant que `LICENSE` 404.
- **Grille proposée (à figer avant run) :**
  `(λpix, λsem) ∈ {(1,0.5), (1,1), (1,1.5), (0.8,1)}` — **4** points, pas un
  balayage.
- **Cas :** 2 ROI cils + 2 ROI texte, géométrie native ×4, seeds déclarées
  (une seed par point ; pas de best-of-n).
- **Juges :** LPIPS/DISTS, FaceNet, face_art, OCR Paddle+docTR, glyphe S6,
  redgrad, seams. Axes **non** moyennés.
- **Done :** YAML de campagne + `preregistration` datée. Zéro inférence dans
  ce lot.
- **Livré (16 sept. 2026) :** grille figée
  `(1,0.5), (1,1), (1,1.5), (0.8,1)` une seed chacun, ×4, CUDA plus tard
  ([hy11-pisa-lambda-grid.md](hy11-pisa-lambda-grid.md)). Exception A7
  documentée (`LICENSE` 404, hashes nuls, pas de cache géré). Zéro inférence.
  Pas de slider Simple. HY-12 reste `blocked_hardware`.

#### HY-12 — Exécution CUDA et bundles · Propriétaire + Grok scripts · L · `blocked_hardware`

- **Travail :** smoke PiSA déjà scripté, étendu à la grille HY-11. Evidence ZIP
  sans poids. Audit `bundle audit` + `bundle verify`.
- **Hôte :** RTX uniquement. Ne pas comparer les durées à SeedVR2 MLX.
- **Done :** un ZIP par point de grille, hashes, `lambda_*` dans `run.json`.

#### HY-13 — Décision · Astra + propriétaire · S

| Observation | Décision |
| --- | --- |
| `λsem` aide cils **et** dégrade glyphes/identité | curseurs **par domaine** en Lab seulement, jamais un preset unique |
| `λsem` n’aide aucun ROI cible | PiSA reste recherche, pas HY-H |
| coutures tuiles inacceptables | d’abord tiling, pas l’UI |
| licence/hash toujours bloqués | `research-external-only` inchangé |

- **Done :** note d’une page dans `docs/` + issue d’admission. Pas de slider
  Simple.

---

### HY-E — Juges assez durs

#### HY-14 — Durcir S6 glyphes (et ne pas le fermer trop tôt) · Grok · M · P1 scientifique

- **État :** S6 ouvert ; n=5 seeds SeedVR2 exploratoire, 0 ajout lointain sur
  mire. Insuffisant.
- **Travail :** plus de seeds **déclarées**, mires additionnelles (contrepoinçons
  8/0/6, chiffres FR), SeedVR2 **et** tout CNN admis en HY-10. Toujours pas de
  pass/fail produit.
- **Done :** tableau reproductible. `best-of-n` reste interdit.
- **Livré (16 sept. 2026) :** mires additionnelles 8/0/6 (cell 12 px) et
  chiffres FR 1/7 ; 11 seeds déclarées ; latin v1 inchangé. Tableau Lanczos ×2
  (zéros exploratoires). SeedVR2 non relancé. S6 **ouvert**. Aucun CNN HY-10.

#### HY-15 — ROI cils / cheveux dans le corpus portrait · Grok · M · P1 scientifique

- **Travail :** ne plus juger le portrait seulement par une boîte visage.
  Ajouter crops œil (cils), chevelure, peau. FaceNet reste un **proxy** ;
  S9 identité n’est pas fermé.
- **Done :** campagnes portrait rapportent ces ROI séparément. ADR 0001
  (document-first) inchangé tant que le propriétaire ne l’accepte pas.

---

### HY-F — Composite spatial (recherche uniquement)

#### HY-16 — Contrat de masque · Astra · L · `blocked_contract` jusqu’à HY-E utile

- **Problème :** coller SeedVR2 sur les cils et Lanczos ailleurs crée une
  couture (redgrad / seams). CodeFormer lui-même prévient que le fusion
  visage/fond abîme les cheveux.
- **Sémantique (Clarity inversé) :** le masque **protège** le Fidèle (texte,
  logo, glyphe). Il n’augmente pas l’invention. `invention_allowed` par région
  ne peut pas dépasser l’intention du run parent.
- **Travail :** schéma `hybrid-composite-v1` :
  - masque PNG (même géométrie que la cible), SHA-256, feather px ;
  - moteurs A (fidèle) et B (créatif), hashes de run parents ;
  - `invention_allowed` **par région** ;
  - interdit en intention `faithful` ;
  - confinement des chemins sous le run.
- **Hors contrat :** détection auto visage/texte, SAM, prompts, ControlNet
  Tile, denoise par région, GFPGAN.
- **Done :** schéma + fixtures valides/invalides. Grok n’implémente pas le
  mixeur avant cette remise.

#### HY-17 — Smoke composite Lanczos + SeedVR2 · Grok · L · après HY-16

- **Travail :** mixeur **offline** CLI, pas l’app Simple. Deux cas : masque
  œil, masque ligne de texte. Enregistrer seams du contour du masque.
- **Stop immédiat :** si le glyphe change de classe (lecture humaine ou OCR
  vs source) sur le masque texte.
- **Done :** bundles + note qualitative. Pas de bouton dans l’UI.

#### HY-18 — Aveugle composite vs moteur unique · Astra protocole / Grok paquet · M

- **Questions séparées :** fidélité, détail (cils), artefacts (couture),
  préférence globale — **pas** un score.
- **Done :** `evaluation create` sur sessions complètes. Si le composite ne
  gagne pas le détail **sans** perdre fidélité/artefacts, **HY-F rejeté**.
  On reste sur deux variantes (HY-A).

---

### HY-G — Même ROI, autres usines

#### HY-19 — Import Topaz Generative / Krea Enhance · A07 + G24 · L · `blocked_external_evidence`

- **Travail :** challenge commercial existant, **mêmes** crops cils/texte que
  HY-09. Réglages et versions figés. Krea : Strength/Resemblance enregistrés.
- **Done :** dossier aveugle sans answer key. Aucune phrase « on bat Magnific ».

---

### HY-H — Produit, seulement si une porte s’ouvre

#### HY-20 — Curseurs PiSA en Lab · Grok · M · après HY-13 positif

- **Travail :** Lab uniquement, `lambda_pix` / `lambda_sem` dans la recette
  hashée, domaines photo/portrait. Simple inchangé. Warnings PiSA (trop de
  λpix lisse, trop de λsem artefacte) en clair.
- **Done :** un run Lab rejouable avec les deux λ dans `run.json`.

#### HY-21 — Moteur par région · après A03 **et** HY-18 admis · XL

- **Ce n’est pas G11.** G11 = moteur par **image** après A03. Ici : moteur par
  **région**, contrat HY-16.
- **Si HY-18 rejeté :** lot **annulé**, pas reporté indéfiniment.
- **Done :** uniquement avec capacité exécutée, preuves, et UI qui montre le
  masque. Jamais un « Auto cils ».

#### HY-22 — Signaux G27, sans action · après A06 · M

- **Travail :** messages du type « haute fréquence / invention probable sur
  cette zone » + lien vers audition. L’utilisateur choisit. Abstention
  obligatoire si données absentes.
- **Done :** chaque phrase sort d’une API typée. Consultation ≠ inférence.

---

## 6. Correspondance avec les lots déjà nommés

| Hybride | Lot existant | Règle |
| --- | --- | --- |
| HY-03 | R13-08 | Un seul travail de libellés ; pas de sliders Magnific |
| HY-05 | G23 | Guide, pas un second guide concurrent |
| HY-07 | R13-14 | R13-14 porte le crop 1:1 |
| HY-09, HY-10 | A05, R13-13 | Corpus enrichi, pas un second bakeoff |
| HY-11…13 | worker PiSA, A7 hashes | Recherche CUDA |
| HY-14 | S6 | Extension, pas fermeture marketing |
| HY-16, HY-21 | A03, A06 | Contrats Astra d’abord ; masque = protéger le Fidèle |
| HY-19 | A07, G24 | Même challenge, ROI ciblés |
| HY-22 | G27 | Après A06 |
| HY-23 | seams déjà dans `run.json`, préflight mémoire | Overlay + N tuiles ; pas un nouveau tuileur |
| HY-24 | OCR ×2 vs ×4 déjà mesuré | Lecture seule ; géométrie = A02 |
| HY-25 | SeedVR2 expérimental, ROI HY-09 | Campagne, pas un contrôle 16× |

Les lots G00–G28 et A00–A09 **ne sont pas réordonnés**. HY-21 ne justifie pas
d’avancer A03.

---

## 7. Premier slice exécutable (sans attendre CUDA)

Dès que R13-06 n’est plus bloquant (audition utilisable) :

1. **HY-01** — intermédiaire fidèle dans le comparateur.  
2. **HY-03 / R13-08** — vocabulaire.  
3. **HY-02** — zone d’audition retenue.  
4. **HY-04** puis **HY-05**.

Ensuite seulement, **HY-23** (Lab, coutures) puis **HY-24** (lecture trop
restaurer). **HY-25** est une campagne, pas le slice UI.

C’est le seul slice qui améliore l’app **cette semaine** sans moteur, sans
licence, sans RTX. Il matérialise DiffBIR « stage 1 vs stage 2 » avec les
pixels déjà écrits. HY-I ne le remplace pas.

---

## 8. Hors périmètre (rappel)

- Flux, FluxSR, Kontext, Krea Enhance, MiniMax H3, ODTSR 20B en slot produit.
- GFPGAN / CodeFormer / DiffBIR comme enhance visage silencieux.
- Clarity Upscaler (SD 1.5 img2img + ControlNet Tile + UltraSharp), wrapping
  A1111 / ComfyUI, LoRA Civitai, poids Crystal / Flux, même hors ligne.
- STISR à prior OCR catégorique.
- Éditeur nodal, marketplace de modèles, cloud obligatoire.
- Best-of-n, score unique, « mieux que Topaz », slider 16× non mesuré.
- GitHub Actions, achat, mail, réseaux sociaux.

---

## 9. Definition of done du programme hybride

Le programme est **réussi** si :

1. Un utilisateur Photo IA compare **sans relancer** Fidèle cible et Créatif
   sur une zone cils ou texte (HY-A).
2. A05 a tranché un CNN (ou un rejet) avec ROI cils/glyphes (HY-C).
3. PiSA a une décision écrite, pas un slider magique (HY-D).
4. Un composite spatial est soit **rejeté** avec preuves, soit admis avec
   masque hashé et aveugle (HY-F).
5. Les coutures tuilées sont inspectables dans Lab sans revendiquer un
   gigapixel (HY-23). HY-25 n’a pas introduit d’échelle produit non mesurée.

Le programme n’est **pas** réussi si l’app « fait de plus beaux cils » sans
les points ci-dessus, ni si elle clone Magnific / Clarity.

---

## 10. Remise par lot

Même format que R13 :

```text
Lot : HY-xx
Source : branche, commit, diff initial
Comportement : avant → après
Fichiers
Preuves : commandes, tests, capture si UI
Limites
Contrats préservés
Suite réellement prête
```

Aucun lot HY n’entre dans `docs/roadmap-state.yaml` sans décision propriétaire
de les promouvoir. Ne pas éditer à la main le bloc généré de `STATUS.md`.
