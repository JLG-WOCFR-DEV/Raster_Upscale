# Livraisons dans la Bibliothèque — AE9.3.2

## Overview

Relevé de l’extension existante, arrêté au 6 septembre 2026. La direction reste celle
de `.impeccable/surfaces/app-src-evidence-librarydeliveryinspector-tsx.md` : retrouver
une livraison locale, identifier sa source, puis revérifier ses fichiers sans nouvelle
inférence. Ce document décrit cette composition seulement ; il ne crée aucune identité.

`DESIGN.md` et `.impeccable/design.json` sont préservés. Leurs observations sur la
feuille d’export ne sont pas réécrites comme des règles générales de Bibliothèque.
Les tokens exécutables restent dans `app/src/tokens.stylex.ts`.

Sources observées : `app/src/App.tsx`, `app/src/styles.ts`,
`app/src/evidence/LibraryDeliveryInspector.tsx`, `app/src/evidence/libraryDeliveries.ts`,
`app/src/upscale/DeliverySetSummary.tsx` et `app/src/upscale/deliverySetStyles.ts`.

## Colors

L’extension réutilise les rôles `canvas`, `raised`, `sunken`, `textPrimary`,
`textSecondary`, `textTertiary`, `lineSubtle`, `lineDefault`, `accentSoft` et `focus`
du tableau et de l’inspecteur. L’action de relecture reprend `accent`, `accentHover`
et `accentActive` ; les erreurs reprennent `failure`. Les états du tableau conservent
les couleurs sémantiques et leur libellé. Les remappages clair/sombre existants
restent la source de vérité, sans nouvelle palette locale.

## Typography

`fontBody` conserve la police système macOS ; `fontData` sert les références et
chemins. Le nom source est le titre de rangée existant (13 px, graisse 550).
La référence secondaire conserve le style de données de rangée (10 px), avec retour
à la ligne autorisé. Cette petite taille héritée est une observation locale,
pas une nouvelle taille recommandée pour les métadonnées du produit.

Dans l’inspecteur, le nom source devient le titre principal existant (18 px,
interligne 1,25). La ligne « Livraison · date · schéma » vient dessous (12 px,
interligne 1,5, `textSecondary`), puis l’identifiant complet et le chemin. Les aides
et le résultat de relecture réutilisent 13 px et un interligne de 1,5 ; les chemins
de fichiers réutilisent 12 px en chasse fixe.

## Layout

La barre de filtres existante accueille « Livraisons » et permet le retour à la
ligne. Le tableau et l’inspecteur conservent leurs zones défilantes. Aucune carte
ou nouvelle navigation n’est ajoutée pour les livraisons.

**The Delivery Reference Rule.** Sous chaque nom source, montrer la date française
avec année, heure et minute, suivie des huit premiers caractères de l’identifiant
après retrait du préfixe `delivery-`. Cette référence visible aide à distinguer les
livraisons répétées ; l’identifiant complet demeure disponible dans l’inspecteur.
Une date absente ou invalide donne « Date inconnue ». La référence accepte la
coupure des chaînes longues et ajoute 4 px en bas de rangée.

**The Source First Rule.** L’inspecteur commence par le nom source, suivi des
métadonnées à 8 px. Le type de preuve est inclus dans cette ligne secondaire.
Les sections conservent leur espacement existant de 16 px vertical et 18 px horizontal.

**The Verification Feedback Rule.** Pendant et après une relecture réussie,
l’élément `output` est un bloc situé à 12 px sous l’action. Il ne se place pas à
côté du bouton. Ce correctif est propre au retour de vérification ; il ne redéfinit
pas les marges de tous les messages d’erreur du produit.

## Elevation & Depth

L’inspecteur reste sur `canvas` et les sections sont séparées par `lineSubtle`.
La sélection du tableau reprend `accentSoft`. Aucune nouvelle ombre, superposition
ou couche d’élévation n’est ajoutée.

## Shapes

Les contrôles, contours de focus et rayons existants sont conservés. Le bouton de
relecture reprend l’action principale partagée, avec la largeur automatique et la
hauteur minimale de 44 px du panneau de livrables.

## Components

`LibraryDeliveryInspector` sépare l’état enregistré de la vérification actuelle.
Le bouton Base UI utilise l’`ActivitySpinner` existant pendant la relecture et reste
désactivé pendant cette opération. Une erreur est affichée avec `role="alert"` ;
l’action permet un nouvel essai. En dehors de l’app native, une aide explique que
la vérification des fichiers locaux nécessite macOS.

La synthèse partagée apparaît après relecture réussie. Elle conserve les noms,
dimensions, chemins et états par fichier. Seuls les éléments réussis avec leur
preuve de livraison proposent « Afficher dans le Finder ». Le texte horodaté
rappelle que les fichiers peuvent changer après vérification. Changer de preuve
ou de racine recrée l’inspecteur et retire la vérification précédente.

Qualification transmise par la revue de finition : verdict **ship**, limité aux
trois correctifs de référence de rangée, de retour de vérification et de hiérarchie
du titre. Captures natives validées dans
`/var/folders/1b/4f6yjccx0wxgjgnjbd0g9f280000gn/T/` :

- `codex-shot-2026-09-06_11-33-38.png` : clair, fenêtre 1320 × 820.
- `codex-shot-2026-09-06_11-34-06.png` : inspection partielle après défilement.
- `codex-shot-2026-09-06_11-34-45.png` : sombre, fenêtre 960 × 640.

Ces captures sont des preuves de revue temporaires, pas des assets distribués.
Aucun raster, asset ou traitement d’image nouveau n’est introduit.
Le gate final du 6 septembre passe avec 121 tests Vitest, 53 tests Rust et 734 tests Python
(deux skips autorisés, couverture 83,12 %) ; les 16 tests E2E existants passent aussi.
La première exécution interrompue par le système n’est pas comptée comme passante.
Cela ne constitue pas une qualification de release.
Linux, Intel et la notarisation ne sont pas qualifiés par cette revue.

## Do's and Don'ts

- Do conserver les rôles de thème existants et la synthèse de reçu partagée.
- Do distinguer l’état enregistré de la relecture actuelle dans le texte visible.
- Do garder l’identifiant complet et les chemins accessibles dans l’inspecteur.
- Don't transformer la petite taille héritée des références en règle générale.
- Don't promouvoir les compositions locales ou le verdict ciblé en qualification globale.

Non canonisés : les petites métadonnées héritées et les compositions d’autres
types de preuve, qui dépassent les trois correctifs revus. Aucun nouveau style
de surtitre n’est introduit pour les livraisons.
