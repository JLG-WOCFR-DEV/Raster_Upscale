---
name: Raster Upscale
description: Système graphite et cuivre existant, observé dans le panneau de livrables macOS.
colors:
  accent: "#9b654c"
  accent-hover: "#87543d"
  accent-active: "#704331"
  action-text: "#fffaf5"
  canvas: "#f5f2ec"
  overlay: "#fffdf9"
  sunken: "#e6e0d7"
  text-primary: "#27231f"
  text-secondary: "#676057"
  line-subtle: "rgba(48, 40, 32, 0.08)"
  line-default: "rgba(48, 40, 32, 0.14)"
  line-strong: "rgba(48, 40, 32, 0.28)"
  focus: "#a86c51"
  warning: "#946b1f"
  failure: "#a1483f"
  dark-accent: "#c48a6d"
  dark-accent-hover: "#d19a7f"
  dark-accent-active: "#dda98e"
  dark-canvas: "#1d1b18"
  dark-overlay: "#2b2722"
  dark-sunken: "#171512"
  dark-text-primary: "#f2ede5"
  dark-text-secondary: "#bdb4a9"
  dark-line-subtle: "rgba(255, 246, 235, 0.07)"
  dark-line-default: "rgba(255, 246, 235, 0.13)"
  dark-line-strong: "rgba(255, 246, 235, 0.27)"
  dark-focus: "#d49b7e"
  dark-warning: "#d2a855"
  dark-failure: "#dc837a"
typography:
  body:
    fontFamily: '-apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif'
    fontSize: "15px"
  supporting:
    fontFamily: '-apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif'
    fontSize: "13px"
    lineHeight: 1.5
  input:
    fontFamily: '-apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif'
    fontSize: "16px"
  data:
    fontFamily: 'ui-monospace, "SFMono-Regular", Menlo, monospace'
    fontSize: "12px"
    lineHeight: 1.5
  action-primary:
    fontFamily: '-apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif'
    fontSize: "13px"
    fontWeight: 680
  action-secondary:
    fontFamily: '-apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif'
    fontSize: "12px"
    fontWeight: 620
rounded:
  field: "6px"
  action-secondary: "7px"
  action-primary: "8px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "24px"
components:
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.action-text}"
    typography: "{typography.action-primary}"
    rounded: "{rounded.action-primary}"
    padding: "0 15px"
  button-primary-hover:
    backgroundColor: "{colors.accent-hover}"
  button-primary-active:
    backgroundColor: "{colors.accent-active}"
  button-secondary:
    backgroundColor: "{colors.canvas}"
    textColor: "{colors.text-primary}"
    typography: "{typography.action-secondary}"
    rounded: "{rounded.action-secondary}"
    padding: "0 12px"
  input:
    backgroundColor: "{colors.sunken}"
    textColor: "{colors.text-primary}"
    typography: "{typography.input}"
    rounded: "{rounded.field}"
    padding: "8px 12px"
  row-toggle:
    textColor: "{colors.text-primary}"
    typography: "{typography.body}"
    rounded: "{rounded.field}"
    padding: "8px"
---

# Design System: Raster Upscale

## Overview

Ce relevé décrit le système graphite/cuivre déjà utilisé par le panneau de livrables
et ses contrôles partagés. Il conserve les décisions de `.ui-craft/brief.md` et
`.ui-craft/tokens.md`, sans proposer de nouvelle identité ni de métaphore créative.

La densité sert une opération locale : champs lisibles, action principale identifiable,
chemins inspectables et états exprimés en texte. Les observations de composition
restent limitées à ce panneau ; elles ne prescrivent pas toutes les surfaces du produit.

**Key Characteristics:**

- Neutres chauds et accent cuivre sémantique.
- Texte système macOS et données en chasse fixe.
- Contrôles explicites, détails progressifs et résultats traçables.

Sources : `app/src/tokens.stylex.ts`, `app/src/upscale/deliverySetStyles.ts`,
`DeliverySetAction.tsx`, `DeliverySetEditor.tsx`, `DeliverySetSummary.tsx`,
`upscaleStyles.ts` et `OutputGeometryControls.tsx` dans le même dossier upscale.
Le frontmatter est un sous-ensemble extrait ; les tokens StyleX restent la source
exécutable. Les clés préfixées `dark-` décrivent leur remappage sombre, sans nouvelle palette.
La composition détaillée appartient à
`.impeccable/surfaces/app-src-upscale-deliverysetaction-tsx.md` et
`.ui-craft/surfaces/multiple-deliveries.md`. Ce relevé ne vaut pas qualification de release.

## Colors

Le cuivre distingue l’action principale et le focus au sein de neutres chauds.
Les surfaces canvas, overlay et sunken séparent le fond, la feuille et les champs.
Les lignes translucides structurent les rangées sans ajouter de cartes à chaque livrable.
Le texte secondaire porte les dimensions, aides et métadonnées ; warning et failure
accompagnent des messages explicites. La confirmation de création demeure textuelle.

**The Semantic Theme Rule.** Dans les contrôles documentés, réutiliser les rôles
StyleX et leur remappage de thème pour préserver les relations fond, texte et état.

## Typography

La police système sert l’interface macOS ; la chasse fixe sert les chemins. Aucun
rôle de présentation ou de titre marketing n’est défini ici. Dans cette feuille,
le titre est à 18 px, graisse 650, approche −0,02 em ; il reste une observation locale.
Les aides réutilisent supporting, les états et boutons de rangée body, et les chemins data.
Les champs de nom, qualité et sélection utilisent input ; les champs numériques de
géométrie partagés restent à 15 px avec chiffres tabulaires. Les métadonnées de résultat
utilisent également des chiffres tabulaires. Ces tailles observées ne forment pas une
nouvelle échelle globale.

## Layout

La feuille observée est centrée, limitée à `min(760px, 100%)`, avec en-tête et pied
non rétractables et contenu central défilant. Sa hauteur maximale est
`calc(100dvh - 48px)` ; à 680 px ou moins, les marges externes passent de 24 à 8 px
et la hauteur maximale devient `calc(100dvh - 16px)`. Le pied autorise le retour
des actions à la ligne. Ce seuil CSS n’atteste ni d’une interface mobile qualifiée
ni d’une validation à la fenêtre native minimale de 960 × 640.

Les espacements extraits rythment champs, groupes et rangées. Les champs et actions
du panneau ont une hauteur minimale de 44 px ; l’action principale partagée a une
base de 48 px, ramenée à 44 px dans cette feuille. Les noms et chemins de la synthèse
acceptent la coupure des chaînes sans espace avec `overflow-wrap: anywhere`.

## Elevation & Depth

Les champs sont en retrait tonal et les rangées séparées par une ligne subtile.
Le système partagé possède une ombre raised douce en clair et une arête lumineuse
en sombre ; leurs valeurs exactes sont dans le sidecar. La feuille de livrables
emploie sa propre ombre diffuse et un fond assombri, sans flou. Ces valeurs locales
restent dans `deliverySetStyles.ts`, sans devenir un niveau d’élévation global.

## Shapes

Les champs et boutons de rangée reprennent field ; les actions héritent des rayons
distincts action-primary et action-secondary. La feuille observée a des coins de
14 px. Les contrôles bordés utilisent un trait de 1 px ; les rangées restent ouvertes.
Ne pas uniformiser les rayons sous prétexte de compléter ce relevé.

## Components

Les boutons principaux réutilisent le cuivre et ses états hover/active ; le focus
visible porte un contour de 3 px décalé de 3 px. Leur transition de 100 ms concerne
le fond et le déplacement actif de 1 px ; la préférence de mouvement réduit retire
ce déplacement et la transition. Les actions secondaires restent neutres, avec
un contour de focus de 2 px décalé de 2 px et une bordure renforcée au survol précis.

Les champs en retrait portent leurs libellés, erreurs contextuelles et contour de
focus de 2 px décalé de 2 px. Le bouton de rangée ouvre l’éditeur et adopte le fond
sunken au survol. Le sélecteur conserve un chevron SVG, distinct de son libellé.
La navigation générale et les composants absents de cette feuille ne sont pas recensés.

**The Recorded Result Rule.** Dans la synthèse des livrables, maintenir le nom,
les dimensions, le chemin et l’état textuel de chaque fichier ; une erreur de relecture
reste visible et ne doit pas être présentée comme une création vérifiée.

La feuille met d’abord le focus sur son titre, puis le restitue au déclencheur à
la fermeture. Vérification, confirmation et reçu partagent la même structure.
Les aperçus HTML du sidecar illustrent les styles en thème clair ; ils ne remplacent
ni les composants React/Base UI ni leurs comportements et leur qualification native.

## Do's and Don'ts

- Do réutiliser les tokens sémantiques et les contrôles partagés dans ce panneau.
- Do conserver les chemins complets et les états textuels dans la synthèse.
- Do laisser les noms longs revenir à la ligne et préserver les contours de focus.
- Don't transformer la composition de cette feuille en règle pour toute l’application.
- Don't exprimer un état de fichier par la couleur seule.
- Don't déduire une qualification native de ces valeurs CSS ou des aperçus statiques.
