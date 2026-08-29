# Raster Upscale · macOS U1

Application Tauri 2 locale pour agrandir une image depuis un Mac sans passer par le terminal.
L’écran principal accepte un glisser-déposer, prépare une sortie 2× ou 4× avec Lanczos CPU,
annonce son nom et ses dimensions, livre en PNG/JPEG/WebP/TIFF, affiche l’avant/après et conserve
le journal de preuve. Le viewer U0 reste disponible pour
inventorier les sessions, jobs et workspaces locaux. Aucun service réseau n’est contacté.

## Prérequis macOS

- Node.js et npm ;
- Rust stable ;
- Xcode Command Line Tools ;
- l’environnement Python du dépôt, préparé dans `../.venv`.

## Développement local

```bash
npm install
npm run typegen
npm run check
npm run test:e2e
npm run tauri dev
```

Le navigateur Vite valide l’état vide, la préparation d’une fixture et le viewer sans lancer
de processus. La fenêtre Tauri utilise les dialogues système pour choisir l’image et la
destination. Le backend Rust appelle `python -m raster_upscale batch run` avec des arguments fixes
et parse uniquement l’enveloppe JSON machine ; il ne passe jamais par un shell. Le fichier nommé
est écrit directement dans le dossier choisi, tandis que les preuves restent associées dans
`.raster-upscale-evidence`. Un conflit ajoute un suffixe numérique au lieu d’écraser.

## Build macOS non signé

```bash
npm run tauri:build
```

Le build alpha produit `Raster Upscale.app`. Signature, notarisation, sidecar Python portable,
queue annulable et moteur neural MLX restent hors de cette tranche.

Le source gate racine `scripts/check-local.sh` rejoue le contrôle frontend, `cargo check` et
`cargo test`. Le bundle complet reste une vérification macOS explicite avec `npm run tauri:build`.

## Contrats

`npm run typegen` génère les types TypeScript depuis les JSON Schemas suivis du dépôt.
`npm run typegen:check` refuse toute dérive. Le lecteur accepte les versions historiques
documentées et refuse les versions futures inconnues.

Le pont d’upscale renvoie un résultat typé contenant la sortie livrée, ses dimensions, son poids,
son format, son état de vérification, le runtime résolu, la durée, les métriques et le journal.
`cargo test` exécute aussi la vraie lane Lanczos et sa livraison sur une fixture quand le `.venv`
du projet est disponible.
