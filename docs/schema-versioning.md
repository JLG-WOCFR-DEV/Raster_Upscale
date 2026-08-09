# Versioning des schémas

Les preuves canoniques ont chacune leur propre contrat. Depuis la v2 :

| Document | Discriminant | Schéma exporté |
| --- | --- | --- |
| `run.json` | `document_type: run` | `schemas/run-record-v2.schema.json` |
| `session.json` | `document_type: benchmark-session` | `schemas/benchmark-session-v2.schema.json` |
| `evidence-manifest.json` | `document_type: evidence-bundle` | `schemas/evidence-bundle-v2.schema.json` |

Les enveloppes et événements de la CLI utilisent un contrat indépendant v1, documenté dans
[machine-contract.md](machine-contract.md), avec leurs propres JSON Schemas.

Les writers publient uniquement la version courante. Les readers acceptent les fixtures v1,
les migrent en mémoire par étapes déterministes, puis appliquent le modèle strict v2. Ils ne
réécrivent jamais le fichier ou le ZIP source. Une version future inconnue échoue explicitement
au lieu d'être interprétée par approximation.

## Politique d'évolution

- Un champ ne change jamais de sens dans une version existante.
- Une information connue n'est pas supprimée pendant une migration ; les nouveaux champs sont
  dérivés sans heuristique ou reçoivent une valeur explicite `null`/`unverified`.
- Tout champ nouvellement émis, renommé ou restructuré déclenche une nouvelle version, car les
  modèles et consommateurs stricts refusent les champs inconnus.
- Chaque saut `vN → vN+1` est une fonction pure, possède une fixture golden de la version source
  et refuse de deviner lorsqu'une donnée obligatoire manque.
- Corpus, campagnes, manifestes modèle, évaluations et protocole worker évoluent séparément ; la
  version 2 des preuves ne modifie pas leurs contrats v1.
- Les migrations servent à lire et comparer l'historique. Elles ne requalifient ni précision,
  provenance, déterminisme, ni résultat scientifique.

La migration v1 → v2 ajoute le discriminant de document. Pour les runs et sessions, elle rend
aussi explicites `requested_dtype`, `actual_dtype`, `precision_status` et `model_security` avec
des valeurs conservatrices lorsque la preuve historique ne les contient pas.

## Export et contrôle de dérive

Régénérer les JSON Schemas après une modification intentionnelle :

```bash
python scripts/export_json_schemas.py --output schemas
pytest tests/test_schema_migrations.py
```

Le test compare les schémas générés aux fichiers versionnés et relit les trois fixtures v1. Une
différence non régénérée ou une rupture de migration fait échouer la CI.
