# Comparatif marché · où se situe Upscale Lab

**Lecture honnête (protocole lab)** : nous n’avons **pas** encore fait tourner Topaz, Magnific, Adobe, etc. sur le **même corpus** que SeedVR2/Lanczos.  
Ce document compare donc :

1. **Ce que le marché revendique / offre** (produit, UX, prix, positionnement public)  
2. **Ce que Upscale Lab a mesuré** (SeedVR2 q8, Lanczos, axes multi-juges)  
3. **Ce qu’il faudrait mesurer** avant toute phrase du type « mieux que Topaz »

> Ne jamais écrire « meilleur que Topaz » sans protocole nommé, corpus verrouillé, et préférence humaine stable.

---

## 1. Carte des « meilleures apps du genre » (2025–2026)

Sources : guides produits / blogs spécialisés (LetsEnhance, comparatifs pro, communauté photo).  
Ce sont des **positions de marché**, pas des scores lab.

| Produit | Type | Forces typiques (marché) | Limites typiques |
|---------|------|--------------------------|------------------|
| **Topaz Photo AI / Gigapixel** | Desktop local (Win/Mac), payant | Référence pro photo ; RAW ; denoise + upscale ; GPU NVIDIA ; workflow Lightroom/PS | Cher ; boîte noire ; peu d’audit de fidélité/OCR ; « détail plaisant » ≠ cycle LR |
| **Adobe Super Resolution** (Camera Raw / Lightroom) | Intégré Adobe | Simple, dans le flux photo ; correct pour ×2 | Moins agressif / moins « wow » que Topaz Magnific ; écosystème Adobe |
| **Magnific AI** | Cloud / creative | Très fort sur **invention** de détail (IA art, créa) | Peut halluciner fort ; moins « fidélité source » ; cloud / abonnement |
| **ON1 Resize AI** | Desktop | Print large format, photographes | Moins cité que Topaz comme référence pure upscale |
| **Upscayl** | Local gratuit (open models) | Gratuit, local, bon pour usage libre | Qualité variable selon modèle ; pas de lab multi-axes |
| **LetsEnhance / cloud enhancers** | Cloud SaaS | Pratique, souvent bons sur web/print | Dépendance cloud, crédits, privacy |
| **Lanczos / bicubic** (OS, PS, librairies) | Classique | Zéro hallucination, prévisible, instantané | Pas de « reconstruction » de texture |

**En résumé marché** : pour la **photo pro locale**, Topaz reste la référence citée ; pour le **créatif « invente du détail »**, Magnific ; pour le **gratuit local**, Upscayl.

---

## 2. Upscale Lab n’est pas (encore) une app concurrente

| | **Apps type Topaz** | **Upscale Lab (0.5 + preuves Mac)** |
|--|---------------------|-------------------------------------|
| Objectif | Produit utilisateur final | **Laboratoire** de mesure + sélection de moteurs |
| UX | GUI, presets, batch pro | CLI (export NVIDIA, campagnes) ; **pas** de shell Tauri tant que les rankings le justifient |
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
| OCR docs **×2** (dégât léger) | Perd souvent | **Gagne** | Topaz aussi peut « trop reconstruire » ; le lab **détecte** le piège |
| Cycle LR / anti-hallucination | Perd | **Gagne** | Les apps neurales sont en général **faibles** sur cet axe ; le lab le **quantifie** |
| Faces (proxy) | **Gagne** | Oversmooth | Aligné attentes neural upscalers |
| Vitesse (Mac) | ~47 s/case FUNSD · ~177 s XFUND FR | ~0.4–1.2 s | Topaz sur RTX 4080 sera bien plus rapide que SeedVR2 q8 MLX pour des tailles similaires |
| Human (1 rater, expanded) | ~**95 %** préférence vs Lanczos | ~5 % | Indique un gap net **neural vs classique**, pas vs Topaz |

### Synthèse

```
                    détail plaisant
                          ▲
                          │
            Magnific ·····│····· Topaz Photo AI
                          │
              SeedVR2 q8 ─┼─ (lab, mesuré vs Lanczos only)
                          │
     ─────────────────────┼─────────────────────► fidélité / cycle LR
                          │
                     Lanczos
                          │
```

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
| Vitesse sur RTX desktop | Très optimisé | SeedVR2 = MLX Mac ; CUDA Real-PLKSR **pas encore exécuté** |
| Support commercial, store | Oui | Projet lab |
| « Un clic pour un beau résultat » | Oui | Non — c’est volontaire |

---

## 5. Matrice de positionnement (stratégie)

| Segment | Leader marché | Upscale Lab aujourd’hui | Comment y jouer |
|---------|---------------|-------------------------|-----------------|
| Photo pro desktop | Topaz Photo AI | SeedVR2 q8 mesuré **vs Lanczos** seulement | Après pack NVIDIA : Real-PLKSR + **import Topaz** sur corpus lab |
| Créatif / invention | Magnific | Seed invente du détail (redgrad le montre) | Ne pas viser ce créneau sans garde-fous |
| Gratuit local | Upscayl | Lab + moteurs open / Apache seeds | Lab = **mesure** Upscayl/Topaz, pas les remplacer demain |
| Docs / OCR | Peu d’apps excellentes + transparentes | **Force différenciante** (×2 vs ×4, EN+FR) | Produit futur : preset « document mild / harsh » |
| Fidélité source | Lanczos / Adobe prudent | Lanczos + redgrad judge | Mode « legal / archive » |

**Différenciation crédible** (sans mentir) :

1. **Laboratoire multi-axes** avant produit.  
2. **Documents scannés** (OCR scale-gated) mieux instrumentés que Topaz.  
3. **Export NVIDIA** pour comparer les mêmes cases sur CUDA.  
4. Chemin vers **import-result** des sorties Topaz/Adobe dans le **même** protocole.

---

## 6. Comment obtenir un vrai classement « vs Topaz » (protocole)

Quand tu as le PC RTX (ou Topaz sur Mac) :

### Option A — Import des sorties (recommandé)

Voir le guide détaillé : **`docs/commercial-comparison.md`**.

```bash
# 1) Pack d'inputs lab pour Topaz
raster-upscale export commercial-challenge --overwrite

# 2) Dans Topaz: upscale chaque inputs/*.png → outputs/{case_id}.png

# 3) Importer tout le dossier comme une session
raster-upscale import-session \
  --corpus corpus/smoke-v0.2/corpus.json \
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
