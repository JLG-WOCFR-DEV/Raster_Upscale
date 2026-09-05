---
version: 1
slug: "app-src-upscale-deliverysetaction-tsx"
primary_target: "app/src/upscale/DeliverySetAction.tsx"
related_targets: ["app/src/upscale/UpscaleSettings.tsx"]
---

# Exports multiples du résultat

Mode : Operate. Extension du résultat mono-image existant, sans nouvelle navigation ni identité.
L’utilisateur prépare 1–8 livrables, vérifie les chemins et confirme. Les échecs partiels,
l’annulation et la réouverture des reçus ne doivent masquer ni les fichiers réussis ni les limites.

## Direction contract

THESIS: Exporter plusieurs tailles et formats depuis le master conservé, sans refaire l’IA.
Refuser la duplication des réglages de moteur et les nouveaux tableaux de bord.

OWN-WORLD: Graphite/cuivre, thèmes existants, police système, StyleX et Base UI inchangés.

STORY: Ajouter des livrables, choisir leur dossier, vérifier les noms exacts, confirmer,
puis retrouver les fichiers et les preuves partielles ou complètes.

FIRST VIEWPORT: Feuille centrée sur le résultat, source et limites en tête, liste compacte
de livrables avec un éditeur ouvert, destination et action de vérification accessibles.
La confirmation remplace l’éditeur par les chemins et dimensions réellement planifiés.

FORM: Extension contextuelle code-led du bloc résultat ; seed non applicable à cette extension
précise. Signature : les noms confirmés restent visibles pendant et après la livraison.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
