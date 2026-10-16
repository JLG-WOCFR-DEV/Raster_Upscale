# Comparatif marché · où se situe Upscale Lab

**Lecture honnête (protocole lab)** : nous n’avons **pas** encore fait tourner Topaz, Magnific, Adobe, etc. sur le **même corpus** que SeedVR2/Lanczos.  
Ce document compare donc :

1. **Ce que le marché revendique / offre** (produit, UX, prix, positionnement public)  
2. **Ce que Upscale Lab a mesuré** (SeedVR2 q8, Lanczos, axes multi-juges)  
3. **Ce qu’il faudrait mesurer** avant toute phrase du type « mieux que Topaz »

> Ne jamais écrire « meilleur que Topaz » sans protocole nommé, corpus verrouillé, et préférence humaine stable.

---

## 1. État du marché au 9 août 2026

La veille sourcée sur les moteurs, projets open source, runtimes et produits commerciaux est
maintenue dans [`STATE_OF_THE_ART_2026.md`](STATE_OF_THE_ART_2026.md). Elle remplace les
anciens classements issus de blogs : une liste de fonctionnalités officielles ne permet pas
de classer la qualité.

Le socle produit commun vérifié est : intention, batch, comparaison et livraison. Topaz,
Adobe, ON1, Magnific/Freepik, Let's Enhance et Claid servent de références de workflow ;
Upscayl, chaiNNer, ComfyUI, OpenModelDB, Spandrel, ncnn et ONNX Runtime servent de références
open source ou d'infrastructure. Aucun n'est déclaré meilleur sans replay sur le corpus du
lab. Adobe a par ailleurs annoncé en juin 2026 un accord pour acquérir Topaz Labs : les offres
restent distinguées tant que l'opération n'est pas confirmée comme clôturée.

---

## 2. Upscale Lab a maintenant un premier parcours produit macOS

| | **Apps type Topaz** | **Upscale Lab (0.5 + preuves Mac)** |
|--|---------------------|-------------------------------------|
| Objectif | Produit utilisateur final | **Alpha locale pratique** adossée au laboratoire de mesure |
| UX | GUI, presets, batch pro | Tauri macOS : drop, profils explicites, 2×/4×, destination, avant/après, comparaison durable de 2–4 variantes avec axes Lab séparés, file d’attente reprenable avec vignettes/projection et preuves |
| Moteurs | Propriétaires | Isolés : SeedVR2 (MLX), Lanczos, Real-PLKSR/PiSA (à mesurer CUDA) |
| Preuves | Marketing + tests informels | Sessions, evidence ZIP, OCR, LPIPS, redgrad, face, blind A/B |
| Licence | Commerciale | Lab open ; poids tiers (SeedVR2, FUNSD, XFUND) avec contraintes |
| Offline | Souvent oui (Topaz) | Oui (local only) |

**Positionnement correct** :

> Upscale Lab construit d’abord la **vérité mesurable** (fidélité vs détail plaisant vs artefacts), puis choisit les moteurs.  
> Topaz vend le **résultat plaisant** tout de suite.

---

## 3. Où on se situe **sur ce qu’on a mesuré** (Mac M4)

Moteurs validés localement : **SeedVR2 3B q8** vs **Lanczos**.  
Corpus : smoke, matrice scale×JPEG, FUNSD (scans EN), XFUND (formulaires FR).

| Axe | SeedVR2 q8 | Lanczos | Interprétation vs « apps pro » |
|-----|------------|---------|--------------------------------|
| Look / LPIPS | **Gagne** quasi systématiquement | Perd | Se rapproche du créneau « neural detail » (Topaz-like), **sans** prouver qu’on bat Topaz |
| OCR docs **×4** + JPEG dur | **Gagne** (synthétique + FUNSD + XFUND FR) | Perd | Point fort lab : texte **très** abîmé |
| OCR docs **×2** (dégât léger) | Perd souvent | **Gagne** | Le lab détecte qu'une reconstruction plus forte n'est pas toujours utile |
| Cycle LR / anti-hallucination | Perd | **Gagne** | Quantifie une divergence avec la source ; ce n'est pas seul une vérité d'hallucination |
| Faces (proxy) | **Gagne** | Oversmooth | Signal exploratoire, pas encore un claim de conservation d'identité |
| Vitesse (Mac) | ~47 s/case FUNSD · ~177 s XFUND FR | ~0.4–1.2 s | Aucune extrapolation vers une app commerciale ou un autre matériel sans mesure |
| Human (1 rater, expanded) | ~**95 %** préférence vs Lanczos | ~5 % | Indique un gap net **neural vs classique**, pas vs Topaz |

### Synthèse

Une carte plaçant Topaz ou Magnific sur les axes du lab à partir de leurs pages produit
serait une fausse mesure. Le seul segment positionnable ici est SeedVR2 q8 ↔ Lanczos sur le
protocole Mac existant.

- **Vs Lanczos** : SeedVR2 q8 est clairement « dans la famille neural / plaisant » (comme les apps IA).  
- **Vs Topaz / Magnific** : **non classé** en qualité jusqu’à import A/B sur le **même** corpus.

---

## 4. Forces / faiblesses relatives (qualitatif)

### Ce que le lab a **déjà** de mieux que les apps boîte noire

| Capacité | Lab | Apps pro typiques |
|----------|-----|-------------------|
| Multi-juges (LPIPS, OCR EN/FR, redgrad, face, scoreboard) | Oui, reproductible | Rarement exposés |
| Séparation des questions (fidélité / détail / artefacts) | Oui (blind A/B) | Souvent un slider « enhance » |
| Preuve portable (evidence ZIP + hash) | Oui | Non |
| Détection « OCR ×2 = ne pas over-enhance » | Oui, mesurée | Souvent non documentée |
| Moteurs isolés + provenance | Oui | N/A |

### Ce que les apps pro ont **encore** de mieux (produit)

| Capacité | Topaz / Adobe / Magnific | Lab aujourd’hui |
|----------|--------------------------|-----------------|
| GUI polished, presets, batch UX | Oui | Non (protocol gate) |
| Denoise + sharpen + upscale unifiés | Oui (surtout Topaz) | Partiel (moteur par moteur) |
| RAW / color managed pro | Oui (Adobe/Topaz) | Limité (RGB encodé) |
| Vitesse sur RTX desktop | Très optimisé | Smoke Real-PLKSR RTX mesuré séparément ; aucun ratio contre MLX Mac ni Pareto commun |
| Support commercial, store | Oui | Projet lab |
| « Un clic pour un beau résultat » | Oui | Non — c’est volontaire |

---

## 5. Matrice de positionnement (stratégie)

| Segment | Leader marché | Upscale Lab aujourd’hui | Comment y jouer |
|---------|---------------|-------------------------|-----------------|
| Photo pro desktop | Topaz Photo AI | SeedVR2 q8 mesuré **vs Lanczos** seulement | Après pack NVIDIA : Real-PLKSR + **import Topaz** sur corpus lab |
| Créatif / invention | Magnific (Clarity = Magnific ouvert) | Seed invente du détail (redgrad le montre) | Ne pas viser ce créneau ; craft local = HY-I, pas le prior SD. HY-25 fige ×2→×2 vs ×4, sans slider 16×. |
| Gratuit local | Upscayl | Lab + moteurs open / Apache seeds | Lab = **mesure** Upscayl/Topaz, pas les remplacer demain |
| Docs / OCR | Peu d’apps excellentes + transparentes | **Force différenciante** (×2 vs ×4, EN+FR) | Produit futur : preset « document mild / harsh » |
| Fidélité source | Lanczos / Adobe prudent | Lanczos + redgrad judge | Mode « legal / archive » |

**Différenciation crédible** (sans mentir) :

1. **Parcours macOS local** adossé à un laboratoire multi-axes.
2. **Documents scannés** (OCR scale-gated) mieux instrumentés que Topaz.  
3. **Export NVIDIA** pour comparer les mêmes cases sur CUDA.  
4. Chemin vers **import-result** des sorties Topaz/Adobe dans le **même** protocole.

---

## 6. Comment obtenir un vrai classement « vs Topaz » (protocole)

Pour une prochaine tranche locale PC RTX ou un import Topaz sur Mac :

### Option A — Import des sorties (recommandé)

Voir le guide détaillé : **`docs/commercial-comparison.md`**.

```bash
# 1) Pack d'inputs lab pour Topaz
raster-upscale export commercial-challenge --overwrite

# 2) Dans Topaz: upscale chaque inputs/*.png → outputs/{case_id}.png

# 3) Importer tout le dossier comme une session
raster-upscale import-session \
  --corpus exports/commercial-challenge/protocol/corpus.json \
  --results exports/commercial-challenge/outputs \
  --label "Topaz Photo AI · Standard" \
  --application "Topaz Photo AI" \
  --application-version "…"

# 4) Juger vs Seed + Lanczos
raster-upscale judge run --session TOPAZ --session SEED --session LANCZOS \
  --lpips --ocr --redgradation --output evaluations/commercial-vs-lab
```

### Option B — Pack NVIDIA d’abord

```bash
raster-upscale export nvidia
# sur RTX: RUN_ME.ps1 → Real-PLKSR evidence
# puis A/B Real-PLKSR ↔ SeedVR2 sur cases communes
```

### Option C — Blind humain

Même package que `evaluations/seedvr2-expanded-q8-vs-lanczos/`, avec une jambe Topaz.

**Critères de « done » pour une claim publique** :

- [ ] Même corpus id + hash  
- [ ] Mêmes case ids et géométrie  
- [ ] Paramètres Topaz / Seed / Lanczos enregistrés  
- [ ] LPIPS + OCR + redgrad + (option) face  
- [ ] ≥ 3 raters humains ou intervalle de confiance documenté  
- [ ] Evidence ZIP vérifiés  

---

## 7. Verdict provisoire (2026-08)

| Question | Réponse lab |
|----------|-------------|
| On bat Lanczos en look / faces / OCR dur ? | **Oui**, mesuré (SeedVR2 q8). |
| On bat Topaz Photo AI ? | **Inconnu** — pas encore dans le protocole. |
| On bat Magnific en « wow » créatif ? | Probablement **non** / non pertinent (pas le même objectif). |
| On est meilleurs que le marché en **mesure et docs/OCR** ? | **Oui en méthode** ; pas encore en produit. |
| Où se situer honnêtement ? | **Lab de sélection de moteurs** avec un neural Mac compétent (SeedVR2 q8) et une boussole multi-axes ; **pas** un challenger Topaz jusqu’à A/B mesuré. |

---

## 8. Prochaine action recommandée (avant ou après le PC NVIDIA)

1. **Sur RTX** : pack `export nvidia` → Real-PLKSR evidence.  
2. **En parallèle** : 8 cases lab (4 photo + 4 text) → upscale **Topaz** → `import-result` → scoreboard.  
3. Mettre à jour ce doc avec un tableau **mesuré** Seed / Lanczos / Real-PLKSR / Topaz.

Commandes utiles :

```bash
raster-upscale export nvidia
# docs
open docs/competitive-landscape.md
open docs/engine-selection.md
```
