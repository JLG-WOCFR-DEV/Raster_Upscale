# Raster Upscale Evidence · macOS U0

Viewer Tauri 2 expérimental et strictement en lecture seule. Il inventorie les preuves
locales Raster Upscale, affiche les faits enregistrés et prévisualise les artefacts image
déclarés. Il ne lance aucun moteur, ne recommande aucun modèle et ne contacte aucun service.

## Prérequis macOS

- Node.js et npm ;
- Rust stable ;
- Xcode Command Line Tools.

## Développement local

```bash
npm install
npm run typegen
npm run check
npm run test:e2e
npm run tauri dev
```

Le navigateur Vite charge une fixture committée. La fenêtre Tauri utilise le dialogue système
pour accorder une racine réelle. Seules les permissions filesystem de lecture sont présentes
dans `src-tauri/capabilities/main.json`.

## Build macOS non signé

```bash
npm run tauri:build
```

Le build alpha produit une application `.app` locale. Signature, notarisation, exécution de
jobs, gestion de modèles et recommandations restent hors de cette tranche.

Le source gate racine `scripts/check-local.sh` rejoue le contrôle frontend, `cargo check` et
`cargo test`. Le bundle complet reste une vérification macOS explicite avec `npm run tauri:build`.

## Contrats

`npm run typegen` génère les types TypeScript depuis les JSON Schemas suivis du dépôt.
`npm run typegen:check` refuse toute dérive. Le lecteur accepte les versions historiques
documentées et refuse les versions futures inconnues.
