# Relevé de validation — revue du 17–18 septembre 2026

HEAD : `574b2a05c4601eb1d9cb8b0e0dcb57a27f280203`, arbre local non propre avant revue (HY-14/HY-25 et documentation en cours). Aucun correctif applicatif pendant le bilan. Les tests portent sur cet arbre.

Commandes lancées depuis la racine, sorties conservées dans `logs/` :

```sh
bash scripts/check-local.sh
npm --prefix app run check
npm --prefix app run format:check
npm --prefix app test
npm --prefix app run build
cargo test --locked --manifest-path app/src-tauri/Cargo.toml
.venv/bin/python -m pytest tests/test_machine_contract.py tests/test_batch_item_identity.py tests/test_batch_item_contract.py tests/test_batch_item_execution.py tests/test_batch_scheduling.py tests/test_desktop_controller.py tests/test_native16_lanczos_run.py tests/test_hy14_s6.py tests/test_hy25_seedvr2.py
.venv/bin/python docs/audits/2026-09-13/repro_machine_contract.py
.venv/bin/python docs/audits/2026-09-13/repro_bundle.py
```

La reproduction Rust historique qui extrayait les anciennes structures n'a pas été rejouée : la suite Rust actuelle couvre le nouveau parseur, les échecs sans résultat, les succès incomplets et le vrai préflight Python refusé. Les deux scripts de reproduction Python historiques sont relus puis rejoués ; leurs nouvelles sorties sont bien des preuves de cette session.

Synthèse et réserves : [bilan](../../BILAN_APP_2026-09-18.md). Captures nouvelles du paquet G19, sauvegardées et inspectées : accueil, résultat rouvert, file vide, entrée bibliothèque, modèles. Aucun screenshot historique réutilisé.
