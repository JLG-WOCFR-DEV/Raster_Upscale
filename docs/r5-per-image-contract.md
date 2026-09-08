# R5 / AE10 — Contrat par image, avant l’UI de multi-sélection

Cartographie du **6 septembre 2026**, après R4
([r4-bakeoff-results.md](r4-bakeoff-results.md)). Pas une file de 200
inférences neurales. `user-batch-v6` reste **figé** et 8 bits.

## Ce qui existe déjà

La file macOS (`BatchQueueScreen`) et `batch run` traitent N images avec
**une** recette globale : modèle, intention, domaine, échelle ×2/×4,
format. L’ordre se réordonne (`moveBatchImage`). Pause, reprise,
annulation et journal d’item existent. La géométrie **résolue** est déjà
par image (`BatchInputRecord.target_width/height`, `geometry`) à partir
d’une **demande** globale (`BatchRecord.geometry_request`).

`BatchItemRecord` porte désormais `execution` (`inherit` | `override`)
avec `model_id`, `parameters`, `geometry_request`, `delivery_spec` et
`identity_sha256`. Intention et domaine restent sur la recette du **lot**.
Un `model_id` d’item distinct est enregistrable mais n’ouvre pas une
seconde `ModelSession`.

`--item-param item-000001:key=value` (CLI) applique un overlay de
paramètres sans muter le `plan_hash`. `--item-geometry
item-000001:scale=4` pose un facteur 2× ou 4× sur un item, hors
empreinte. Le pont desktop allowliste `--item-param`, `--item-geometry`,
`--item-format` et `--item-model`, répétées, plafonnées à 1024 arguments.
Les identifiants d’item suivent le **tri CLI**
(`path.as_posix().casefold()`), pas l’ordre visuel de la file.

Sur Lanczos seulement, chaque ligne de brouillon propose une case
(« Accentuer » sur le profil fidèle, « Sans accentuation » sur le profil
net) qui pose `sharpening=0.65` ou `0.0` via `--item-param`. SeedVR2
n’affiche pas la case d’accentuation. Tous les moteurs affichent une
case d’échelle (l’autre facteur 2×/4× du lot) branchée sur
`--item-geometry`, un sélecteur de format branché sur `--item-format`,
et une case « autre moteur » branchée sur `--item-model`. Un format
distinct s’exécute (extension du livrable mise à jour). Un moteur
distinct est enregistré puis l’item **échoue** sans seconde session.
La reprise n’accepte pas de nouveaux overlays. Elle revérifie l’identité
source et garde le `plan_hash` d’enveloppe : destination ou géométrie
déjà réécrites par overlay restent dans `batch.json`, hors empreinte.

La Bibliothèque accepte `batch.json` jusqu’à v7 ; v8 est refusé. Le pont
Tauri ignore les champs inconnus à la lecture. `user-batch-v6` reste
figé (`extra="forbid"` côté Python pour v7).

## Contrat à figer (cœur d’abord)

Chaque item doit pouvoir déclarer, ou hériter explicitement :

| Champ | Aujourd’hui | R5 |
| --- | --- | --- |
| Modèle / intention / domaine | batch entier | item ou héritage du batch, hashé |
| Échelle ou géométrie | demande globale, résolution par source | override par item, plan hashé |
| Format / nommage / destination | batch | override par item ; conflit **isolé** |
| Recette / runtime / dtype | session unique | reprise = même identité ; item en échec sans relancer les succès |
| Pause | après l’image active | rester explicite, pas un kill silencieux |

Règles :

1. Nouvelle version de schéma batch (**v7**), v6 toujours lisible.
2. Ne pas régénérer `user-batch-v6.schema.json`.
3. Un override d’item ne mute pas les autres items ni le `plan_hash`
   déjà exécuté ; changer l’item invalide seulement cet item.
4. Reprise : recette + runtime + précision exacts ; pas de fallback
   moteur.
5. 16 bits : garde file multi inchangée (exception R3 = un seul Lanczos).
6. UI de cases Lanczos **branchée** sur `--item-param` ; UI d’échelle
   2×/4× **branchée** sur `--item-geometry` ; UI format **branchée** sur
   `--item-format` ; UI autre moteur **branchée** sur `--item-model`
   (enregistré, pas exécuté).

## Preuves, pas le même test

| Preuve | n | Moteur |
| --- | --- | --- |
| Ordonnancement, pause, collision, héritage vs override | 200 items **légers** | Lanczos ou fixture |
| Coût moteur réel | sous-ensemble petit | pas 200 SeedVR2 |

Advisor hors lot. Pas de Topaz. Pas de GitHub Actions.

## Sortie de cette tranche

Schéma **user-batch v7** : chaque item porte `execution` (`inherit` ou
`override`) avec `identity_sha256` canonique. v6 reste lisible et figé.
Le `plan_hash` reste l’enveloppe (sources, destinations, défauts,
pipeline) ; changer un override n’invalide que cet item. Une
`ModelSession` unique tant que tous les items ont le même `model_id` ;
un override de moteur différent est enregistrable mais **pas exécuté**
dans cette tranche. Intention/domaine restent au niveau recette batch.

`--item-param item-000001:key=value` (CLI et pont desktop) applique un
overlay de paramètres sans muter le `plan_hash`. `--item-geometry
item-000001:scale=4` pose un facteur 2× ou 4× sur un item, hors
empreinte. Un item au `sharpening` ou à l’échelle distincte s’exécute
hors de la session partagée si les paramètres résolus diffèrent. La file
macOS expose une case Lanczos, une case d’échelle, un sélecteur de
format et une case d’autre moteur, convertis en identifiants CLI après
le même tri que Python. Un moteur d’item distinct n’est pas exécuté.
Reprise : même empreinte d’enveloppe ; overlay format/géométrie déjà
figé dans `batch.json` ; pas de nouveaux overlays depuis l’app.
