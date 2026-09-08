# Relevé de validation du bilan — 8 septembre 2026

Source applicative : `16aec84aaa85034942ed1fb9c11acc124ccaa457` sur `codex/macos-local-workflow`.
Les seules modifications effectuées pour le bilan sont documentaires. Aucun correctif métier,
changement de dépendance, téléchargement de poids ou lancement de campagne neurale.

## Résultats actuels

| Vérification réellement exécutée | Résultat | Portée |
| --- | --- | --- |
| `pip check` | Réussi, aucune dépendance cassée | Environnement Python existant |
| Ruff du gate, y compris précision native | Réussi | Périmètre du script local |
| mypy du gate | Réussi, 45 fichiers | Tranche stricte existante, pas tout Python |
| Générés CLI/aides/schémas/statut | Réussis avant rédaction | Modes `--check` du gate |
| `npm --prefix app run check` | Réussi | Types générés, lint, format, tests, TypeScript, build |
| Vitest | **138 réussis, 24 fichiers** | Fonctions et contrats frontend existants |
| Vite | Réussi ; chunk JS 690,09 kB / gzip 203,07 kB | Avertissement >500 kB conservé ; aucune latence UI mesurée |
| `cargo check --locked` | Réussi | Compilation Rust de développement |
| `cargo test --locked` dans le gate | **58 réussis, 2 échecs**, 60 tests, 123,86 s | Gate interrompu avec code 101 |
| Démarrage du contrôleur, relance ciblée | **Réussi** ; 1,721 / 1,351 / 1,035 s | Trois nouveaux contrôleurs, sans réparation ; runtime de développement |
| Native16 TIFF/SeedVR2, relance ciblée | **Échec persistant**, code 101 | Assertion de message de refus, pas une preuve de sortie dégradée |
| Suite Python complète, lancée séparément après l'échec Rust | **1 027 réussis, 2 skips**, 182 warnings, 777,45 s | Même options de couverture/skips que le gate |
| Couverture Python | **83,83 %**, minimum configuré 67 % atteint | 22 786 instructions, 3 684 non couvertes |

**Le gate complet reste rouge.** La relance du seul test de démarrage ne remplace ni une
nouvelle réussite de la suite Rust complète, ni le test native16 toujours en échec. Le dernier
smoke scoreboard du script racine n'a pas été atteint à cause de cet arrêt. Aucun résultat
de scoreboard n'est donc attribué à cette exécution du gate.

Les deux skips Python autorisés concernent :

- le filesystem qui normalise des noms Unicode en collision avant que le test les distingue ;
- l'absence de Python 3.10 configuré pour le test de compatibilité PiSA.

L'avertissement pip sur son cache non accessible a désactivé ce cache ; `pip check` a néanmoins
réussi. Les warnings Python ont été conservés, pas masqués. Aucun extra n'a été installé.

## Détail des deux échecs Rust

### Démarrage : budget dépassé dans la suite, réussi isolément

`controller::tests::runtime_controller_starts_without_repair` a observé un contrôleur prêt,
génération 1, sans récupération, mais en **5,916 s**, au-delà du budget local de 5 s. Ce n'est
pas un timeout de handshake ni un besoin de réparation observé.

La relance ciblée est verte sur trois processus. Une sensibilité à la contention est plausible,
mais la cause n'a pas été démontrée par ce bilan. Ne pas conclure à une panne systématique du
démarrage ; ne pas non plus supprimer le budget. A00 doit déterminer comment distinguer test
fonctionnel et mesure de release reproductible.

### Native16 : assertion de refus dépendante d'un parcours à diagnostiquer

`upscale::tests::executes_the_real_lanczos_native16_lane_from_a_tiff16_source` échoue à
`upscale.rs:7746` avec `native16 SeedVR2 should be refused`, dans le gate puis isolément.

Ce test exige une erreur contenant `SeedVR2 refuse`. Son assertion ne distingue pas une
autre erreur d'un retour admis. Le code de `build_single_upscale_execution` sonde le runtime
MLX **avant** de vérifier/refuser la profondeur de source 16 bits. Un échec de sonde peut donc
masquer le refus de précision attendu ; c'est une piste concrète, pas une cause entièrement
instrumentée ici. Le test s'arrête avant son exécution Lanczos native16 finale.

Ce résultat **ne démontre pas** que SeedVR2 a exécuté une source native16 ou que les échantillons
ont été perdus. A00 doit capturer l'erreur retournée, mettre l'admission dans l'ordre approprié
et tester le refus indépendamment de l'installation du runtime neural.

## Commandes exécutées

Premier gate :

```bash
bash scripts/check-local.sh
```

Relances diagnostiques :

```bash
cargo test --locked --manifest-path app/src-tauri/Cargo.toml controller::tests::runtime_controller_starts_without_repair -- --exact --nocapture
cargo test --locked --manifest-path app/src-tauri/Cargo.toml upscale::tests::executes_the_real_lanczos_native16_lane_from_a_tiff16_source -- --exact --nocapture
```

Suite Python séparée (le gate s'étant arrêté avant) :

```bash
.venv/bin/python -m pytest -ra \
  --cov=raster_upscale --cov-report=term --cov-fail-under=67 \
  --allow-skip 'tests/test_face_metrics.py::*' \
  --allow-skip 'tests/test_spandrel_tiled_inference.py::test_spandrel_context_tiling_reconstructs_local_scale_model' \
  --allow-skip 'tests/test_bundles.py::test_bundle_creation_rejects_declared_source_symlink' \
  --allow-skip 'tests/test_bundles.py::test_bundle_creation_rejects_symlink_destination' \
  --allow-skip 'tests/test_worker_compatibility.py::*' \
  --allow-skip 'tests/test_measurement_contract.py::test_source_tree_rejects_portable_casefold_and_unicode_collisions'
```

Les logs complets sont conservés localement dans `output/audit-2026-09-08/` :

- `source-gate.log` ;
- `python.log` ;
- `startup-isolated.log` ;
- `native16-isolated.log`.

Ce dossier est ignoré par Git. Le présent relevé est le résumé portable ; un clone ne doit pas
supposer disposer des logs locaux sans transfert explicite.

## Reproductions fonctionnelles du bilan

### Identité Unicode et ordre

Commandes réellement exécutées sur les fonctions de production :

```bash
node --input-type=module - <<'JS'
import { assignBatchItemIds, itemGeometryFlags } from './app/src/upscale/batchItemIdentity.ts';
const paths = ['/tmp/ß.png', '/tmp/t.png'];
console.log([...assignBatchItemIds(paths)]);
console.log(itemGeometryFlags(paths, new Set(['/tmp/ß.png']), 2));
JS
```

Résultat JS : `t.png = item-000001`, `ß.png = item-000002`, flag `item-000002:scale=4`.
Le tri Python `sorted(paths, key=lambda p: p.as_posix().casefold())` donne l'inverse.
Le test a également créé de vrais PNG temporaires et appelé `resolve_batch_inputs` :
ordre réel `ß.png, t.png`. Pour une demande `b.png, a.png`, le même résolveur retourne `a.png, b.png`.
Le bout en bout visuel n'a pas été exécuté.

### Dry-run et format réellement livré

Une source RGB 8×6 temporaire a été créée, puis ces variantes appelées via le vrai
`typer.testing.CliRunner` de `raster_upscale.cli.app` :

```text
batch run <a.png> --model lanczos --scale 2 --output-root <proofs> --output-dir <out> --json --dry-run
même commande + --item-geometry item-000001:scale=4
même commande + --item-param item-000001:sharpening=999
même commande + --item-format item-000001:format=jpeg
```

Résultats :

| Variante | Code | Statut | Dimensions annoncées | Nom annoncé |
| --- | --- | --- | --- | --- |
| Défaut ×2 PNG | 0 | succeeded | 16×12 | a-upscaled.png |
| Override ×4 | 0 | succeeded | **16×12** | a-upscaled.png |
| Paramètre hors limite | **0** | **succeeded** | 16×12 | a-upscaled.png |
| Override JPEG | 0 | succeeded | 16×12 | **a-upscaled.png** |

Les quatre `plan_hash` sont identiques pour cette source/destination. Le plan doit être lu dans
`payload['result']['plan']`. Les overlays sont appliqués après ce stade, dans le runner.

La variante JPEG a ensuite été **réellement exécutée** sans `--dry-run` : code 0, item `succeeded`,
`batch.delivery_spec.format = png`, `item.delivery.format = jpeg`. La condition Rust de
`build_batch_response`, `delivery.format != batch.delivery_spec.format`, est vraie pour ce résultat.
La relecture Rust mixte n'a pas fait l'objet d'un test natif nouveau ; son rejet est constaté
par le rapprochement entre ces valeurs réelles et la condition de production.

### Projection

`batchProjection` a été appelée pour une source 1000×1000 avec facteur global 2 : total/pic
4 000 000 pixels. Son API actuelle ne reçoit pas l'override ×4. L'appel dans
`BatchQueueScreen.tsx` ne le transmet pas non plus. Le total effectif attendu pour cette
image ×4 est 16 000 000 pixels. Le défaut porte sur la projection, pas sur un OOM observé.

### Capacité IPC

La fixture `valid_execution_request()` de `tests/test_desktop_controller.py` a été chargée
avec `runpy.run_path`. Sa liste d'entrées a été remplacée par 100 puis 200 chemins absolus.
Pour chaque item : `--item-param ...:sharpening=0.65`, `--item-geometry ...:scale=4`,
`--item-format ...:format=jpeg`. Les suffixes machine ont été conservés, puis la requête
validée avec `DesktopExecutionRequest.model_validate`.

| Images | Arguments | Résultat |
| --- | --- | --- |
| 100 | 726 | Acceptée |
| 200 | 1 426 | `too_long`, maximum 1 024 |

Ce test est sans I/O image ni inférence. Il prouve la limite du transport, pas le temps
ou la mémoire d'une file réelle de 200 images.

## Ce qui n'a pas été vérifié

- Pas de capture visuelle actuelle : Computer Use indisponible et Portly non démarrable.
- Pas de nouveau passage Playwright ni de vrai clic dans le bundle installé.
- Pas de VoiceOver, contraste mesuré, gestes natifs ou installation sur compte neuf.
- Pas de build/re-signature/notarisation d'un `.app` ; le build exécuté ici est le frontend Vite.
- Pas de React Doctor actuel ; 76/100 reste une référence historique seulement.
- Pas de nouveau benchmark SeedVR2, PiSA, RealPLKSR, Topaz ou Linux/Intel/RTX.
- Pas de vérification distante Git, commit ou push du bilan.

## Vérification du livrable documentaire

À la fin du bilan : contrôle des liens locaux des nouveaux documents, comptage des lots
A00–A09/G00–G28, `git diff --check` et `generate_roadmap_state.py --check`. Le détail historique
des anciens documents est conservé ; les pointeurs de reprise actifs sont actualisés.
