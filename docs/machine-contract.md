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
éventuellement `phase`/`message`. Les payloads propres à l'événement courant v2 sont :

- `progress`: `{current, total, unit, elapsed_seconds, phase_elapsed_seconds,
  eta_seconds, eta_is_estimate}` ;
- `artifact`: `{name, path, sha256, media_type}` ;
- `warning`: warning structuré ;
- `completed`: résultat final ;
- `failed`: erreur structurée.

Après `completed` ou `failed`, toute nouvelle émission est refusée. En mode événements, le
terminal contient le résultat : une seconde enveloppe finale n'est pas ajoutée au même flux.
Les timestamps ne servent pas d'identité reproductible ; `operation_id` et `sequence` servent
uniquement à corréler le transport.

## Versions et schémas

L'enveloppe finale reste en version 1. Les événements courants sont en version 2 : cette
évolution ajoute les durées et l'ETA sans changer le sens des événements v1. Le lecteur v1
reste publié pour les flux historiques ; un consommateur strict choisit explicitement la
version qu'il accepte. Les schémas publics sont :

- `schemas/machine-result-v1.schema.json` ;
- `schemas/machine-event-v1.schema.json` (historique) ;
- `schemas/machine-event-v2.schema.json` (courant) ;
- `schemas/desktop-controller-command-v1.schema.json` ;
- `schemas/desktop-controller-event-v1.schema.json` ;
- `schemas/desktop-execution-request-v1.schema.json` ;
- `schemas/desktop-execution-response-v1.schema.json` ;
- `schemas/model-readiness-v1.schema.json` (objet `readiness` des commandes modèles) ;
- `schemas/job-journal-v1.schema.json` ;
- `schemas/user-batch-v1.schema.json` (historique) ;
- `schemas/user-batch-v2.schema.json` (historique) ;
- `schemas/user-batch-v4.schema.json` (historique) ;
- `schemas/user-batch-v5.schema.json` (historique), `schemas/user-batch-v6.schema.json` (historique), `schemas/user-batch-v7.schema.json` (courant) ;
- `schemas/upscale-recipe-v1.schema.json`.

Ils sont régénérés avec `scripts/export_json_schemas.py` et contrôlés par
`scripts/check-local.sh`. Le câblage des commandes CLI est progressif ; les codes de sortie
uniformes relèvent d'A4.

## Contrôleur desktop local

L’app macOS ouvre un processus persistant avec l’argument fixe
`-m raster_upscale.desktop.controller`, sans shell. Le premier message doit être un handshake
`hello` v1 qui concorde avec le PID enfant, la version du cœur, les capacités `ping`, `execute`,
`pause`, `cancel` et `shutdown`, une limite de 64 Kio par ligne, 1 Mio par requête d’exécution et
8 Mio par réponse. Tauri n’accepte l’état actif qu’après un `ping` corrélé par
`request_id` ; tout champ supplémentaire, version inconnue, réponse trop longue, timeout ou arrêt
empoisonne cette génération.

Les lignes IPC d’exécution ne transportent que `request_id` et `operation_id`. La requête complète
vit dans le dossier privé de l’app, avec permissions `0700`/`0600`, sous un nom dérivé de
`request_id` ; elle accepte uniquement la forme `batch run`, 1 à 200 chemins absolus, les options
explicitement listées (dont `--item-param`, `--item-geometry`, `--item-format` et `--item-model` répétables, hors empreinte de plan), jusqu’à 1024
arguments et cinq variables hors ligne au maximum. Le contrôleur supprime la requête
après validation, lance un seul worker à la fois, relaie seulement les événements machine
`started`/`progress`, puis publie atomiquement une réponse bornée. Rust vérifie chaque événement,
lit la réponse typée et la supprime avant de rendre le résultat à l’app. Le PID du worker sert
uniquement au contrôle local pause/annulation et ne franchit jamais le contrat frontend.

L’environnement du contrôleur est vidé puis reconstruit avec `PATH`, `PYTHONUTF8`,
`PYTHONUNBUFFERED` et `PYTHONDONTWRITEBYTECODE`. Le worker reçoit le même socle et seulement les
variables MFLUX/hors ligne allowlistées. Lorsqu’une génération disparaît, la prochaine sonde la
remplace, refait le handshake et publie seulement un état codé de récupération. Sur Unix, le
contrôleur possède un groupe de processus dédié afin que sa récupération ou sa fermeture récolte
aussi un worker éventuel.

Dans le paquet macOS, l’interpréteur est un sidecar PyInstaller propre à l’architecture, placé à
côté de l’exécutable Tauri et sélectionné avant les runtimes de développement. Son point d’entrée
refuse toute forme autre que `-m raster_upscale` et
`-m raster_upscale.desktop.controller`. Le build vérifie une exécution Lanczos complète via ce
contrôleur figé, sans `.venv`, puis l’arrêt typé. Les environnements de recherche optionnels, dont
MLX, restent externes au sidecar produit.

## Commandes raccordées

Les commandes suivantes produisent l'enveloppe finale avec `--json` :

| Commande | `command` |
| --- | --- |
| `version` | `version` |
| `models list` | `models.list` |
| `models show` | `models.show` |
| `run` | `run` |
| `batch run` | `batch.run` |
| `recipe export` | `recipe.export` |
| `recipe validate` | `recipe.validate` |
| `benchmark run` | `benchmark.run` |
| `evaluation summarize` | `evaluation.summarize` |
| `campaign run` | `campaign.run` |
| `campaign judge` | `campaign.judge` |
| `judge run` | `judge.run` |

Exemple :

```bash
raster-upscale models list --json | jq '.result.models[] | {id, readiness}'
raster-upscale benchmark run --corpus corpus.json --model lanczos --json > result.json
```

`models list --json` et `models show --json` exposent un objet `readiness` versionné. Il
sépare l'état d'installation et de vérification, la disponibilité du runtime, les licences
du code et de chaque rôle d'asset, le format de sérialisation, la confiance, la taille du
cache et l'espace libre. La vérification rapide repose sur un reçu lié à la taille et au
timestamp du fichier ; le chemin d'exécution recalcule toujours le SHA-256 complet des
assets requis.

Une session benchmark terminée avec certains cases en échec répond `partial` et conserve les
compteurs `succeeded`/`failed`. Le texte tabulaire historique reste identique sans `--json`.

## Progression humaine et transport local

Les opérations longues `run`, `batch run`, `benchmark run`, `campaign run`, `campaign judge` et `judge run`
acceptent `--progress auto|plain|jsonl|off`. `auto` écrit sur stderr uniquement sur un terminal
interactif ; il reste silencieux lorsqu'une sortie est redirigée ou quand `--json` est actif.
`plain` force un journal ligne par ligne sur stderr, y compris avec `--json`, sans polluer le
payload stdout. `jsonl` réserve stderr aux événements machine v2 et conserve stdout pour
l'enveloppe de résultat finale ; les sous-opérations sont rattachées à une identité de transport
unique sans relâcher le contrôle d'identité strict des reporters métier. `off` désactive le reporter.

Chaque phase publie le temps écoulé. L'ETA n'apparaît qu'après au moins deux unités terminées,
porte `eta_is_estimate: true` et n'est jamais présentée comme une échéance. Les phases de
chargement modèle sont annoncées avant l'appel potentiellement long, même lorsqu'aucune ETA
fiable n'est encore calculable.

## Reprise déterministe

`batch run`, `benchmark run`, `campaign run`, `campaign judge` et `judge run` exposent
`--resume`, `--rerun-failed` et `--retry N`. Pour un benchmark, `--resume` vise le dossier de
session ; pour un batch, il vise son dossier de preuves ; pour une campagne ou des juges, il vise le `job.json` publié par la première
tentative. Une reprise conserve le même `plan_hash` et refuse toute divergence d'entrée,
de paramètres, de destination ou de protocole avec le code de configuration `2`.

Les résultats JSON de benchmark et de juge ajoutent `resumed` et `attempts`. Une campagne
place ces champs dans son rapport `benchmarks`. Les événements de progression comptent les
unités vérifiées et réutilisées comme terminées ; stdout reste réservé à l'enveloppe machine.
Un résultat n'est réutilisé qu'après contrôle de ses hashes documentés.

## Codes de sortie et erreurs

La taxonomie CLI est indépendante du domaine :

| Code | Sens | Exemples |
| --- | --- | --- |
| `0` | succès total | résultat `succeeded` |
| `1` | exécution échouée ou partielle | worker en échec, preuve invalide, certains cases/juges en échec |
| `2` | usage ou configuration | option invalide, manifeste/asset manquant, campagne non exécutable |
| `130` | interruption utilisateur propre | premier SIGINT traité, journal `interrupted`, reprise possible |

Click/Typer produit déjà le code 2 lorsqu'il refuse les arguments avant d'appeler une commande.
Pour les commandes raccordées à `--json`, une erreur applicative produit une enveloppe `failed`
avec un code stable ; une exécution qui a conservé des résultats utiles produit `partial`, puis
quitte avec 1.

Codes structurés initiaux : `models.not-found`, `run.configuration`, `run.execution`,
`batch.configuration`, `batch.execution`,
`recipe.configuration`, `recipe.invalid`,
`benchmark.configuration`, `benchmark.execution`, `evaluation.configuration`,
`campaign.configuration`, `campaign.judge-configuration`,
`campaign.no-successful-sessions` et `judge.selection`. Leur message peut être amélioré ou
traduit ; le code et la classe de sortie restent stables dans la version 1 du contrat.
Les commandes longues ajoutent `run.interrupted`, `benchmark.run.interrupted`,
`campaign.run.interrupted`, `campaign.judge.interrupted` et `judge.run.interrupted` ; ces
erreurs ont toujours `retryable: true` et peuvent inclure le chemin du run, de la session ou
les résultats déjà publiés.
