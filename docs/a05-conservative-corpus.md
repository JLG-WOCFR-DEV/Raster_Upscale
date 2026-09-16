# A05 — corpus conservateur, ROI cils et glyphes

Lot **HY-09**. Spécialise [A05](ROADMAP_ASTRA_GROK_2026-09-08.md) /
[R13-13](audits/2026-09-13/PLAN_GROK.md). **N’ajoute pas de candidat.**
R4 ([r4-bakeoff-protocol.md](r4-bakeoff-protocol.md)) reste figé :
`smoke-v0.2` n’est pas régénéré.

Préenregistrement :
[2026-09-16-a05-conservative-hybrid-rois.md](preregistrations/2026-09-16-a05-conservative-hybrid-rois.md).

## ROI obligatoires

| id | Split | Famille | Juges (non moyennés) |
| --- | --- | --- | --- |
| `lashes` | synthétique | portrait smoke 640×480 | face_art, redgrad |
| `hair-part` | synthétique | portrait | face_art, redgrad |
| `skin-control` | synthétique | portrait, aplat de contrôle | face_art, redgrad |
| `glyph-s6` | synthétique | mire [S6 glyphes](glyph-hallucination.md) | ajout lointain / contrepoinçon / suppression |
| `line-s6` | synthétique | mire [S6 traits](line-hallucination.md) | rupture / corridor / perlage |
| `word-funsd` | réel | premier mot alphanumérique FUNSD | OCR EN, ×2 et ×4 séparés |
| `word-xfund` | réel | premier mot alphanumérique XFUND FR | OCR FR, ×2 et ×4 séparés |
| `logo-flat` | synthétique | illustration smoke | redgrad, MAE encodé |

Les nouvelles générations smoke attachent `lashes` / `hair-part` /
`skin-control` / `logo-flat` **en plus** de `detail-a/b/c`. Les imports
FUNSD / XFUND ajoutent le mot réel quand l’annotation fournit une boîte
assez petite. Les mires S6 gardent leurs sidecars existants.

## Cellules

×2 et ×4 ne se fusionnent pas. JPEG FUNSD/XFUND : qualité 50 (déjà le
défaut d’import). Synthétique et réel : tableaux distincts (SEAL). Un
composite NTIRE n’est pas un critère d’admission.

## Ce que A05 n’a pas le droit de conclure ici

Pas de ranking. Pas d’Advisor. Pas d’admission Texte parce que la moyenne
« s’améliore ». HY-10 tranche `admis` | `rejeté` | `preuves insuffisantes`
avec ces ROI déjà nommés : le 16 septembre 2026, la porte d’admission est
**`preuves insuffisantes`**
([a05-conservative-decision.md](a05-conservative-decision.md)). Real-PLKSR
et le contrôle Real-ESRGAN restent les seuls candidats déjà sur la table.
