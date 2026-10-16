# R16-06a — Frontières d’extraction du pont Rust

16 octobre 2026. Contrat M18-09 repris par R16. Lecture de `upscale.rs`,
`lib.rs`, `controller.rs`, `deliveries.rs`, `image_header.rs` et
`output_geometry.rs`, sur `4b3e955` avec l’intégration R16-03b en validation.
Les noms ci-dessous font foi ; les numéros de ligne changent avec les extractions.
Affectation prévue Astra `high` ; modèle/effort effectifs non attestés par
l’interface ; tâche Codex. Ordre : [ROADMAP.md](../../ROADMAP.md).

## Contrat commun

Trois remises, un déplacement par commit. Ni optimisation, ni modification de
message, timeout, seuil, politique de cache, format, hash, géométrie, ordre des
items ou sélection de moteur dans ces diffs. Les modules déjà séparés
`controller`, `image_header`, `output_geometry`, `deliveries` et `seedvr2` restent
propriétaires de leurs responsabilités. Ne pas rouvrir leur implémentation pour
profiter de l’extraction.

Les chaînes IPC invoquées par le frontend, noms et conventions de paramètres,
nullabilité, enums, valeurs par défaut, champs omis et règles serde restent
identiques. Le déplacement d’un `#[tauri::command]` exige seulement d’actualiser
son chemin d’enregistrement dans `lib.rs` ; son nom exposé reste le même.
Conserver chaque attribut `cfg`, `serde`, limite et garde dans le bloc déplacé.

Éviter `pub` généralisé. Les types et helpers partagés peuvent devenir
`pub(super)` dans le sous-arbre `upscale` ; les wrappers de commandes gardent
la visibilité requise par Tauri. Préférer des imports explicites à un
`use super::*` durable. Une réexportation de compatibilité peut conserver un
appel interne, sans nouvelle surface IPC ni wrapper de comportement.

Le verrou `local_runtime_test_guard` continue de sérialiser uniquement les tests
qui utilisent réellement le runtime local/ImageIO. Déplacer ces tests avec leur
fonction ne doit pas retirer cette garde ni ajouter de nouveaux skips.

## R16-06b — Image et crop

Destination : sous-module `upscale::images` dans `app/src-tauri/src/images.rs`,
sur le modèle du module `deliveries` existant. Déplacer ensemble les fonctions,
types, constantes locales et blocs FFI qu’elles possèdent.

| Ensemble | Symboles à déplacer ou regrouper |
| --- | --- |
| Entrée image | `PreparedImage`, `image_extension`, `canonical_image`, `describe_prepared_image`, commande `prepare_image` |
| Aperçus | `ComparisonPreview`, `SipsProperties`, `comparison_preview_cache_directory`, `sips_image_properties`, `sips_image_dimensions`, `comparison_preview_key`, `valid_cached_comparison_preview`, `generate_comparison_preview`, `prepare_comparison_preview_at`, `prune_comparison_preview_cache`, commande `prepare_comparison_previews` |
| Crops master | `MasterCrop`, `MasterCropRect`, `bounded_master_crop_edge`, `master_crop_rect`, `master_crop_cache_directory`, `master_crop_key`, `valid_cached_master_crop`, `master_source_precision`, `generate_master_crop`, `prepare_master_crop_at`, commande `prepare_master_crops` |
| Lecture/export comparatif | `validated_comparison_export_name`, `write_comparison_png`, commandes `read_comparison_image`, `export_comparison_png` |

Les variantes non macOS de ces fonctions suivent leurs variantes macOS dans le
même module. Les déclarations et conversions ImageIO/CoreGraphics associées
restent avec les appels FFI ; ne pas dupliquer une déclaration pour résoudre
un import. Les primitives partagées `image_header` et `output_geometry` restent
externes au nouveau module.

`canonical_output_root`, `require_path_below`, les utilitaires de hash et les
lecteurs de preuve sont aussi utilisés par l’exécution ou les contrats : les
conserver dans le parent à cette étape, avec la visibilité minimale nécessaire.
`reveal_output` reste avec les actions de fichiers de l’app, sans prétendre
qu’il s’agit d’une lecture d’image. L’inventaire de dossiers de batch et les
identités d’items restent hors de ce premier déplacement.

Le wrapper Tauri reste propriétaire de la résolution du dossier de données et
de l’autorisation de lecture des fichiers. Les fonctions `*_at` restent testables
avec une racine fournie ; ne pas remplacer cette injection par un accès global
au dossier du compte. Conserver les créations exclusives et le refus d’écraser
une destination devenue occupée pendant le travail.

Contrats à retrouver dans les tests déplacés : orientation visuelle, précision
source 8/16 bits, image alpha/ICC, crop borné, cache valide/corrompu/périmé,
éviction sans suppression des fichiers actifs, PNG comparatif borné et sortie
existante préservée. Rejouer les tests réels
`previews_renders_and_restores_custom_geometry_on_the_real_macos_bridge`,
`extracts_distinct_master_crops_from_coordinates_without_scores`,
`refuses_a_custom_render_if_the_preview_destination_became_occupied`, ainsi que
les tests de validation PNG et d’éviction du cache.

## R16-06c — Enveloppes et records

Destination : `upscale::contracts`, fichier `upscale_contracts.rs`.
Déplacer les DTO et la lecture d’enveloppe, sans déplacer en même temps les
algorithmes d’exécution ou de vérification des livrables.

- Enveloppe machine : `MachineEnvelope<T>`, `RawMachineEnvelope`, `MachineError`,
  `VersionResult`, `parse_machine_envelope`, `json_output_error`, `bounded_text`.
- Transport de progression : `UpscaleProgressEvent`, `MachineProgressLine`,
  `MachineProgressValue`, `progress_event_from_line`.
- Records lus depuis Python : familles `BatchRunResult`, `BatchRecord`,
  `BatchItemRecord`, `BatchInputRecord`, `BatchDelivery`, `BatchRecipe`,
  `BatchItemExecutionSpec`, `RunEvidence`, `RunTimings`, `RunRuntime`,
  `ResolvedRuntime`, `JobRecord`, `JobTransition` et leurs sous-structures.
- Requêtes/réponses publiques : familles `UpscaleRequest`, `UpscaleBatchRequest`,
  `UpscaleResponse`, `UpscaleInspection`, `UpscaleBatchResponse`,
  `UpscaleBatchItem`, `UpscaleRuntime`, `FaithfulIntermediate`, ainsi que les
  DTO d’audition et de préflight qu’elles référencent.

Les DTO spécialisés recettes, modèles et challenge peuvent rester dans le
parent si leur déplacement n’est pas nécessaire à ce graphe. Aucun renommage
de champ pour homogénéiser le style. Les DTO image déplacés en R16-06b gardent
leur propriétaire ; ne pas les déplacer une deuxième fois.

Préserver notamment la lecture des anciens `RunEvidence` sans `timings`, la
durée persistée création/réouverture, les erreurs dont `result` vaut `null`, les
enveloppes partielles et leurs champs requis, l’ordre des items et les overlays
géométrie/format/moteur. Les fonctions qui calculent une réponse restent dans
l’exécution : extraire leur type ne réécrit pas leur politique.

## R16-06d — Exécution puis validation intégrée

Destination : `upscale::execution`, fichier `upscale_execution.rs`.
Extraire le propriétaire des processus et ses helpers cohérents : `ActiveUpscale`,
`UpscaleTasks`, `UpscaleTaskGuard`, enums de contrôle, `Interpreter`,
`run_python_with_environment`, `run_python`,
`run_command_with_timeout[_and_cancel]`, signaux, `run_python_streaming`,
conversion des codes de sortie, résolution du runtime cœur et probe du cœur.

Conserver le registre unique par app : aucun second `UpscaleTasks` ou
`DesktopController` créé dans un sous-module. Réservation avant spawn, annulation
avant PID, pause différée jusqu’à readiness, priorité de l’annulation, retrait
automatique de l’ID et attente de terminaison gardent leur comportement.
Les opérations SeedVR2 restent non pausables. `seedvr2` conserve l’installation,
la résolution MLX et ses reçus ; `controller.rs` conserve son protocole persistant.

Les constructions de plans single/batch/audition et la traduction de preuves
peuvent être déplacées ensuite dans ce même commit seulement si le graphe impose
leur déplacement pour compiler. Ne pas mêler une nouvelle abstraction de job,
un scheduler, une nouvelle synchronisation ou une politique d’erreur.

## Risques et contrôles de sortie

| Risque | Preuve attendue |
| --- | --- |
| Chemin IPC/macro Tauri modifié | Même nom exposé et arguments ; build Rust et suite UI |
| Visibilité entre modules, dont `deliveries`/`seedvr2` | `cargo check --locked` sans élargissement gratuit de l’API |
| Dérive serde ou migration d’ancien record | Tests d’enveloppe, anciens timings, inspections et fixtures existants inchangés |
| Perte de garde native / délai caché | Suite Rust par défaut, mêmes assertions, délais et skips |
| Perte d’annulation, pause ou contrôle avant spawn | Tests des processus réels et du contrôleur, dont opérations runtime non pausables |
| FFI, précision, géométrie ou permissions de lecture | Tests image/crop réels et helper 8/16 bits hors dépôt |

Après **chaque** extraction : `cargo fmt -- --check`, `cargo check --locked`,
`cargo test --locked` et `npm --prefix app run check`. Après R16-06d : gate complet,
suite UI et freeze/smoke du helper sur la révision identifiée. Un paquet de l’app
reconstruit exige une nouvelle preuve native ; les preuves de septembre restent
historiques. Aucun seuil de chunk ou de test relevé pour faciliter ces commits.

## Remise

Frontières, contrats, dépendances et tests identifiés ; aucun code déplacé dans
R16-06a. **Prochaine action de cette famille : R16-06b, Sol `high`, après la
validation de l’intégration en cours.** La priorité globale demeure celle de
[ROADMAP.md](../../ROADMAP.md).
