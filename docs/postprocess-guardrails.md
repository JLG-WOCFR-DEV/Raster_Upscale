# Observations post-traitement sans référence

Chaque run nouvellement exécuté ou importé produit `artifacts/postprocess.json`, conforme à
`postprocess-diagnostics-v1`. Ce sidecar répond à une question étroite : quels faits et signaux
peut-on observer après traitement sans utiliser de référence haute résolution ? Il ne répond pas à
« l'image est-elle bonne ? ».

## Signaux enregistrés

| Catégorie | Observation | Protocole | Interprétation |
| --- | --- | --- | --- |
| Géométrie | dimensions attendues/réelles et deltas | `exact-target-geometry-v1` | fait de transport |
| Alpha | présence du canal avant/après lorsqu'il existe | `image-transport-v1` | fait de transport |
| ICC | hashes des profils avant/après lorsqu'il existe | `image-transport-v1` | fait de transport |
| Clipping | fractions à 0/255 et delta face à l'entrée | `encoded-rgb-clipping-reference-free-v1` | non calibré, RGB encodé |
| Redégradation | MAE, SSIM et dispersion sur trois kernels | `redgradation-cycle-v1` | proxy de cohérence LR non calibré |
| Seams | excès aux frontières déclarées contre une base bicubique source | `seam-bicubic-source-residual-v1` | diagnostic de frontière non calibré |

Le clipping peut être intentionnel ; la redégradation peut favoriser un simple resampler ; une
frontière peut coïncider avec une structure réelle. Ces signaux ne sont donc ni verts ni rouges et
ne sont jamais moyennés. Les rapports les montrent par catégorie avec leur limite d'interprétation.

Lorsqu'aucun alpha, ICC ou raccord de tuile ne s'applique, le sidecar enregistre
`not-applicable`. Lorsqu'un calcul échoue, il conserve `unavailable` et une raison. Dans les deux
cas, l'absence de valeur n'est pas assimilée à un succès.

## Intégrité et compatibilité

Le sidecar se lie aux hashes de l'entrée normalisée et de la sortie ; `run.json` déclare à son tour
son chemin et son SHA-256. Le loader du workspace et l'audit des bundles refusent un hash divergent.
Les trois valeurs de redégradation déjà connues du registre de métriques
sont aussi copiées dans `quality_metrics`; elles restent `uncalibrated` et ne deviennent pas un
score produit.

Les runs historiques restent lisibles sans sidecar. Un workspace v2 les affiche comme historiques
et ne tente pas de reconstruire leurs observations, car les bibliothèques et protocoles peuvent
avoir changé depuis leur création.
