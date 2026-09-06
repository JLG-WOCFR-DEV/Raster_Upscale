# R4 / AE6 — Protocole figé avant inférence

Annoncé le **6 septembre 2026**, **avant** le fetch RealPLKSR et toute
inférence de ce lot. Inventaire : [r4-bakeoff-inventory.md](r4-bakeoff-inventory.md).

Hôte unique : Darwin arm64, Mac de développement. Ce n’est pas une mesure RTX,
pas un p95 produit, pas une comparaison Topaz.

## Candidats (au plus deux + Lanczos)

| Voie | Modèle | Device / dtype | Paramètres figés |
| --- | --- | --- | --- |
| Ancre | `lanczos` | cpu / uint8 | aucun |
| Conservateur | `realplksr-nomos-webphoto-4x` | mps / fp32 | `tile_size=0`, `tile_overlap=32`, `allow_tf32=false` |
| Créatif expérimental | `mflux-seedvr2-3b` | mlx / fp16 | `softness=0.0`, `quantize_bits=8`, `mlx_cache_limit_gb=0` |

Hors protocole : 7B, PiSA, Real-ESRGAN, `realplksr-spandrel` user-supplied,
ONNX/ncnn, Topaz.

Fetch unique autorisé : `models fetch realplksr-nomos-webphoto-4x --accept-license CC-BY-4.0`
(~28 MiB, SHA-256 `9be0228f98156a100d6636d99b373ed2785b999723f9adc4cca504329ab157f2`).
SeedVR2-3B déjà vérifié ; ne pas retélécharger.

## Corpus

`corpus/smoke-v0.2` déjà présent (seed `20260802`, échelle native 4×,
640×480). SHA-256 de `corpus.json` :
`751f3a1dd14b94b72d02d0362686d73f1652da2bc29e61f89e7f6213889b44b2`.
Même fichier pour les trois voies. Ne pas régénérer pendant le lot.

Cas qualité (n=1, une session par voie) :

1. `clean-photo-01` — photo propre
2. `text-ui-document-01` — texte / UI (axe OCR **non** jugé ici)
3. `technical-seams` — sentinelle coutures

Cas timing : **uniquement** `clean-photo-01`.

Session coutures supplémentaire, RealPLKSR seulement :
`technical-seams` avec `tile_size=512`, `tile_overlap=32`. Ce n’est pas une
deuxième voie produit.

## Répétitions et ce qui est publié

| Axe | Commande | n | Publication |
| --- | --- | --- | --- |
| Qualité pixel / PSNR / MAE | `benchmark run` | 1 par cas | instrumentation, **pas** ranking humain |
| Coutures | run tuilé RealPLKSR + diagnostics de session | 1 | observation, pas seuil calibré |
| Démarrage / chargement / premier rendu / warm | `benchmark measure` | warmup=2, measured=5 | p50 sur n=5 ; **p95 non publié** (n insuffisant) |
| Mémoire | pics session / MLX / RSS si présents | 1 session | descriptif |
| OCR / identité visage | — | 0 | hors lot |
| Préférence humaine | — | 0 | hors lot |

`benchmark measure` exige ≥3 mesurés ; on en prend 5 pour le p50, sans
interpréter le p95. SeedVR2 n’est **pas** mesuré en warm sur
`technical-seams` (durée historique ~2 min/inférence).

## Preuves

Chaque session : `bundle create` puis `bundle audit`. Les ZIP restent locaux
(`evidence/`, gitignored). Les docs ne citent que hashes, durées et chemins.

## Décision attendue

`retenu` / `non retenu` / `preuves insuffisantes` pour un **slot produit
conservateur** en plus de Lanczos. SeedVR2 reste la voie créative
expérimentale même s’il gagne un PSNR. Échec runtime = résultat utile.
Aucun ajout automatique au catalogue produit.
