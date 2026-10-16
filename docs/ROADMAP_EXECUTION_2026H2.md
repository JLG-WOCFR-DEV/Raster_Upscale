# Plan d'exécution H2 2026 — handoff agent (Grok 4.6 / Codex)

> **Historique depuis le 16 octobre 2026.** L'ordre des travaux est fixé uniquement
> par [ROADMAP.md](../ROADMAP.md).

> **Plan historique au 4 septembre 2026.** Les paquets R1–R18 restent utiles pour leur
> traçabilité scientifique et leurs runbooks, mais le prochain travail produit est ordonné par
> [`ROADMAP_AI_EFFORT_MACOS_LINUX.md`](ROADMAP_AI_EFFORT_MACOS_LINUX.md).

Rédigé le 13 août 2026. Ce document est le **delta d'exécution** issu de la revue critique de
[`ROADMAP_TERRA_LUNA.md`](ROADMAP_TERRA_LUNA.md) menée le même jour. Il ne remplace ni la roadmap
ni [`STATUS.md`](../STATUS.md) : il découpe les 90 prochains jours en paquets de travail
autoporteurs, exécutables par un agent (Grok 4.6, Codex ou équivalent) sans accès à la
conversation d'origine. Il n'amende la roadmap que là où la section 7 le déclare explicitement,
et chaque amendement reste une décision du propriétaire.

> **Décision propriétaire du 20 août 2026 :** les jobs GitHub et Dependabot sont retirés.
> Les mentions CI ci-dessous décrivent l’historique du plan ; le contrôle courant est
> `scripts/check-local.sh` sur le Mac principal, et la release est construite avec
> `scripts/release-local.sh`. Les preuves Windows/RTX restent exécutées localement sur la
> machine propriétaire.

Convention historique d'affectation : `architecte` correspondait au profil `Terra` et
`implémenteur` au profil `Luna`. Ce document conserve ces libellés pour la traçabilité des
paquets R1–R18. Les prochains goals utilisent exclusivement `LUNA` / `SOL` avec effort explicite
dans [`NEXT_GOAL_LUNA_SOL.md`](NEXT_GOAL_LUNA_SOL.md). L'effort de charge suit l'échelle :
`S` < 1 session ; `M` 1–2 ; `L` 3–5 ; `XL` > 5 ou dépendance matériel/humains.

---

## 0. Comment utiliser ce document

### 0.1 Ordre de lecture obligatoire avant tout paquet

1. `HANDOFF_GROK.md` — mission, ordre de vérité, interdits ;
2. `.grok/skills/upscale-lab-protocol/SKILL.md` — protocole condensé pour agents ;
3. `STATUS.md` — état réellement validé (ne pas re-déduire depuis le code) ;
4. `docs/ROADMAP_TERRA_LUNA.md` — items, gates G0–G4, listes « à rejeter / à différer » ;
5. `docs/architecture.md` — frontières core / adapters / workers / services ;
6. `docs/schema-versioning.md` — politique de migration avant toute modification de schéma ;
7. la ou les docs citées dans le paquet que vous exécutez.

### 0.2 Mise en route et validation locale

```bash
cd Raster_Upscale
python3.12 -m venv .venv && source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"

raster-upscale version
raster-upscale doctor --json
raster-upscale models validate
PYTHONPATH=src pytest -q
ruff check .
mypy                      # périmètre strict défini par pyproject.toml
```

Après toute modification, et avant de déclarer un paquet terminé :

```bash
PYTHONPATH=src pytest -q                        # zéro skip non déclaré (politique CI)
ruff check .
mypy
python scripts/export_json_schemas.py           # régénère schemas/*.json ; commit du diff
python scripts/generate_cli_reference.py        # docs/CLI_REFERENCE.md ; drift = échec CI
```

CI de référence : Python 3.11–3.13 × Linux/macOS/Windows, profil Ruff complet, plancher de
couverture 67 % (couverture actuelle ≈ 74 %), aucun skip inattendu toléré.

### 0.3 Définition de prêt (DoR) et de fini (DoD) communes

Un paquet est **prêt** quand ses dépendances (colonne « Dépend de ») sont fusionnées et que la
décision propriétaire éventuelle (section 7) est enregistrée. Un paquet est **fini** quand :

- les étapes détaillées sont réalisées et les commandes de 0.2 passent ;
- tout schéma modifié suit `docs/schema-versioning.md` (additif documenté ou nouvelle version +
  migration + fixtures golden + JSON Schema régénéré) ;
- `STATUS.md` décrit honnêtement ce qui a été exécuté et ce qui ne l'a pas été ;
- aucun claim n'excède son domaine de preuve (`exploratory` / `uncalibrated` par défaut) ;
- les runs échoués sont conservés, jamais supprimés.

### 0.4 Invariants non négociables (rappel condensé)

- ordre de vérité : qualité mesurée → sélection moteurs → portage matériel → garde-fous → UI ;
- aucun score qualité global par défaut ; un composite n'existe que dans un profil nommé ;
- aucune sélection silencieuse de moteur ou de contenu ; aucun `best-of-n` sans scorer validé ;
- licences code / poids / modèle de base / VAE / données **séparées**, jamais déduites ;
- `safetensors` préféré ; pickle uniquement via le worker quarantainé ; `trust_remote_code`
  interdit ; hash vérifié avant chargement ;
- écritures atomiques durables pour tout état canonique ; chemins confinés ;
- aucune télémétrie, aucun compte, aucun upload implicite ;
- **aucune dépense** : pas de GPU loué, pas de runner cloud payant, pas d'API payante ;
- ne jamais présenter un run fixture comme une preuve de qualité neurale.

---

## 1. Faits externes vérifiés (ne pas re-vérifier avant novembre 2026)

Vérifications faites le 13 août 2026 sur les sources primaires. Si vous exécutez ce plan après
novembre 2026, refaites la passe de veille (paquet R1) avant de vous appuyer sur ce tableau.

| Fait | Source | Conséquence pour ce plan |
| --- | --- | --- |
| NTIRE 2026 SR ×4 : track restauration (PSNR) + track perceptuel composite LPIPS/DISTS/CLIP-IQA/MANIQA/MUSIQ/NIQE | [arXiv 2604.14558](https://arxiv.org/abs/2604.14558) | R14 (profil nommé de comparabilité). |
| Adobe → Topaz Labs : accord définitif 25 juin 2026, clôture prévue H2 2026 | [news.adobe.com](https://news.adobe.com/news/2026/06/adobe-to-acquire-topaz-labs) | R17 (wedge documentaire). |
| VOSR : code + checkpoints 0.5B/1.4B one-step + benchmark ScreenSR publiés le 10 avril 2026 | [github.com/cswry/VOSR](https://github.com/cswry/VOSR) | R7 (admission S0 immédiatement possible). |
| PiSA-SR : README déclare Apache-2.0, fichier `LICENSE` absent (404) | [github.com/csslc/PiSA-SR](https://github.com/csslc/PiSA-SR) | R2 (action upstream). |
| ODTSR : CVPR 2026, Apache-2.0 (Xiaohongshu), base Qwen-Image 20B, fort sur le texte/STISR | [github.com/RedMediaTech/ODTSR](https://github.com/RedMediaTech/ODTSR) | R1 (watchlist). |
| Thera : arbitrary-scale anti-aliasé, TMLR 2025, Apache-2.0 | [github.com/prs-eth/thera](https://github.com/prs-eth/thera) | R1 (watchlist). |
| AuraSR / AuraSR-v2 : GAN 600M ×4, poids safetensors, CC-BY-SA-4.0 ; architecture supportée par Spandrel ≥ 0.4.2 | [github.com/fal-ai/aura-sr](https://github.com/fal-ai/aura-sr) | R8 (admission + slot conditionnel). |
| FluxSR : base FLUX.1-dev → non commerciale | [github.com/JianzeLi-114/FluxSR](https://github.com/JianzeLi-114/FluxSR) | R1 (exclusion explicite, même statut que SUPIR/HYPIR). |
| IQA-PyTorch : PolyForm Noncommercial 1.0.0 + NTU S-Lab | [github.com/chaofengc/IQA-PyTorch](https://github.com/chaofengc/IQA-PyTorch) | R14 (implémenter depuis les dépôts d'origine, jamais via pyiqa). |
| HYPIR : non commercial strict | [github.com/XPixelGroup/HYPIR](https://github.com/XPixelGroup/HYPIR) | Confirme l'exclusion existante. |
| mflux 0.18 expose `seedvr2-3b` **et** `seedvr2-7b` | [github.com/filipstrand/mflux](https://github.com/filipstrand/mflux) | R18 (smoke 7B q8 sur Mac). |
| DirectML en « sustained engineering » ; Windows ML (ONNX Runtime + EP constructeurs) est le chemin actif sur Windows 11 24H2+ | [onnxruntime.ai](https://onnxruntime.ai/docs/get-started/with-windows.html) | R17 (recadrage bakeoff M7). |
| Gain maps HDR ISO 21496-1:2025 publié (juillet 2025), adopté par Apple/Google/Adobe/Chromium ; émis par défaut par iPhone/Pixel | [iso.org](https://www.iso.org/standard/86775.html) | R3 (politique de livraison). |
| JPEG XL : Windows 11 depuis mars 2025, Chrome 145 derrière flag (février 2026), PDF Association nov. 2025 | [phoronix.com](https://www.phoronix.com/news/Chrome-145-Released) | R3 (différé post-1.0 explicite). |
| Runners GPU GitHub Actions (T4 16 Go, Linux/Windows) GA, plans Team/Enterprise | [github.blog](https://github.blog/changelog/2024-07-08-github-actions-gpu-hosted-runners-are-now-generally-available/) | R4 (option smoke CI, non obligatoire). |
| Spandrel actif : v0.4.2 (février 2026), architectures AuraSR/FDAT/DIS ajoutées en 2026 | [github.com/chaiNNer-org/spandrel](https://github.com/chaiNNer-org/spandrel/releases) | Confirme la frontière d'intégration et le pin `spandrel>=0.4.2,<0.5`. |

---

## 2. Vue d'ensemble des paquets

| ID | Paquet | Priorité | Profil | Effort | Dépend de | Semaines | Items roadmap liés |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R1 | Watchlist v2 datée + cadence trimestrielle | P0 | implémenteur | S | — | 1 | Watchlist, S12 |
| R2 | Dossier licence PiSA-SR (issue upstream) | P0 | implémenteur + humain | S | — | 1 | Watchlist PiSA, A7 |
| R17 | ADR wedge documentaire + recadrage M7 WinML | P0 | architecte | M | — | 1–2 | M7, S8, S9, 1.0 |
| R3 | Gain maps ISO 21496-1 : détection + politique explicite | P1 | architecte puis implémenteur | M | — | 1–3 | P3, J6 |
| R4 | Lane CUDA locale reproductible + replay S2 | P0 | architecte (qualif) + opérateur | L | R2 utile, non bloquant | 2–4 | S2, S3, M7, I9 |
| R18 | Smoke SeedVR2 7B q8 sur Mac (S1-bis) | P2 | implémenteur | S | — | 2–3 | S1, Watchlist |
| R7 | Admission S0 de VOSR (lecture seule) | P1 | implémenteur | M | — | 2–3 | S0, S12 |
| R5 | Calibration seams sur vrais outputs tiled | P1 | architecte | M | R4 | 3–5 | S3 |
| R16 | Split normatif/état de la roadmap + drift-check CI | P2 | implémenteur | M | — | 5–6 | I1 |
| R6 | Statut `literature-calibrated` + calibration MOS publics | P1 | architecte | L | — | 4–6 | M8, S4 |
| R8 | AuraSR : admission S0 + slot Spandrel conditionnel | P1 | architecte | L | R4 | 4–6 | S0, S2, Watchlist |
| R9 | Second OCR (docTR) isolé + manifeste évaluateur | P1 | implémenteur | L | — | 4–6 | S8, M8 |
| R14 | Profil `ntire-2026-perceptual` (recherche seulement) | P2 | implémenteur | L | R6 utile | 6–8 | M3, M8 |
| R15 | Benchmark « hallucination-charts v1 » publiable + CONTRIBUTING 30 min | P2 | implémenteur | M | — | 6–8 | S6 |
| R10 | S7 : distribution de dégradations v1 | P0 | architecte | XL | — | 5–10 | S7 |
| R11 | S8 : gate documentaire complet EN/FR ×2/×4 | P0 | architecte | L | R9, R10 partiel | 8–12 | S8 |
| R12 | Étude humaine bornée domaine document + Bradley-Terry | P1 | architecte | L | R11 en cours | 9–12 | S4 (marche 1) |
| R13 | Alpha UI Tauri **lecture seule** sur le journal de jobs | P1 | implémenteur (après spec) | XL | amendement §7.1 | spec 6, code 8–12 | U1–U6 (slice U0) |

Chemin critique : R4 → R5 → (R10 ∥ R6/R9) → R11 → R12. R13 est parallèle et ne bloque rien.

---

## 3. Paquets détaillés — lot immédiat (semaines 1 à 3)

### R1 — Watchlist v2 datée + cadence trimestrielle

- **Objectif.** La watchlist de `docs/ROADMAP_TERRA_LUNA.md` devient datée, porte une colonne
  licence, intègre les candidats apparus depuis le snapshot du 9 août et fixe une cadence de
  revue trimestrielle. La règle « la shortlist S12 est recalculée à l'ouverture du shootout »
  devient explicite.
- **Justification.** Le champ one-step tourne en ~3 mois ; VOSR était déjà public au moment du
  snapshot qui le classait « à surveiller plus tard » (section 1).
- **Fichiers.** `docs/ROADMAP_TERRA_LUNA.md` (tableau Watchlist + ligne S12) ;
  `docs/STATE_OF_THE_ART_2026.md` (nouvelle section « Addendum 13 août 2026 » plutôt que
  réécriture, pour préserver le snapshot).
- **Étapes.**
  1. Ajouter aux deux tableaux les colonnes `Licence (vérifiée le)` ;
  2. Ajouter les lignes : SeedVR2-7B (Apache-2.0 amont, voir R18), ODTSR (Apache-2.0, texte),
     Thera (Apache-2.0, arbitrary-scale, à relier à J9), AuraSR (CC-BY-SA-4.0, voir R8),
     TinySR / IFCSR (à auditer, veille), FluxSR (exclu : base FLUX.1-dev non commerciale) ;
  3. Mettre à jour la ligne VOSR : « code + poids publics depuis avril 2026 ; admission S0
     possible dès maintenant (R7) » ;
  4. Ajouter sous le tableau : « Cette watchlist est revue chaque trimestre (prochaine revue :
     novembre 2026). La shortlist S12 est recalculée à l'ouverture du shootout ; aucun candidat
     n'est grandfathered. » ;
  5. Aucune modification des décisions existantes (SUPIR/HYPIR/StableSR restent exclus).
- **DoD.** Tableaux mis à jour, addendum daté, aucun changement de politique non listé ici,
  liens vers les dépôts officiels présents.
- **Ne pas faire.** Ne pas installer, télécharger ni évaluer un moteur dans ce paquet ; ne pas
  supprimer d'entrée existante.

### R2 — Dossier licence PiSA-SR

- **Objectif.** Sortir PiSA-SR de l'attente passive : demander officiellement le fichier
  `LICENSE` manquant à l'upstream et consigner l'état exact dans le dépôt.
- **Contexte.** Le README de `csslc/PiSA-SR` déclare Apache-2.0 mais le lien `LICENSE` renvoie
  404. La roadmap classe PiSA « recherche externe seulement » tant que la licence n'est pas
  clarifiée — condition qui peut être levée par une simple issue.
- **Étapes.**
  1. Préparer le texte d'issue suivant (l'ouverture sur GitHub est une **action humaine** du
     propriétaire ; l'agent prépare et consigne) :

     ```text
     Title: LICENSE file referenced by the README returns 404

     The README states "This project is released under the Apache 2.0 license (LICENSE)"
     but the LICENSE file is missing from the repository, so the link 404s.

     Could you add the LICENSE file? We are evaluating PiSA-SR in a reproducible
     benchmark and our compliance review requires an explicit licence file.

     Two follow-up questions, if you can clarify:
     1. Does the released checkpoint (pisa_sr.pkl) carry the same licence as the code?
     2. Are there licence constraints inherited from SD 2.1 / RAM assets that you are
        aware of for benchmark use?

     Thanks for the great work.
     ```

  2. Consigner dans `docs/pisasr-setup.md` une section « État de la licence » : README
     Apache-2.0, fichier absent, issue ouverte le JJ/MM/AAAA (lien), assets SD 2.1 / RAM /
     checkpoint toujours à résoudre (A7) ;
  3. Mettre à jour la ligne watchlist PiSA (R1) avec la condition de réouverture précise :
     « fichier LICENSE publié + hashes checkpoint/SD2.1/RAM enregistrés ».
- **DoD.** Texte d'issue consigné, docs à jour, `STATUS.md` mentionne l'action en attente de
  réponse upstream. Aucun download ni bundle PiSA géré tant que la condition n'est pas levée.

### R17 — ADR wedge documentaire + recadrage M7 (Windows ML)

- **Objectif.** Acter deux décisions structurantes sous forme d'ADR courts et recadrer la
  matrice du bakeoff M7 sur la cible runtime actuelle de Microsoft.
- **Fichiers.** Nouveau répertoire `docs/adr/` ; `docs/backend-qualification.md` ;
  `src/raster_upscale/backends/*.yaml` (catalogue versionné `backend-catalog-v1`).
- **Étapes.**
  1. `docs/adr/0001-wedge-document-text-first.md` : la 1.0 vise en premier les domaines
     `document-text` + `archive` (preuves les plus fortes : OCR scale-gate FUNSD/XFUND EN/FR).
     Conséquences : S8 reste bloquant pour la 1.0 ; **S9 sort du chemin critique** (portraits
     opt-in `experimental`, gate inchangé pour tout claim portrait) ; la parité photo générale
     passe après. Statut : proposé → accepté par le propriétaire (à cocher).
  2. `docs/adr/0002-two-tier-engine-runtime.md` : les moteurs **produit** par défaut visent un
     runtime portable sans Python (ncnn ou ONNX Runtime, installeur cible < 500 Mo) ; les
     moteurs **recherche** restent en workers Python isolés installés à la demande. Le sidecar
     Tauri (U1) reste le contrôleur Python, mais n'embarque jamais PyTorch. Cette ADR ne
     sélectionne pas de runtime : elle fixe la forme de la solution, le bakeoff M7 reste
     fail-closed.
  3. Recadrage M7 : dans le catalogue backends et `docs/backend-qualification.md`, ajouter
     l'entrée Windows ML (ONNX Runtime + EP constructeurs, Windows 11 24H2+) avec statut
     `pending-hardware`, et annoter DirectML « sustained engineering — ne peut pas être retenu
     comme cible finale » (lien section 1). Les providers demandés/réels restent enregistrés
     comme aujourd'hui ; aucune promotion sans le protocole gelé existant.
  4. Mettre à jour la ligne M7 de la roadmap : la matrice Windows liste
     `WinML/EP constructeur`, `ncnn/Vulkan`, `ORT/CUDA`, `CPU` ; DirectML rétrogradé en
     « mesure de contrôle héritée ».
- **Tests.** Le catalogue backends recharge sans erreur (`raster-upscale models backends` et
  test existant du catalogue) ; schéma `backend-catalog-v1` inchangé ou étendu selon
  `docs/schema-versioning.md`.
- **DoD.** Deux ADR relus par le propriétaire, catalogue et docs cohérents, aucune sélection de
  runtime effectuée.

### R3 — Gain maps ISO 21496-1 : détection + politique explicite

- **Objectif.** La politique de livraison sait détecter une gain map HDR dans les sources JPEG,
  l'enregistre comme fait observé, applique une politique explicite `strip` (documentée) et
  avertit au préflight. La **préservation** reste hors périmètre (différée, comme le 16 bits).
- **Justification.** iPhone et Pixel émettent des gain maps par défaut ; aujourd'hui elles sont
  perdues sans trace, ce qui contredit le contrat « politique explicite par métadonnée » de
  `docs/delivery-metadata.md` (section 1 : ISO 21496-1:2025).
- **Fichiers.** `src/raster_upscale/batch/delivery.py` (faits source/sortie),
  `src/raster_upscale/batch/schema.py` (contrat `batch.json`),
  `src/raster_upscale/planning/preflight.py` (avertissement),
  `docs/delivery-metadata.md` (contrat), tests batch existants + nouveau
  `tests/test_delivery_gainmap.py`.
- **Spécification de détection (v1, JPEG uniquement).** Scanner les segments APP du flux JPEG
  source, sans décodage complet :
  - APP2 dont le payload commence par l'URN ISO 21496-1 (vérifier l'URN exact sur des
    échantillons Adobe/Apple avant d'écrire le parseur ; le consigner en constante nommée) ;
  - APP1 XMP contenant `hdrgm:Version` (schéma gain map Adobe/Ultra HDR) ;
  - APP2 `MPF\0` (Multi-Picture Format) signalant une image secondaire — enregistré comme
    `mpf-secondary-image`, qui **peut** être une gain map sans certitude.
  Résultat : `gain_map: { present: bool, markers: [iso-21496-1 | adobe-hdrgm | mpf-secondary-image], policy: "strip" }`.
  PNG/TIFF/WebP : hors périmètre v1 (pas de convention stable). HEIC : non décodé par le
  pipeline, hors périmètre.
- **Étapes.**
  1. Écrire le scanner de segments (pur Python, lecture bornée des marqueurs, aucun nouveau
     paquet) dans `src/raster_upscale/image/` ; tests unitaires sur des fixtures synthétiques
     construites en injectant les marqueurs dans un petit JPEG généré par Pillow ;
  2. Enregistrer le bloc `gain_map` dans les faits d'entrée et de livraison de `batch.json` en
     suivant `docs/schema-versioning.md` : si la politique additive l'autorise, champs
     optionnels dans la version courante (`user-batch-v4`) avec `null` pour l'historique ;
     sinon `user-batch-v5` + migration `legacy-partial` (même mécanique que v3 → v4) ;
  3. Préflight : si `present`, émettre un avertissement structuré « gain map HDR détectée ;
     politique actuelle : strip ; le rendu HDR ne sera pas préservé » (jamais un échec) ;
  4. `docs/delivery-metadata.md` : nouvelle ligne du contrat sûr (« Gain map HDR | supprimée,
     présence enregistrée | relecture : marqueurs absents du livrable ») + paragraphe sur la
     préservation différée ;
  5. Ajouter « JPEG XL lossless + recompression JPEG→JXL » à la liste « À différer après 1.0 »
     de la roadmap (une ligne, avec renvoi section 1).
- **DoD.** Fixtures avec et sans gain map testées sur les trois marqueurs ; `batch.json`
  enregistre le bloc ; JSON Schema régénéré ; migration/fixtures golden si version bumpée ;
  avertissement préflight testé ; docs à jour ; aucun changement du PNG canonique.
- **Ne pas faire.** Ne pas tenter de préserver ou re-synthétiser la gain map ; ne pas ajouter
  de dépendance (pas d'exiftool, pas de libultrahdr) ; ne pas étendre aux HEIC.

---

## 4. Paquets détaillés — déblocage matériel (semaines 2 à 5)

### R4 — Replay S2 sur le RTX 4080 local (jamais de GPU payant)

Décision propriétaire du 13 août 2026 : **aucun GPU loué, aucune dépense**.
RunPod / Lambda / Vast / runners GPU payants sont interdits. R4 attend le
RTX 4080 local et se joue **en dernier**, après le travail Mac/CPU.

**État au 15 août 2026 : partiel.** La portion Real-PLKSR est exécutée en BF16 : une
session full-frame (1/1) et une session tiled (2/2), deux bundles vérifiés localement et
une A/B full/tiled créée. PiSA, la vérification hors machine, les votes aveugles et les
mesures répétées S10 restent ouverts. Le smoke ne ferme donc ni S2, ni S3, ni S10.

- **Objectif.** Exécuter la tranche CUDA de S2 (Real-PLKSR full-frame + tiled, puis
  smoke PiSA-SR recherche) sur le RTX 4080 du propriétaire. Les timings S10 restent
  liés à ce matériel cible.
- **Références.** `HANDOFF_GROK.md` §8 et §10, `scripts/rtx/realplksr-smoke.ps1`,
  `scripts/pisasr/setup.sh`, `docs/pisasr-setup.md`, `docs/nvidia-export.md`,
  `docs/hardware-smokes.md`.
- **Machine.** Uniquement le RTX 4080 local. Aucun cloud, aucun paiement.
- **Étapes (quand le 4080 est disponible, en dernier).**
  1. Sur le PC 4080, cloner le dépôt au commit pinné ; `pip install -e ".[dev,spandrel,metrics]"` ;
  2. `raster-upscale doctor --json --require-cuda > doctor-rtx-4080.json` — CUDA visible ;
  3. `raster-upscale corpus generate-smoke --output corpus/smoke-v0.2` ;
  4. Installer le checkpoint géré `realplksr-nomos-webphoto-4x` (licence explicite + SHA-256) ;
  5. Exécuter `scripts/rtx/rtx-4080-day.ps1 -SkipPiSA` (full-frame + tiled) vers
     `benchmarks/rtx-4080/...` ;
  6. Vérifier HANDOFF §8 (un chargement, dimensions, alpha, frontières, seams) ;
  7. PiSA-SR recherche uniquement via `scripts/pisasr/setup.sh`, smoke balanced ;
     aucun asset géré, aucun bundle de poids ;
  8. `bundle audit` / `create` / `verify` ; ranger sous `evidence/rtx-4080/` ;
  9. Noter pilote NVIDIA et CUDA dans `docs/hardware-smokes.md`.
- **DoD.** Deux bundles Real-PLKSR + un bundle PiSA (ou diagnostic d'échec) vérifiés ;
  A/B full-frame vs tiled créée. Les timings ne deviennent des preuves S10 qu'après
  répétitions et protocole warm p50/p95 ; les valeurs du smoke sont seulement des mesures
  techniques sur ce matériel.
- **Ne pas faire.** Louer un GPU ; dépenser de l'argent ; nouveau moteur « tant qu'on y
  est » ; seuil de seams (R5).

### R5 — Calibration seams sur vrais outputs tiled

- **Objectif.** Utiliser les sorties tiled réelles de R4 pour calibrer le détecteur de coutures
  (aujourd'hui `uncalibrated`), en produisant un **rapport de calibration**, pas un badge.
- **Références.** `src/raster_upscale/metrics/seams.py`, `docs/diagnostics-0.4.md`,
  `docs/postprocess-guardrails.md`, registre `src/raster_upscale/metrics/builtin/registry-v1.yaml`.
- **Étapes.**
  1. Constituer un jeu étiqueté : sorties full-frame (négatifs) vs tiled (positifs potentiels)
     de R4, plus des mires synthétiques avec coutures injectées à offsets connus ;
  2. Balayer les métriques existantes (boundary excess, percentile, fraction suspecte,
     cohérence signée) et tracer leur séparation sur ce jeu ; inspection visuelle en aveugle
     des cas ambigus **avant** de regarder les labels (protocole notes dans le rapport) ;
  3. Publier `evaluations/seam-calibration-v1/` : distributions, point de fonctionnement
     proposé, faux positifs/négatifs, limites (un seul modèle, un seul GPU) ;
  4. Mettre à jour le manifeste de l'évaluateur seams (statut reste `exploratory`, mais le
     champ preuve de développement pointe le rapport) ; ne toucher au statut que via la
     mécanique M8.
- **DoD.** Rapport versionné + note dans `docs/postprocess-guardrails.md`. Aucun pass/fail
  activé dans le produit.

### R18 — Smoke SeedVR2 7B q8 sur Mac (S1-bis)

- **Objectif.** Mesurer le palier qualité/mémoire du SeedVR2 7B exposé par mflux 0.18, avec le
  worker persistant existant, en q8 d'abord.
- **Références.** `docs/mflux-setup.md`, `scripts/mflux/run-smoke.sh`,
  `scripts/mflux/record-provenance.py`, manifeste `mflux-seedvr2-3b` dans
  `src/raster_upscale/manifests/builtin/`.
- **Étapes.**
  1. Créer le manifeste `mflux-seedvr2-7b` par copie du 3B : mêmes contrats, mêmes politiques
     ICC/alpha, `quantize_bits=8` par défaut sur cette machine ; garde Apple Silicon inchangée ;
     pin `mflux==0.18.0` inchangé ;
  2. Étendre le worker MFLUX uniquement si le nom de modèle est paramétrable ; sinon paramètre
     de config — **aucune** duplication de worker ;
  3. Garde mémoire : Mac mini M4 24 Go ; lancer avec limite de cache MLX (équivalent
     `--mlx-cache-limit-gb 16`) ; critère d'abandon documenté : swap soutenu ou pic > 20 Go ;
  4. Sessions : les deux cas smoke du 3B (`clean-photo-01`, `technical-seams`) puis, si stable,
     la grille 11 cas ; `--output-root benchmarks/mflux-seedvr2-7b-q8/` ;
  5. Provenance : `scripts/mflux/record-provenance.py` → révision HF + SHA-256 des assets 7B ;
  6. Bundles + A/B aveugle 7B-q8 vs 3B-q8 sur cas communs (`evaluation create`) ;
  7. `STATUS.md` : tableau comparatif infer time / pic MLX / PSNR-LPIPS vs 3B et vs Lanczos.
- **DoD.** Session 7B q8 vérifiée + provenance + A/B créée, ou diagnostic d'échec mémoire
  reproductible consigné. Le 7B n'entre dans aucune recommandation (statut exploratory).

### R7 — Admission S0 de VOSR (lecture seule)

- **Objectif.** Produire le rapport d'admission S0 de VOSR sans rien installer dans le produit,
  puisque code et poids sont publics depuis avril 2026.
- **Références.** `docs/model-admission.md`,
  `schemas/model-admission-assessment-v1.schema.json`, exemple
  `docs/examples/lanczos-admission-v1.yaml`, `src/raster_upscale/models/admission.py`.
- **Étapes.**
  1. Rédiger `docs/examples/vosr-admission-v1.yaml` couvrant les dix catégories : besoin
     produit (case « perception écran/texte », à confronter au wedge R17), provenance code
     (dépôt, revision), assets (checkpoints 0.5B/1.4B multi-step et one-step sur
     ModelScope/HF ; **VAE SD2.1** et décodeur retrainé — lignée et licences séparées), données
     d'entraînement (LSDIR etc., telles que publiées), plateformes (CUDA ; pas de chemin MLX),
     budgets disque/VRAM estimés d'après le README, tiling (`--tile_size 512` documenté),
     déterminisme (seed unique à vérifier), risque d'hallucination (claim « fewer
     hallucinations » du papier = documentaire, pas mesuré), droits de distribution ;
  2. `raster-upscale models admission vosr --assessment ... --output admission-vosr.json`
     (créer un manifeste minimal `research-external` si la commande exige un manifeste
     existant — suivre le précédent du gate, sans l'ajouter au catalogue produit) ;
  3. Consigner l'issue attendue : `research-external-only` tant que les licences des poids ne
     sont pas explicites fichier par fichier ; lister les questions à poser à l'upstream le cas
     échéant.
- **DoD.** Rapport d'admission hashé commité (hors poids), watchlist mise à jour avec la
  conclusion, aucun download automatique introduit.

---

## 5. Paquets détaillés — science et évaluation (semaines 4 à 10)

### R6 — Statut `literature-calibrated` + calibration sur MOS publics

- **Objectif.** Créer une marche intermédiaire honnête entre `exploratory` et
  `human-calibrated` : un évaluateur dont la corrélation aux jugements humains **publics** est
  documentée sur des distorsions SR/GAN, dans un domaine déclaré. Cela ne remplace pas S4 ;
  cela dé-risque son dimensionnement.
- **Références.** `docs/evaluator-manifests.md`,
  `src/raster_upscale/metrics/builtin/evaluators-v1.yaml`,
  `schemas/evaluator-catalog-v1.schema.json`, `src/raster_upscale/contracts/migrations.py`,
  datasets : PIPAL (NTIRE IQA, MOS avec distorsions GAN-SR), QADS (SR-IQA), et le dataset
  « Bridging the Perception Gap » (CVPR 2026) si ses conditions le permettent.
- **Étapes.**
  1. Étendre l'énumération de statut du catalogue d'évaluateurs
     (`exploratory | literature-calibrated | human-calibrated | rejected`). Un élargissement
     d'enum casse les lecteurs stricts : suivre `docs/schema-versioning.md` (probable
     `evaluator-catalog-v2` + migration en mémoire + fixtures golden v1) ;
  2. Définir le gate du nouveau statut dans `docs/evaluator-manifests.md` : dataset public
     identifié (nom, version, hash de la liste de fichiers), domaine de distorsion déclaré,
     corrélations SRCC/KRCC/PLCC calculées par sous-ensemble de distorsions, script et résultats
     versionnés ; le statut ne confère **aucun** badge produit ;
  3. Écrire `scripts/metrics/calibrate_evaluators_public_mos.py` : entrée = répertoire dataset
     téléchargé par l'opérateur (les images ne sont **jamais** redistribuées ni commitées),
     sortie = `evaluations/evaluator-calibration-v1/report.json` + tableau Markdown ; métriques
     couvertes : PSNR, SSIM, LPIPS Alex, DISTS (mêmes implémentations pinnées que le lab) ;
  4. Exécuter sur PIPAL (sous-ensembles GAN/SR) et QADS si récupérable ; consigner les
     conditions d'accès des datasets dans le rapport ;
  5. Mettre à jour les manifestes LPIPS/DISTS/PSNR/SSIM vers `literature-calibrated` si et
     seulement si le gate est rempli ; PaddleOCR/FaceNet et les proxys restent `exploratory` ;
  6. Croiser avec la preuve interne existante (accord humain↔auto 97,5 % pour LPIPS/DISTS sur
     le package Mac, `scripts/metrics/correlate_human_auto.py`) — la citer comme preuve de
     développement, pas comme calibration.
- **DoD.** Nouveau statut documenté et migré proprement ; rapport de corrélations versionné ;
  statuts mis à jour ; `raster-upscale judge evaluators --json` reflète le tout ; aucun seuil
  pass/fail créé.
- **Ne pas faire.** Ne pas utiliser pyiqa (licence, section 1) ; ne pas commiter d'images de
  datasets ; ne pas présenter `literature-calibrated` comme une validation produit.

### R8 — AuraSR : admission S0 + slot Spandrel conditionnel

- **Objectif.** Évaluer AuraSR-v2 comme lane « GAN rapide perceptuel » entre Lanczos et la
  diffusion : admission S0 d'abord, slot géré ensuite **si** le rapport est éligible et que le
  propriétaire tranche, smoke qualité sur la lane louée enfin.
- **Contexte licence.** Code et poids CC-BY-SA-4.0 (section 1). L'usage et l'inférence sont
  permis, y compris commercialement ; le ShareAlike se déclenche sur la **redistribution** des
  poids ou dérivés. Le lab ne redistribue pas : cache géré, download à la demande, acceptation
  explicite — même mécanique que `realplksr-nomos-webphoto-4x` (CC-BY-4.0). L'attribution doit
  apparaître dans la fiche modèle et `docs/model-licensing.md`.
- **Étapes.**
  1. Assessment S0 (`docs/examples/aurasr-admission-v1.yaml`) : besoin produit = lane rapide
     perceptuelle mesurable face à Real-PLKSR (fidèle) — la case est réelle mais doit être
     confrontée au wedge R17 ; assets = safetensors F32 ~600M sur HF (`fal/AuraSR`,
     `fal/AuraSR-v2`), SHA-256 à enregistrer ; données d'entraînement partiellement documentées
     (le noter tel quel) ; tiling : AuraSR upscale par tuiles sans contexte — vérifier
     l'interaction avec le tiling contexte/cœur du lab ; déterminisme GAN one-pass (seed
     non applicable) ; hallucination : texture GAN à mesurer via mires S6 ;
  2. `raster-upscale models admission aurasr-v2 --assessment ...` ; issue attendue :
     `eligible-for-human-review` si la licence des poids est jugée suffisante ;
  3. **Après décision propriétaire uniquement** : manifeste
     `src/raster_upscale/manifests/builtin/aurasr-v2.yaml` calqué sur le slot Real-PLKSR
     (scale natif ×4, RGB→RGB, safetensors, SHA-256, licence CC-BY-SA-4.0 + attribution) ;
     vérifier que Spandrel 0.4.2 détecte l'architecture depuis le checkpoint (le pin actuel
     `spandrel>=0.4.2,<0.5` suffit) ; tests d'adapter sur CPU avec un checkpoint factice si le
     poids réel est trop lourd pour la CI ;
  4. Smoke qualité sur la lane R4 (mêmes cas que Real-PLKSR, sessions séparées, seam sentinel
     actif) ; bundles + A/B aveugle AuraSR vs Real-PLKSR vs Lanczos sur cas communs.
- **DoD.** Rapport S0 commité ; si slot créé : manifeste + tests + smoke + bundles vérifiés ;
  fiches licence à jour ; aucun claim de classement (descriptif seulement).

### R9 — Second OCR : docTR isolé + manifeste évaluateur

- **Objectif.** Donner à S8 son second moteur OCR exigé pour tout claim générique, avec la même
  discipline d'isolation et de provenance que PaddleOCR.
- **Choix.** `python-doctr[torch]` (Apache-2.0, Mindee). Tesseract reste l'alternative notée si
  docTR pose problème (binaire système = friction de packaging ; à documenter si retenu).
- **Références.** `scripts/ocr/setup.sh` et `scripts/ocr/probe.py` (motif à répliquer),
  `src/raster_upscale/metrics/ocr.py`, convention de clés suffixées langue
  (`ocr_cer_fr` / `ocr_cer_en`), `docs/ocr-paddle.md`,
  `scripts/metrics/annotation_ocr_rank_sessions.py`.
- **Étapes.**
  1. `scripts/ocr/setup-doctr.sh` : venv isolé `.venvs/doctr-ocr`, pins exacts (paquet,
     torch), variable `RASTER_UPSCALE_OCR2_PYTHON` ; probe `scripts/ocr/probe-doctr.py`
     (versions, modèles résolus, device) ;
  2. Fixer les modèles docTR par nom explicite (détection `db_resnet50`, reconnaissance
     `crnn_vgg16_bn` ou `parseq`) ; après premier download, enregistrer chemins, tailles et
     SHA-256 des poids dans le manifeste d'évaluateur (même exigence de pin que M8 impose à
     PaddleOCR) ;
  3. Métriques : clés `doctr_cer_*` / `doctr_wer_*` (suffixe langue conservé) ; implémentation
     dans `src/raster_upscale/metrics/` en réutilisant la normalisation de texte et le calcul
     CER/WER existants — un seul module de distance, deux moteurs ;
  4. Registre : nouvelles définitions dans
     `src/raster_upscale/metrics/builtin/registry-v1.yaml` (axe `task`, domaine
     `document-text`, statut `uncalibrated`) + manifeste évaluateur docTR dans
     `evaluators-v1.yaml` (ou v2 si R6 est passé) — un évaluateur par protocole, jamais deux ;
  5. Rankers : option `--engine paddle|doctr` sur
     `scripts/metrics/ocr_rank_sessions.py` / `annotation_ocr_rank_sessions.py`, défaut
     inchangé (`paddle`) ; sorties dans des répertoires distincts ;
  6. Exécution de contrôle sur les campagnes existantes (`scanned-forms-v1`,
     `scanned-forms-fr-v1`) et comparaison de sens : les deux OCR doivent reproduire le
     scale-gate (×2 Lanczos / ×4 SeedVR2) ou l'écart doit être investigué et documenté ;
  7. `docs/ocr-doctr.md` + mise à jour de la ligne S8 (« second OCR : docTR, pinné »).
- **DoD.** Venv reproductible, poids pinnés, clés enregistrées, rankers bi-moteurs, contrôle
  exécuté sur les corpus réels EN/FR, docs à jour. Aucun claim générique tant que S8 n'est pas
  complet — ce paquet fournit l'outillage, pas le claim.

### R10 — S7 : distribution de dégradations v1

- **Objectif.** Concevoir et versionner la distribution de dégradations représentative qui
  conditionne S8/S9 et toute généralisation : distribution synthétique paramétrée, strates,
  medoids, et un holdout « appareils/domaines non vus » gelé.
- **Références.** `src/raster_upscale/corpus/degradations.py` et `corpus/generate.py`
  (générateurs déterministes existants), `campaigns/degradation-matrix-v1.yaml` (matrice
  scale × JPEG actuelle, 36 cas), SEAL (ICLR 2024) et le principe « distribution versionnée +
  pire décile + test hors distribution » déjà actés dans la roadmap.
- **Étapes.**
  1. Spécifier `degradation-distribution-v1` (YAML versionné + schéma + JSON Schema exporté) :
     chaînes de dégradation composées (flou : gaussien/anisotrope ; bruit : gaussien/poisson ;
     compression : JPEG qualité 20–90, double compression ; rééchantillonnage :
     bicubic/bilinear/box ↓ puis éventuel ↑ ; ordre des étapes échantillonné), chaque paramètre
     avec sa loi et ses bornes, graine globale → génération **déterministe** (même seed = même
     corpus, hash de corpus stable) ;
  2. Stratification : axes scale × sévérité × famille de contenu ; sélection de medoids par
     strate pour garder un corpus exécutable (< ~120 cas pour la grille de développement) ;
  3. Séparation stricte : corpus synthétique de développement / corpus réels existants
     (FUNSD, XFUND) / **holdout gelé** (nouvelles sources réelles jamais utilisées pour régler
     quoi que ce soit — scans d'un autre scanner, photos d'un autre téléphone) ; le holdout est
     listé, hashé, et son usage est interdit hors test final (le noter dans le YAML) ;
  4. Générateur : étendre `corpus/degradations.py` ; CLI
     `raster-upscale corpus generate-degradation-distribution --spec ... --output ...` dans la
     sous-app corpus existante ; tests de déterminisme (double génération → hashes identiques) ;
  5. Rapports : le slicer de matrice existant (`scripts/metrics/matrix_slice_report.py`) doit
     accepter les nouvelles strates ; ajouter le pire décile par strate aux sorties de profil
     (mécanique M3 : résultats bruts conservés, IC bootstrap existants) ;
  6. Campagnes : `campaigns/degradation-distribution-v1.yaml` pour Lanczos + SeedVR2 q8 (Mac)
     et, quand la lane R4 est disponible, Real-PLKSR (+ AuraSR si R8 abouti).
- **DoD.** Spec + schéma + générateur déterministe testé + campagne exécutée sur au moins
  Lanczos et SeedVR2 q8 + rapport stratifié avec pire décile + holdout gelé documenté et non
  consommé.
- **Ne pas faire.** Ne pas régler la distribution pour flatter un moteur ; ne pas toucher au
  holdout ; ne pas fusionner les strates en un score unique.

### R14 — Profil `ntire-2026-perceptual` (recherche seulement)

- **Objectif.** Déclarer le composite perceptuel de NTIRE 2026 comme **profil nommé** du
  registre, pour situer les résultats du lab face à la littérature, sans jamais l'exposer comme
  score produit.
- **Formule publiée.** `(1 − LPIPS) + (1 − DISTS) + CLIPIQA + MANIQA + MUSIQ/100 + max(0, (10 − NIQE)/10)`
  (section 1, rapport NTIRE 2026).
- **Contraintes licences.** Interdiction d'utiliser pyiqa (PolyForm NC). Chaque métrique doit
  venir de son dépôt d'origine avec manifeste M8 : LPIPS (BSD, déjà pinné), DISTS (déjà pinné),
  CLIP-IQA (audit : CLIP OpenAI MIT + tête CLIP-IQA), MANIQA (audit du dépôt officiel), MUSIQ
  (implémentation officielle TF Apache-2.0 ou réimplémentation à parité vérifiée), NIQE
  (portage des paramètres officiels — vérifier la licence des fichiers de paramètres). Toute
  métrique dont la licence ou la parité n'est pas établie est **omise** et le profil déclare
  alors une variante partielle nommée (`ntire-2026-perceptual-partial`), jamais une
  approximation silencieuse.
- **Étapes.**
  1. Extra optionnel `iqa-research` dans `pyproject.toml` (hors installation par défaut,
     hors CI core ; job extra dédié acceptable) ;
  2. Implémentations + manifestes évaluateurs (statut `exploratory`, usage
     `research-non-distributable` si une licence l'impose — champ existant de licence par
     évaluateur) ;
  3. Profil dans `src/raster_upscale/metrics/builtin/registry-v1.yaml` : composite déclaré,
     poids sommant à 1 après normalisation documentée, composantes toujours conservées (règle
     M3) ; marquage explicite `research-only` ;
  4. Exécution sur les sessions Mac existantes (SeedVR2 q8 vs Lanczos) et ajout au scoreboard
     recherche uniquement.
- **DoD.** Profil chargeable, composantes conservées, licences auditées métrique par métrique,
  aucune exposition produit (ni CLI par défaut, ni recommandation).

### R15 — « hallucination-charts v1 » publiable + parcours CONTRIBUTING

- **Objectif.** Publier les mires S6 (glyphes sans police, traits H/V/diagonaux) comme
  benchmark versionné citable, et donner aux contributeurs un parcours « reproduire une preuve
  en 30 minutes ».
- **Références.** `src/raster_upscale/hallucination/` (chart, lines, evaluate, schema),
  `scripts/evaluate_glyph_hallucination.py`, `scripts/evaluate_line_hallucination.py`,
  `docs/glyph-hallucination.md`, `docs/line-hallucination.md`, schémas
  `schemas/glyph-hallucination-*.json`, `schemas/line-hallucination-*.json`.
- **Étapes.**
  1. `docs/benchmarks/hallucination-charts-v1.md` : définition des mires, des masques GT, des
     fractions mesurées (far-field addition, counter-fill, stroke deletion, corridor, beading,
     junction halo), du protocole multi-seeds et du format de sortie (renvoi aux JSON Schemas
     versionnés) ; section « comment citer » + limites (exploratory, non calibré
     humainement) ;
  2. Geler `hallucination-charts` comme identifiant versionné : toute modification de mire ou
     de métrique incrémente la version du schéma d'évaluation correspondant (règle déjà
     appliquée aux schémas v1/v2 existants) ;
  3. CONTRIBUTING : section « Reproduire une preuve en 30 minutes » — installation, génération
     du corpus smoke, run Lanczos, `bundle audit/create/verify`, exécution d'une mire glyphes,
     lecture du rapport ; chaque commande exacte, testée sur macOS et Linux ;
  4. Optionnel (décision propriétaire) : préparer l'export du benchmark en dépôt compagnon
     ultérieur ; ce paquet n'y oblige pas.
- **DoD.** Doc publiable, versionnage gelé, parcours CONTRIBUTING vérifié en suivant soi-même
  les commandes sur machine propre (ou venv neuf).

### R16 — Split normatif/état de la roadmap + drift-check CI

- **Objectif.** Rendre `docs/ROADMAP_TERRA_LUNA.md` purement normative (items, gates,
  décisions) et faire vivre l'état d'exécution dans un seul endroit vérifié par CI, pour
  supprimer la triple comptabilité ROADMAP / STATUS / IMPROVEMENTS.
- **Étapes.**
  1. Créer `roadmap-state.yaml` (racine ou `docs/`) : mapping `item → statut`
     (`done | partial | open | deferred`) + note courte + date ; source de vérité unique de
     l'état ;
  2. Écrire `scripts/generate_roadmap_state.py` sur le modèle de
     `scripts/generate_cli_reference.py` : génère un tableau d'état inséré entre marqueurs HTML
     (`<!-- roadmap-state:start/end -->`) dans `STATUS.md`, et vérifie que la section normative
     de la roadmap ne contient plus de prose d'état (le préambule actuel de ~80 lignes migre
     vers `STATUS.md`) ;
  3. Test + étape CI de drift (échec si le généré ne correspond pas au commité), même
     mécanique que la référence CLI ;
  4. Migration du contenu : déplacer la prose d'état du préambule de la roadmap vers
     `STATUS.md`, en conservant l'historique git comme trace.
- **DoD.** Roadmap normative, état généré et vérifié en CI, aucun statut contradictoire entre
  les trois documents au moment du merge.

---

## 6. Paquets détaillés — claims et produit visible (semaines 8 à 12)

### R11 — S8 : gate documentaire complet EN/FR ×2/×4

- **Objectif.** Compléter le gate documentaire : LR natif vs Lanczos vs SR comparés sur vérité
  terrain textuelle, EN et FR, ×2 et ×4, réel et synthétique, sévérités séparées, **deux** OCR
  (R9), plus une tâche champs/chiffres. C'est le gate bloquant du wedge R17 pour la 1.0.
- **Références.** Ligne S8 de la roadmap ; campagnes `scanned-forms-v1` (FUNSD, 24 cas) et
  `scanned-forms-fr-v1` (XFUND, 16 cas) déjà exécutées ; annotations GT déjà branchées
  (`annotation_ocr`, `RASTER_UPSCALE_ANNOTATIONS`) ; R10 pour les sévérités synthétiques.
- **Étapes.**
  1. Étendre les campagnes documentaires aux cellules manquantes : sévérités JPEG
     supplémentaires issues de R10, condition « LR natif sans upscale » (baseline absolue,
     à ajouter comme session dédiée si la CLI ne la produit pas déjà via `--restore-1x`) ;
  2. Tâche structurée : à partir des annotations FUNSD/XFUND (boîtes + texte GT), calculer un
     taux d'exactitude par champ (exact-match normalisé par boîte) et un CER chiffres-seuls
     (sous-ensemble numérique) — implémentation dans `src/raster_upscale/metrics/ocr.py` ou
     module voisin, clés registres dédiées (`field_exact_*`, `digit_cer_*`, axe `task`) ;
  3. Exécuter la grille complète avec les deux OCR (paddle + docTR) sur Lanczos, SeedVR2 q8 et,
     si R4/R8 sont passés, Real-PLKSR/AuraSR importés par bundles ;
  4. Rapport de gate `evaluations/document-gate-v1/` : résultats par strate
     (langue × scale × sévérité × réel/synthétique × OCR), pire décile, accords/désaccords
     entre OCR ; tout claim reste par strate — le rapport interdit lui-même l'agrégat global ;
  5. Mettre à jour `docs/engine-selection.md` avec les strates réellement mesurées.
- **DoD.** Grille exécutée, rapport stratifié bi-OCR versionné, claims possibles uniquement
  par strate, roadmap S8 cochée « tranche locale » avec ses limites explicites.

### R12 — Étude humaine bornée domaine document + Bradley-Terry

- **Objectif.** Première marche de S4, dimensionnée pour être réellement exécutée : étude
  humaine préenregistrée, **domaine document uniquement**, avec agrégation Bradley-Terry
  hiérarchique par axe — sans prétendre satisfaire S4 complet ni débloquer G4.
- **Références.** `docs/blind-evaluation.md`, outillage `evaluation create/validate/summarize`,
  votes existants (`evaluations/votes/*.json`), `scripts/metrics/correlate_human_auto.py`
  (schéma d'entrée), ligne S4 de la roadmap (exigences complètes, à ne pas diluer).
- **Étapes.**
  1. Préenregistrement : `docs/preregistrations/2026-XX-document-x2x4.md` — hypothèse
     principale (préférence lisibilité SeedVR2 q8 vs Lanczos à ×4 sur scans dégradés, à
     confirmer/écrire précisément), critère principal (une question, un axe), marge pratique,
     n cible issu d'un calcul de puissance alimenté par le pilote existant (1 évaluateur,
     ~95 % de préférence — utiliser un effet prudent nettement plus faible), règle d'arrêt,
     critères d'exclusion et contrôles d'attention ;
  2. Recrutement : 5–10 évaluateurs indépendants (le plancher S4 de 15 jugements/paire reste
     l'objectif final ; ici viser ≥ 5 jugements indépendants par paire sur un sous-ensemble de
     paires stratifié — c'est une étude bornée, pas le gate) ;
  3. Génération des packages aveugles par strate via `evaluation create` (ordre/side
     déterministes, answer key séparée — mécanique existante) ;
  4. `scripts/metrics/human_bt_model.py` : ajustement Bradley-Terry par question et par
     domaine (implémentation MM/logistique en numpy pur, pas de nouvelle dépendance),
     intervalles par bootstrap groupé évaluateur × item, égalités traitées explicitement ;
     sortie JSON + Markdown ; tests unitaires sur données synthétiques à vainqueur connu ;
  5. Rapport : forces BT par axe **séparées** (fidélité, détail, artefacts, préférence), aucune
     fusion ; comparaison avec les métriques auto (LPIPS/DISTS) sur les mêmes items ;
  6. Consigner ce que cette étude n'autorise pas : pas de claim commercial (S11), pas de
     satisfaction de S4, pas de G4.
- **DoD.** Préenregistrement commité avant collecte ; votes collectés et archivés ; script BT
  testé ; rapport par axe ; limites explicites dans `STATUS.md`.

### R13 — Alpha UI Tauri lecture seule sur le journal de jobs (slice U0)

- **Objectif.** Premier produit visible sans toucher aux claims : une app Tauri 2 qui **lit**
  les preuves existantes — sessions, runs, batchs, journaux de jobs, workspaces de
  comparaison — et n'exécute rien. Amendement propriétaire requis (section 7.1).
- **Références.** `.grok/skills/base-ui-stylex/SKILL.md` (stack UI déjà choisie : Tauri 2 +
  React + Vite + Base UI + StyleX, esthétique sobre, pas de dégradés), `HANDOFF_GROK.md` §14,
  schémas versionnés : `schemas/job-journal-v1.schema.json`, `schemas/run-record-v5.schema.json`,
  `schemas/benchmark-session-v5.schema.json`, `schemas/user-batch-v4.schema.json`,
  `schemas/comparison-workspace-v2.schema.json`, `schemas/machine-result-v1.schema.json`.
- **Périmètre (strict).**
  - Inclus : sélection d'un dossier racine (benchmarks/, batch-runs/, evaluations/) via dialog
    système ; liste des sessions/batchs avec statut du journal de jobs ; détail d'un run
    (métriques enregistrées + artefacts image + postprocess.json présentés par catégorie sans
    verdict) ; ouverture du workspace de comparaison HTML existant dans une webview ; badge
    `experimental` permanent ; tout hors-ligne.
  - Exclus (phase 2, après décision) : lancer/annuler/reprendre un job, gestionnaire de
    modèles, recommandations, presets, tout score composite, toute écriture disque autre que
    les préférences UI.
- **Étapes.**
  1. Spec courte `docs/ui-alpha-readonly.md` (écrans : Sessions, Session, Compare, Jobs) —
     validée par le propriétaire avant le code ;
  2. Scaffold `app/` : Tauri 2 + React + Vite + Base UI + StyleX ; oxlint/oxfmt comme prévu par
     les conventions du dépôt ; capacités Tauri minimales (fs read-only sur les racines
     choisies, pas de réseau — vérifier l'allowlist de capacités) ;
  3. Générer les types TypeScript **depuis les JSON Schemas commités** (ex.
     `json-schema-to-typescript` en devDependency) ; la lecture tolère les versions inférieures
     documentées via les règles de migration, et **refuse** proprement les versions futures
     inconnues (même politique que les lecteurs Python) ;
  4. Lecture seule effective : aucun appel au CLI Python dans cette slice ; les répertoires
     sont parsés directement ; les images sont affichées depuis leurs chemins confinés ;
  5. E2E minimal : fixture de session committée (petite, sans poids) + test Playwright ou
     WebDriver Tauri qui ouvre la fixture et vérifie l'affichage des métriques ;
  6. Build signé non requis à ce stade ; `npm run tauri build` doit passer sur macOS ;
     documenter la commande dans le README de `app/`.
- **DoD.** App lisant les preuves réelles du dépôt local, zéro mutation, zéro réseau, badge
  expérimental, spec approuvée, E2E vert, README honnête (« viewer expérimental, aucune
  recommandation »).
- **Ne pas faire.** Ne pas parser la sortie texte humaine du CLI ; ne pas dupliquer une logique
  métier Python en TypeScript (lecture de schémas uniquement) ; ne pas préjuger du pont U1
  (sidecar) — cette slice n'en a pas besoin.

---

## 7. Amendements à la roadmap (décisions propriétaire à enregistrer)

Chaque amendement doit être reporté dans `docs/ROADMAP_TERRA_LUNA.md` (une ligne chacun) une
fois accepté. Sans acceptation, les paquets concernés restent bloqués.

1. **§7.1 — Alpha UI lecture seule avant G4 (paquet R13).** **Accepté le 20 août 2026.**
   La règle « le shell produit ne doit
   pas devenir la priorité d'implémentation avant G4 » est amendée : une slice U0 strictement
   lecture seule, sans recommandation ni claim, étiquetée expérimentale, est autorisée. G4
   continue de bloquer les claims, presets recommandés, recommandations moteur et la 1.0.
2. **§7.2 — CUDA uniquement local, jamais payant (paquet R4).** **Rejeté / remplacé**
   le 13 août 2026 : pas de GPU loué, pas de dépense. S2/S3 CUDA se jouent sur le
   RTX 4080 local, en dernier. Les sessions s'appellent `benchmarks/rtx-4080/…`.
3. **§7.3 — Statut d'évaluateur `literature-calibrated` (paquet R6).** Insertion d'un statut
   intermédiaire entre `exploratory` et `human-calibrated`, avec gate documenté. Il n'autorise
   aucun badge produit.
4. **§7.4 — Wedge 1.0 documentaire (paquet R17 / ADR-0001).** S8 bloquant pour la 1.0 ; S9 hors
   chemin critique (opt-in expérimental) ; parité photo générale après.
5. **§7.5 — Architecture moteurs deux étages (paquet R17 / ADR-0002).** Moteurs produit sur
   runtime portable sans Python ; moteurs recherche en workers Python isolés à la demande.

---

## 8. Jalons et critères de sortie du plan

| Jalon | Semaine cible | Critère vérifiable |
| --- | --- | --- |
| J1 — Hygiène | fin S1 | R1, R2, R17 mergés ; décision propriétaire sur §7.1–§7.5 enregistrée. |
| J2 — CUDA débloqué | fin S4 | **Partiel :** Real-PLKSR full/tiled vérifiés localement et R18 exécuté ; PiSA (ou diagnostic) et vérification hors machine restent ouverts. |
| J3 — Outillage science | fin S6 | R6 (statuts migrés + rapport MOS), R9 (docTR pinné), R16 (drift-check) verts. |
| J4 — Distribution v1 | fin S10 | R10 : corpus déterministe + campagne Lanczos/SeedVR2 + rapport pire décile ; holdout gelé intact. |
| J5 — Gate documentaire | fin S12 | R11 : rapport bi-OCR stratifié ; R12 : étude humaine bornée préenregistrée exécutée ou en collecte. |
| J6 — Produit visible | fin S12 | R13 : viewer lecture seule E2E vert sur fixtures + preuves réelles. |

Le plan est réussi si J1–J5 sont atteints, même si J6 glisse : le chemin scientifique prime.
Tout jalon manqué se documente dans `STATUS.md` avec sa cause (matériel, upstream, décision),
jamais en silence.

---

## 9. Prompt de reprise (à coller tel quel dans Grok 4.6 ou Codex)

```text
Tu reprends Raster_Upscale (alias Upscale Lab), un laboratoire local reproductible de
super-résolution d'images, CLI Python (Typer), Apache-2.0, sans GUI produit.

Lis dans cet ordre : HANDOFF_GROK.md, .grok/skills/upscale-lab-protocol/SKILL.md, STATUS.md,
docs/ROADMAP_TERRA_LUNA.md, docs/schema-versioning.md, puis docs/ROADMAP_EXECUTION_2026H2.md
qui est ton plan d'exécution. Exécute les paquets R1 → R18 dans l'ordre des semaines de la
section 2, en respectant les dépendances et les décisions propriétaire de la section 7 (si une
décision n'est pas enregistrée, demande-la et passe au paquet suivant non bloqué).

Règles dures, sans exception :
- pas de score qualité global, pas de sélection silencieuse de moteur, pas de best-of-n ;
- licences code / poids / base / VAE / données séparées ; safetensors préféré ; pickle
  uniquement via le worker quarantainé ; trust_remote_code interdit ;
- tout schéma modifié suit docs/schema-versioning.md (additif documenté ou nouvelle version +
  migration + fixtures golden + schemas/*.json régénérés) ;
- chaque paquet fini = pytest sans skip inattendu + ruff + mypy strict + STATUS.md mis à jour
  honnêtement ; les runs échoués sont conservés ;
- ne revendique jamais un résultat que les bundles vérifiés ne prouvent pas ; marque
  exploratory/uncalibrated par défaut ; les timings sur GPU loué ne sont pas des preuves S10.

Avant toute modification : pip install -e ".[dev]" ; raster-upscale doctor --json ;
PYTHONPATH=src pytest -q. À la fin de chaque paquet, applique la Définition de done du
document et coche le jalon correspondant de la section 8.
```

---

## 10. Traçabilité

| Paquet | Critique d'origine (revue du 13 août) | Items roadmap |
| --- | --- | --- |
| R1, R2 | Watchlist figée ; licence PiSA en attente passive | Watchlist, S12, A7 |
| R3 | Angle mort gain maps / JXL | P3, J6 |
| R4, R5, R18 | « pending-hardware » sans plan de déblocage | S1, S2, S3, M7 |
| R6, R12 | S4 surdimensionnée pour un mainteneur seul | M8, S4 |
| R7, R8 | Candidats publics non audités | S0, S2, S12 |
| R9, R11 | Second OCR non nommé ; gate documentaire incomplet | S8, M8 |
| R10 | Chemin critique scientifique à l'arrêt | S7 |
| R13 | Produit otage du gate scientifique | U1–U6 |
| R14 | Comparabilité littérature absente | M3, M8 |
| R15 | Aucun item communauté/adoption | S6 |
| R16 | Roadmap mélange plan et état | I1 |
| R17 | Wedge produit non tranché ; bakeoff M7 sur cible en fin de vie | M7, S8, S9, 1.0 |
