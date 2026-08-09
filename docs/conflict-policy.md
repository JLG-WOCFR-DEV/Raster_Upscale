# Politique de conflits et mutations

Les commandes qui ciblent une destination déterministe utilisent le même contrat :

```text
--on-conflict fail|skip|rename|overwrite
```

| Politique | Effet |
| --- | --- |
| `fail` | valeur par défaut ; code 2 sans modifier la destination |
| `skip` | succès explicite, aucun appel au service d'écriture |
| `rename` | choisit le premier suffixe libre `-2`, `-3`, … |
| `overwrite` | autorise le service transactionnel à remplacer la destination |

Le choix du nom est pur : il ne crée ni dossier ni fichier. Pour un nom composé comme
`evidence.tar.zip`, le suffixe devient `evidence-2.tar.zip`.

La politique est raccordée aux corpus générés/importés, au challenge commercial, aux
évaluations et résumés, aux bundles create/extract et au pack NVIDIA. Les runs et sessions
benchmark n'en ont pas besoin : ils allouent déjà un identifiant unique sous leur output root.
Les imports de résultats font de même.

`--overwrite` reste un raccourci compatible lorsqu'il existait déjà. Il équivaut strictement à
`--on-conflict overwrite` et ne peut pas être combiné avec `skip` ou `rename`. `--yes` reste
réservé à une action destructive nécessitant une confirmation, actuellement `models remove` ;
il n'est pas utilisé comme synonyme vague d'overwrite.

Exemples :

```bash
raster-upscale corpus generate-smoke --on-conflict rename
raster-upscale evaluation summarize ... --on-conflict skip --json
raster-upscale bundle create ... --on-conflict overwrite
raster-upscale export nvidia --on-conflict fail
```

La résolution d'un conflit n'assouplit aucune validation de sécurité. Les bundles restent
transactionnels et les poids modèles conservent leurs gates de licence, hash et scanner.
