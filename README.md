<!-- readme-explicatif-fr -->

# Raster Upscale · Comparer des agrandissements à cadrage constant

Agrandir des images localement, comparer plusieurs traitements à la même échelle et retrouver leurs preuves de traitement.

*Version documentée sur la branche `main`, révision `c49e1a55`.*

![Écran de résultat du paquet macOS](docs/readme/01-apercu.webp)

*Écran de résultat du paquet macOS* [Source](https://github.com/JLG-WOCFR-DEV/Raster_Upscale/blob/c49e1a555f97253a8829d43f454b6480e9272560/docs/audits/2026-09-17/screenshots/02-resultat-paquet.png)

![Vue du comparateur natif lors de la recette](docs/readme/02-apercu.webp)

*Vue du comparateur natif lors de la recette* [Source](https://github.com/JLG-WOCFR-DEV/Raster_Upscale/blob/c49e1a555f97253a8829d43f454b6480e9272560/docs/audits/2026-09-13/screenshots/08-comparateur-natif.png)

## L’idée centrale

La super-résolution estime des détails plausibles à partir d’une observation de plus faible résolution. Le comparateur synchronise le cadrage pour rendre visibles les changements de texture et d’artefacts.

## Suivre le code

- [`app/README.md`](https://github.com/JLG-WOCFR-DEV/Raster_Upscale/blob/c49e1a555f97253a8829d43f454b6480e9272560/app/README.md)
- [`docs/GUIDE_UTILISATEUR.md`](https://github.com/JLG-WOCFR-DEV/Raster_Upscale/blob/c49e1a555f97253a8829d43f454b6480e9272560/docs/GUIDE_UTILISATEUR.md)
- [`app/src-tauri/src/output_geometry.rs`](https://github.com/JLG-WOCFR-DEV/Raster_Upscale/blob/c49e1a555f97253a8829d43f454b6480e9272560/app/src-tauri/src/output_geometry.rs)
- [`app/src/tauriRuntime.ts`](https://github.com/JLG-WOCFR-DEV/Raster_Upscale/blob/c49e1a555f97253a8829d43f454b6480e9272560/app/src/tauriRuntime.ts)

## Stack technique

Python, CLI `raster-upscale`, moteurs interchangeables, application Tauri 2 et Rust sur macOS.

## Essayer

Agrandir une image de test avec deux méthodes. À zoom égal, comparer une bordure oblique et une zone de petits détails, puis ouvrir le dossier de preuves.

## Pour aller plus loin

- [Guide d’origine](README-GUIDE.md)
- [Tutoriel Nodevember de yapitw, modèle éditorial](https://github.com/yapitw/nodevember/blob/main/2026/day02-furniture-v3-corner/tutorial/README.md)
