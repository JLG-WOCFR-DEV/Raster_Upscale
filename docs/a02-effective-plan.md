# A02 — Plan effectif, reprise et transport

Remise pour G05–G07, G10 et G13. Schéma batch **v7** inchangé ; **v8 refusée**.
`plan_hash` reste l’empreinte d’**enveloppe**.

## Trois identités, un hash

| Identité | Où | Change `plan_hash` ? |
| --- | --- | --- |
| Enveloppe | `plan.intent` : modèle, géométrie, format et paramètres du **lot** | Oui |
| Traitement | `item.execution` : modèle, paramètres, `geometry_request` effectifs | Non (overlay) |
| Livraison | `delivery_spec`, `relative_output`, `destination` de l’item | Non (overlay) |

Les `item_id` (A01) et l’ordre d’exécution sont distincts de ces trois identités.
`--item-order` réordonne `record.items` hors empreinte.

## Avant le journal

`materialize_effective_record` applique les overlays, valide les paramètres,
l’alpha/format et les collisions de noms, **puis** seulement le runner écrit
`batch.json`. Un dry-run JSON expose :

- `plan` — enveloppe, `plan_hash` inchangé
- `effective_items` — dimensions, noms, formats et moteurs **effectifs**
- `item_order` — permutation demandée, sinon l’ordre d’identité

Exemples :

- overlay `scale=4` sur une enveloppe ×2 : `plan.intent` reste 16×12,
  `effective_items` annonce 32×24, le fichier livré fait 32×24
- overlay JPEG : `relative_output` d’enveloppe reste `.png`,
  l’item effectif et le livrable sont `.jpg`
- `sharpening=999` ou alpha→JPEG : exit 2, **pas** de `batch.json`

## Reprise

Une reprise n’est pas une édition. CLI et runner refusent `--item-*` et
`--item-order`. Les overlays déjà figés dans `batch.json` sont relus tels quels.
Les succès non concernés restent réutilisés. Changer l’identité de traitement
d’un item n’invalide que cet item.

## Lecture Rust (B02)

`effective_item_delivery_format` compare le livrable au `delivery_spec` **d’item**
s’il est présent, sinon au format du lot (héritage v6/v7). Ne pas supprimer la
vérification.

## Transport 200 (B07)

Le pont desktop compte argv + overlays. Si le total dépasse **1024** arguments
(y compris 8 flags de fin), il écrit
`evidence_root/.item-contract-{nonce}.json` (`schema_version: 1`, ≤ **256 KiB**,
≤ 800 overlays, ordre ≤ 200) et passe `--item-contract`. Sinon, argv classique
`--item-param` / `--item-geometry` / `--item-format` / `--item-model` /
`--item-order`. `--item-contract` est exclusif des flags `--item-*`.
Le contrôleur refuse toujours plus de 1024 arguments.

## Interfaces stables

- Python : `materialize_effective_record`, `serialize_effective_items`,
  `DesktopItemContract` / `load_item_contract`
- CLI : `batch run --dry-run --json` + `--item-contract`
- Rust : `write_desktop_item_contract`, `desktop_batch_needs_item_contract`
