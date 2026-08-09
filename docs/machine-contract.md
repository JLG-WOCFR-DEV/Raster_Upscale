# Contrat machine

La sortie machine ne réutilise jamais le texte destiné à un humain. Deux transports sont
définis, chacun en JSON compact UTF-8 et terminé par un saut de ligne.

## Résultat final

Une commande courte répond par une unique enveloppe :

```json
{"schema_version":1,"command":"version","status":"succeeded","result":{"version":"0.5.0"},"warnings":[],"error":null}
```

Les clés racine sont stables : `schema_version`, `command`, `status`, `result`, `warnings` et
`error`. `status` vaut `succeeded`, `partial` ou `failed`. Un échec contient obligatoirement
une erreur structurée `{code, message, details, retryable}` ; les warnings utilisent aussi un
code stable. Les diagnostics humains vont sur stderr et ne sont jamais concaténés à stdout.

## Événements JSONL

Une opération longue émet une suite discriminée par `event` :

```text
started → progress* → artifact* / warning* → completed | failed
```

Chaque ligne porte `command`, `operation_id`, `sequence` monotone, `emitted_at`, et
éventuellement `phase`/`message`. Les payloads propres à l'événement sont :

- `progress`: `{current, total, unit}` ;
- `artifact`: `{name, path, sha256, media_type}` ;
- `warning`: warning structuré ;
- `completed`: résultat final ;
- `failed`: erreur structurée.

Après `completed` ou `failed`, toute nouvelle émission est refusée. En mode événements, le
terminal contient le résultat : une seconde enveloppe finale n'est pas ajoutée au même flux.
Les timestamps ne servent pas d'identité reproductible ; `operation_id` et `sequence` servent
uniquement à corréler le transport.

## Versions et schémas

Le contrat machine a sa propre version 1, distincte des preuves run/session v2 et du protocole
worker. Les schémas publics sont :

- `schemas/machine-result-v1.schema.json` ;
- `schemas/machine-event-v1.schema.json`.

Ils sont régénérés avec `scripts/export_json_schemas.py` et contrôlés en CI. Le câblage des
commandes CLI est progressif ; les codes de sortie uniformes relèvent d'A4.

## Commandes raccordées

Les commandes suivantes produisent l'enveloppe finale avec `--json` :

| Commande | `command` |
| --- | --- |
| `version` | `version` |
| `models list` | `models.list` |
| `models show` | `models.show` |
| `run` | `run` |
| `benchmark run` | `benchmark.run` |
| `evaluation summarize` | `evaluation.summarize` |
| `campaign run` | `campaign.run` |
| `judge run` | `judge.run` |

Exemple :

```bash
raster-upscale models list --json | jq '.result.models[] | {id, runtime_available}'
raster-upscale benchmark run --corpus corpus.json --model lanczos --json > result.json
```

Une session benchmark terminée avec certains cases en échec répond `partial` et conserve les
compteurs `succeeded`/`failed`. Le texte tabulaire historique reste identique sans `--json`.
