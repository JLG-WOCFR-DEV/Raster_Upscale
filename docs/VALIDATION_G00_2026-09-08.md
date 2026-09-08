# Baseline G00 — 8 septembre 2026

Source : `16aec84aaa85034942ed1fb9c11acc124ccaa457` sur `codex/macos-local-workflow`.
Hôte : macOS 26.6.2 arm64 ; Python 3.12.13 ; rustc 1.97.1.
Le relevé du bilan reste la référence des 138 tests TS, 1 027 tests Python et du gate
interrompu. G00 ne relance pas ces acquis.

## Tableau de reprise

| Couche | Résultat G00 | Commande de reprise |
| --- | --- | --- |
| Python | Non relancé ; bilan 1 027 ok, 2 skips, 83,83 % | `.venv/bin/python -m pytest` du relevé |
| TypeScript | 157 tests après G01–G17 (24 fichiers → 27) | `npm --prefix app run test` |
| Rust / gate complet | Non relancé ; bilan 58 ok, 2 échecs, code 101 | `bash scripts/check-local.sh` |
| Rust démarrage isolé | **Réussi** hors bac à sable | `cargo test --locked --manifest-path app/src-tauri/Cargo.toml controller::tests::runtime_controller_starts_without_repair -- --exact --nocapture` |
| Rust native16 isolé | **Réussi hors bac à sable** ; **échec dans le bac à sable** | même binaire, `--exact` |
| E2E / bundle / VoiceOver | Non exécutés | absents de cet environnement |

Logs : `output/g00-baseline-2026-09-08/` (ignoré par Git).

## Échec 1 — budget de démarrage (suite vs isolé)

Dans le gate du bilan : prêt, génération 1, sans réparation, **5,916 s** > 5 s.

Rejeu isolé G00 (hors bac à sable) :

```text
startup 1: 2.147 s
startup 2: 624 ms
startup 3: 612 ms
ok · 3,67 s
```

Cause probable : contention de la suite complète, pas une panne de handshake.
**A00** : séparer test fonctionnel et budget de release ; ne pas hausser le timeout pour
verdir le gate.

## Échec 2 — refus SeedVR2 / native16

Le test exige `SeedVR2 refuse` après `build_single_upscale_execution`.
`probe_mflux_runtime` s’exécute **avant** le garde 16 bits.

| Environnement | Sortie exacte | Code |
| --- | --- | --- |
| Bac à sable Cursor | `MLX/Metal indisponible : mflux_seedvr2="RuntimeError: [metal::load_device] No Metal device available. …"` | 101 |
| Hors bac à sable | `SeedVR2 refuse les sources 16 bits ; choisis Lanczos fidèle.` puis Lanczos TIFF16 **ok** (19,82 s) | 0 |

Le bilan isolé sans message d’erreur est donc compatible avec une sonde MLX masquant le
refus. Sur cette machine, avec GPU visible, le refus et la lane Lanczos native16 passent.

**A00** reste nécessaire : le refus de précision ne doit pas dépendre d’un runtime neural
ni de Metal. Le harnais G00 imprime désormais le texte d’admission (`upscale.rs` test).
Aucun `sleep`, skip ou assertion supprimée.

## Ce qui n’est pas « passé »

- Gate Rust complet non rejoué.
- E2E Playwright, bundle installé, VoiceOver, Computer Use, Portly.
- Aucun extra pip, aucun poids, aucune publication.
