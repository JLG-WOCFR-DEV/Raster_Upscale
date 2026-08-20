# Alpha macOS U0 — viewer local en lecture seule

Statut : **accepté pour implémentation le 20 août 2026**. Cette tranche applique
l’amendement §7.1 de la roadmap. Elle ne ferme aucun gate scientifique ou matériel.

## Objectif

Livrer un premier shell Tauri 2 visible sur macOS qui inspecte les preuves locales sans
lancer le CLI Python, sans modifier les répertoires sélectionnés et sans réseau.

## Écrans

### Sessions

- sélection d’une racine locale par le dialogue système macOS ;
- inventaire borné des `session.json`, `run.json`, `batch.json`, `job.json` et
  `workspace.json` reconnus ;
- filtres par type et statut, avec chemin relatif et version de schéma visibles ;
- versions futures inconnues refusées avec un diagnostic, jamais interprétées au mieux.

### Session

- identité, date, moteur, device et dtype enregistrés ;
- métriques brutes regroupées par axe quand le record les expose ;
- artefacts déclarés, prévisualisation des images confinée à la racine choisie ;
- aucun score composite, badge qualité ou recommandation.

### Compare

- liste des workspaces de comparaison détectés ;
- rappel permanent : qualité des sorties seulement entre devices différents ;
- ouverture du viewer HTML existant reportée tant qu’un protocole d’asset local Tauri
  suffisamment confiné n’est pas validé. Le fichier et sa présence restent inspectables.

### Jobs

- lecture des journaux et de leurs transitions ;
- état, révision et horodatage visibles ;
- aucune action de lancement, annulation, reprise ou retry.

## Frontière de sécurité

- le dialogue système Tauri autorise dynamiquement et récursivement la seule racine choisie ;
- la capability du webview n’expose que `readDir`, `stat`, `readTextFile` et `readFile` ;
- les lectures suivantes n’acceptent que des chemins relatifs, canonisés puis vérifiés sous
  cette racine ;
- JSON limité à 8 Mio, image limitée à 24 Mio, nombre de fichiers et profondeur de scan bornés ;
- suffixes de preuves et formats d’images allowlistés ; symlinks hors racine refusés ;
- CSP locale stricte, aucune API HTTP, télémétrie ou ressource CDN.

## États de l’interface

- vide : aucune racine sélectionnée ;
- chargement : géométrie stable et annonce `aria-live` ;
- partiel : records valides affichés avec avertissements de scan ;
- erreur : message actionnable, chemin non divulgué au-delà de la racine choisie ;
- succès : inventaire triable, détail sélectionné et compteur par type.

## Design

- composition « Command » : navigation teintée, barre de contexte, table dominante et
  inspecteur latéral ;
- graphite chaud, accent cuivre discret, typographie système macOS ;
- clair/sombre natif, focus visible, cibles de 44 px, `prefers-reduced-motion` ;
- signature : indicateur actif vertical évoquant une tranche d’image ;
- badge `expérimental · lecture seule` permanent.

## Critères de sortie

- build React/Vite et tests frontend verts ;
- tests TypeScript du confinement, des limites et des versions futures verts ;
- `cargo test` et `cargo check` verts pour le shell Rust minimal ;
- test navigateur sur fixture committée sans poids ;
- `npm run tauri build` passe sur macOS sans signature ;
- aucun changement dans la racine inspectée pendant les tests d’intégration.
