---
version: 1
slug: "app-src-evidence-librarydeliveryinspector-tsx"
primary_target: "app/src/evidence/LibraryDeliveryInspector.tsx"
related_targets: ["app/src/App.tsx"]
---

# Livraisons dans la Bibliothèque

Mode : Operate. Extension du tableau et de l’inspecteur existants, sans nouvelle identité.

THESIS: Retrouver les livraisons dans une racine choisie, puis vérifier leurs fichiers
sans rouvrir le traitement d’origine ni lancer une inférence.

OWN-WORLD: Conserver le système graphite/cuivre, police système, tableau, inspecteur,
tokens StyleX, contrôles Base UI et ActivitySpinner existants.

STORY: Choisir une racine, filtrer Livraisons, identifier image/état/nombre, sélectionner,
revérifier le reçu, ouvrir uniquement les fichiers dont la preuve vient d’être vérifiée.

FIRST VIEWPORT: Le filtre Livraisons rejoint la barre existante qui accepte le retour
à la ligne. L’inspecteur distingue l’état enregistré de la vérification actuelle.
Le bouton de vérification précède les chemins ; erreur et nouvel essai restent visibles.

FORM: Extension contextuelle code-led, seed non applicable. Aucun nouveau raster.
Signature : mêmes chemins et états par fichier que le panneau d’export, sans promesse
de vérification tant que l’inspection native n’a pas réussi.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review,
the verdict, DESIGN.md, and every shipping raster carrying its provenance.
