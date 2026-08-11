# Journaux de jobs

`run`, `benchmark run`, `campaign run`, `campaign judge` et `judge run` créent un
`job.json` versionné dès que leur préflight a réussi et avant l'exécution coûteuse. Le
journal est la source d'état durable
destinée à la reprise ; `run.json` et `session.json` restent les preuves scientifiques de
leurs résultats.

## Identité

Le fingerprint SHA-256 lie ensemble :

- la version de Raster_Upscale ;
- la commande et le `plan_hash` du préflight ;
- les hashes d'entrée, de corpus, de manifeste et d'assets ;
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

Une lecture d'un journal resté `running` après un crash ou un second `SIGINT` ne le modifie pas silencieusement.
Le contrôleur doit appeler la récupération explicite `recover_running_as_interrupted()`
avant toute future reprise. `--resume` et les politiques de retry arrivent dans J4 ; J3
fournit désormais le signal d'annulation et la fermeture sûre qu'elles utiliseront.

## Persistance et concurrence

Chaque mutation relit la révision publiée, valide le graphe complet, écrit un sibling
temporaire, fsync le fichier, effectue un replace atomique puis fsync le répertoire sur POSIX.
Un writer dont la révision est obsolète échoue au lieu d'écraser une transition concurrente.
Un crash avant le replace laisse la révision précédente entière ; un crash après le replace
laisse le nouveau JSON entier.

Emplacements actuels :

- run direct : `<run>/job.json` ;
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
