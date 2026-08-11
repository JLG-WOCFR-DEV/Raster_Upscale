# Journaux de jobs

`run`, `batch run`, `benchmark run`, `campaign run`, `campaign judge` et `judge run` créent un
`job.json` versionné dès que leur préflight a réussi et avant l'exécution coûteuse. Le
journal est la source d'état durable
destinée à la reprise ; `run.json` et `session.json` restent les preuves scientifiques de
leurs résultats.

## Identité

Le fingerprint SHA-256 lie ensemble :

- la version de Raster_Upscale ;
- la commande et le `plan_hash` du préflight ;
- les hashes d'entrée, de corpus, de manifeste et d'assets ;
- pour un batch, le hash de recette, son intention, son domaine et ses passes résolues ;
- la géométrie ou sélection, les paramètres résolus, le device, le dtype et la seed ;
- les versions des contrats préflight, job, manifeste, run, session et worker.

La copie d'identité lisible exclut les chemins locaux. Le `plan_hash` demeure plus strict et
couvre aussi les locators et destinations : déplacer une source ou changer d'output root
change donc le fingerprint, même si les octets d'entrée sont identiques. Le modèle Pydantic
recalcule le digest à la lecture et refuse toute identité altérée.

## États et tentatives

```text
planned → running → succeeded
              ├──→ partial ─────→ running
              ├──→ failed ──────→ running
              ├──→ interrupted ─→ running
              └──→ cancelled
planned ────────────────────────→ cancelled / failed
```

`succeeded` et `cancelled` sont terminaux. `partial`, `failed` et `interrupted` peuvent
démarrer une nouvelle tentative explicite. Chaque transition porte une séquence contiguë,
la date, le numéro de tentative, une raison et des détails structurés. Chaque tentative
conserve son résultat ou son erreur ; aucune transition précédente n'est réécrite.

Une interruption coopérative (premier `SIGINT` ou demande du futur contrôleur UI) mène à
`interrupted`, pas à `cancelled` : elle reste donc reprenable. Les frontières sûres sont
contrôlées avant et après chargement, inférence, case, juge et publication. Un worker externe
dont une requête est en vol est immédiatement terminé et marqué empoisonné ; il n'est jamais
réutilisé. Les cases déjà publiés comme succès restent dans `session.json`, tandis que le case
actif conserve un `run.json` d'échec explicite et ses diagnostics disponibles.

Le premier `SIGINT` demande cet arrêt propre ; un second conserve l'échappatoire
`KeyboardInterrupt` immédiate. La CLI répond alors avec le code POSIX `130`, une erreur machine
`*.interrupted` marquée `retryable: true` et le chemin de la preuve partielle lorsqu'il existe.
`cancelled` reste réservé à un abandon définitif explicite.

Une lecture seule d'un journal resté `running` après un crash ou un second `SIGINT` ne le
modifie pas silencieusement. Une reprise explicite le transforme d'abord en `interrupted`
avec `recovered: true`, puis démarre une nouvelle tentative. Elle est refusée si le
fingerprint diffère ou si le journal est déjà terminal.

## Reprise et retry

Les commandes longues acceptent maintenant :

- `batch run --resume BATCH` ;
- `benchmark run --resume SESSION` ;
- `campaign run --resume JOB_JSON` ;
- `campaign judge --resume JOB_JSON` et `judge run --resume JOB_JSON` ;
- `--rerun-failed` pour remplacer les résultats échoués au lieu de les conserver ;
- `--retry N` pour accorder jusqu'à N tentatives supplémentaires aux cases ou sous-processus
  juges en échec.

La commande reprise conserve ses arguments scientifiques d'origine : corpus/sessions,
sélection, modèle, paramètres, seed, device/dtype, destination et versions de protocole
doivent produire exactement le même fingerprint. Les options opérationnelles de reprise ne
modifient pas cette identité.

Un batch relit chaque `run.json`, puis vérifie les hashes du PNG canonique et du livrable.
Un livrable absent ou modifié invalide seulement cet item et provoque un nouveau run sans
effacer la preuve précédente. Un benchmark ne réutilise un succès qu'après relecture de `run.json`, concordance du case et
des métriques, confinement des chemins, présence du rapport et vérification du SHA-256 de
l'output canonique. Un hash divergent invalide l'ancien succès et crée un nouveau run sans
effacer la preuve précédente. Une campagne vérifie en plus le journal enfant, le hash de
`session.json` et tous ses artefacts déclarés. Les juges enregistrent les SHA-256 de leur
arbre de sortie et ne réutilisent que l'ensemble exact ; un fichier ajouté, absent ou modifié
force le rejeu.

`session.json.model_session.case_attempts`, les listes `attempts` des juges et le journal
conservent l'historique. Une reprise arrêtée après toutes les cases finalise le rapport sans
recharger le modèle. Le résultat déterministe est testé contre un run frais sur les métriques
et le hash de l'image canonique.

## Persistance et concurrence

Chaque mutation relit la révision publiée, valide le graphe complet, écrit un sibling
temporaire, fsync le fichier, effectue un replace atomique puis fsync le répertoire sur POSIX.
Un writer dont la révision est obsolète échoue au lieu d'écraser une transition concurrente.
Un crash avant le replace laisse la révision précédente entière ; un crash après le replace
laisse le nouveau JSON entier.

Emplacements actuels :

- run direct : `<run>/job.json` ;
- batch : `<batch-runs>/<batch-id>/job.json`, avec l'état par fichier dans `batch.json` ;
- benchmark : `<session>/job.json` ;
- campagne : `<evaluation_output>/<campaign-id>/jobs/<job-id>/job.json` ;
- juges directs : `<output>/jobs/<job-id>/job.json` ; `campaign judge` partage le store de
  jobs de la campagne et fige les sessions exactes sélectionnées par benchmark.

Les sorties `--json` exposent le chemin du journal. `run.json.context.job` et
`session.json.model_session.job` enregistrent son id et son fingerprint. Un evidence bundle
de benchmark inclut et valide le journal déclaré ; les champs résultat non fingerprintés
restent soumis au profil de confidentialité du bundle.

Le schéma public est `schemas/job-journal-v1.schema.json`. Une version future inconnue est
refusée. Les migrations seront ajoutées saut par saut lorsqu'une v2 existera ; le reader ne
devine jamais un état ou une tentative absente.
