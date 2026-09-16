# A05 / HY-10 — décision conservatrice (16 sept. 2026)

Préenregistrement :
[2026-09-16-a05-conservative-admission.md](preregistrations/2026-09-16-a05-conservative-admission.md).

## Décision

**`preuves insuffisantes`** pour admettre un CNN conservateur en plus de
Lanczos sous les ROI HY-09.

Ce n’est **pas** un `admis`. Ce n’est **pas** un `rejeté` HY-C fondé sur de
nouvelles cellules cils/OCR/S6. La décision R4 **non retenu** pour Nomos
reste celle du protocole du 6 septembre ; ses PSNR/MAE **ne sont pas**
recopiés ici.

Aucun moteur n’entre au catalogue produit. Texte n’est pas admis. Aucun
ranking n’est publié. A06 reste fermé. HY-A (Fidèle / Créatif IA déjà
exposés) reste valable sans CNN.

## Pourquoi ce n’est pas mesurable aujourd’hui

Hôte observé le 16 septembre 2026, Darwin arm64, `raster-upscale doctor` :

| Condition A05 | Observation |
| --- | --- |
| CUDA / enveloppe cold-warm-tuilage | `cuda_available: false` |
| MPS | `mps_available: false` (torch CPU) |
| Real-PLKSR Nomos | checkpoint `verified`, runtime spandrel prêt — **qualité A05 non relancée** |
| Contrôle Real-ESRGAN x4plus | assets `missing`, licence `unresolved` — **pas de fetch** |
| OCR EN/FR (Paddle) | `paddleocr.ready: false` |
| Cellules HY-09 sur sessions candidates | non observées (smoke R4 sans `lashes` / mot FUNSD) |
| Évaluation humaine aveugle | absente |

Les corpus FUNSD/XFUND locaux n’autorisent pas une note OCR tant que le
juge Paddle n’est pas prêt.

## Ce qui fermerait le lot autrement

- **`rejeté` :** cellules HY-09 ×2 et ×4 observées, contrôle ESRGAN exécuté,
  et glyphe/mot/document **perdent** contre Lanczos.
- **`admis` :** les mêmes cellules plus enveloppe matérielle déclarée **et**
  revue humaine de fidélité. Jamais automatique.

Fonction : `raster_upscale.campaign.a05_conservative.decide_conservative_admission`.
Campagne (non exécutée) : `campaigns/a05-conservative-hybrid-v1.yaml`.
