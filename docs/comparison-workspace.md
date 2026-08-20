# Workspace de comparaison

`raster-upscale session workspace` transforme deux à quatre sessions de benchmark terminées en un
dossier HTML statique et portable. Il sert à examiner les images et les mesures ; ce n'est ni un
classement automatique, ni une étude humaine aveugle.

```bash
raster-upscale session workspace \
  --session benchmarks/session-a \
  --session benchmarks/session-b \
  --output comparison-workspace
```

Le dossier contient `index.html`, `workspace.json` et les images confinées sous `assets/`. Il peut
être déplacé tel quel et ouvert localement. `workspace.json` suit le contrat
`comparison-workspace-v2` ; chaque session et chaque image copiée conserve son SHA-256. Le lecteur
migre encore un manifeste v1 en mémoire sans lui fabriquer de diagnostics absents.

## Garanties de construction

- les sessions doivent avoir le même hash de corpus et un identifiant distinct ;
- seuls les cas réussis communs sont inclus, avec `--family` et `--case` comme filtres optionnels ;
- `run.json` est la source de vérité, `session.json` son index ;
- chemins absolus, sorties hors session, symlinks et fichiers non réguliers sont refusés ;
- les entrées originales et références doivent être identiques entre sessions ;
- les sorties candidates doivent avoir les mêmes dimensions ;
- si les sessions déclarent plusieurs devices, les timings sont retirés du workspace et un
  avertissement limite la comparaison aux sorties et métriques qualité ;
- la publication se fait en staging, puis par remplacement transactionnel ; un échec laisse la
  destination précédente intacte ;
- `--dry-run`, `--json` et `--on-conflict fail|skip|rename|overwrite` suivent les contrats CLI.

## Lecture du viewer

La grille montre l'original, la référence lorsqu'elle existe, puis les deux à quatre candidats. Les
modes Séparation et Différence travaillent sur les candidats A/B sélectionnés. Le pan et le zoom
sont synchronisés par position normalisée ; Ajuster recentre, 100 % affiche un pixel image par pixel
CSS. La molette zoome et le glisser déplace. Au clavier, `f` ajuste, `0` passe à 100 %, `+` et `-`
changent le zoom.

Le rail de ROI centre toutes les vues sur une région déclarée par le corpus. Le tableau change alors
des métriques du cas vers les métriques de cette ROI. Recherche de cas, famille et métrique ne
modifient jamais le manifeste ni les preuves.

Les observations post-traitement sont regroupées séparément par géométrie, alpha, ICC, clipping,
redégradation et seams. Chaque cellule affiche sa disponibilité, son protocole et son statut de
calibration. Une session v1 reste comparable, mais sa colonne indique honnêtement que le sidecar est
absent ; aucune valeur n'est reconstruite.

Une comparaison CUDA↔MLX est donc une comparaison de sorties importées, jamais une tentative
d’exécuter CUDA sur le Mac. Les profils de coût restent séparés par machine ; voir
[Comparaison macOS ↔ RTX](cross-device-comparison.md).

Les exports ont deux usages distincts : JSON conserve l'état de vue reproductible ; PNG capture le
mode A/B courant pour un partage visuel. Aucun des deux ne crée un vote, un gagnant ou une note
globale. Pour une comparaison humaine randomisée et masquée, utiliser `evaluation create`.

## Limites explicites

Le mode Différence affiche l'écart RGB encodé, amplifié pour la lecture. Ce n'est pas une mesure
scène-linéaire, Delta-E ou perceptuelle. Les métriques affichées gardent leur statut expérimental ou
calibré dans leurs manifestes d'évaluateur ; leur présence dans le viewer ne les qualifie pas.
