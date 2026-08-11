# Versioning des schémas

Les preuves canoniques ont chacune leur propre contrat :

| Document | Discriminant | Schéma exporté |
| --- | --- | --- |
| `run.json` | `document_type: run` | `schemas/run-record-v5.schema.json` |
| `session.json` | `document_type: benchmark-session` | `schemas/benchmark-session-v5.schema.json` |
| `evidence-manifest.json` | `document_type: evidence-bundle` | `schemas/evidence-bundle-v3.schema.json` |
| manifeste modèle | — | `schemas/model-manifest-v2.schema.json` |
| `job.json` | `document_type: job-journal` | `schemas/job-journal-v1.schema.json` |
| `batch.json` | `document_type: user-batch` | `schemas/user-batch-v4.schema.json` |
| benchmark I/O | `document_type: image-io-benchmark` | `schemas/image-io-benchmark-v1.schema.json` |
| évaluation couleur | `document_type: color-reference-evaluation` | `schemas/color-reference-evaluation-v1.schema.json` |
| recette | `document_type: upscale-recipe` | `schemas/upscale-recipe-v1.schema.json` |
| catalogue de métriques | — | `schemas/metric-catalog-v1.schema.json` |
| catalogue d'évaluateurs | — | `schemas/evaluator-catalog-v1.schema.json` |
| snapshot d'évaluateurs | — | `schemas/evaluator-snapshot-v1.schema.json` |
| catalogue de backends | — | `schemas/backend-catalog-v1.schema.json` |
| probe de backends | — | `schemas/backend-probe-report-v1.schema.json` |
| évaluation d'admission moteur | `document_type: model-admission-assessment` | `schemas/model-admission-assessment-v1.schema.json` |
| rapport d'admission moteur | `document_type: model-admission-report` | `schemas/model-admission-report-v1.schema.json` |

Les enveloppes de résultat CLI utilisent un contrat indépendant v1. Les événements courants
sont en v2 et le lecteur/schéma v1 est conservé pour l'historique ; les détails de transport
sont documentés dans [machine-contract.md](machine-contract.md).

Le journal de job v1 possède son propre lecteur fermé aux versions futures et son historique
de transitions validé. Son contrat et ses règles de reprise sont documentés dans
[job-journals.md](job-journals.md).

Le batch utilisateur v1 reste lisible. Sa migration v1 → v2 ajoute une recette de livraison
historique `copy-legacy` et marque son artefact `legacy-unverified` : elle ne prétend pas
reconstruire après coup mode, profondeur, ICC ou EXIF. Les nouveaux batches v2 enregistrent
ces valeurs après encodage. La migration v2 → v3 transforme le `scale` historique en demande
géométrique explicite et recalcule chaque cible à partir des dimensions source ; elle refuse le
record si ce calcul ne correspond pas aux dimensions déjà enregistrées. Les nouveaux batches
v3 figent aussi les échelles effectives, ratios, règle d'arrondi et éventuelle taille/PPI.

La recette v1 lie son digest au modèle, au hash du manifeste, aux paramètres résolus, à
l'intention, au domaine, à chaque passe et à son statut de qualification. Elle n'embarque ni
chemin de fichier, ni device, ni destination : ces éléments opérationnels restent dans le
préflight et le journal de job.

Les writers publient uniquement la version courante. Les readers acceptent les fixtures v1,
les migrent en mémoire par étapes déterministes, puis appliquent le modèle strict courant. Ils ne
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
- Corpus, campagnes, manifestes modèle, évaluations et protocole worker évoluent séparément.
- Les migrations servent à lire et comparer l'historique. Elles ne requalifient ni précision,
  provenance, déterminisme, ni résultat scientifique.

La migration v1 → v2 ajoute le discriminant de document. Pour les runs et sessions, elle rend
aussi explicites `requested_dtype`, `actual_dtype`, `precision_status` et `model_security` avec
des valeurs conservatrices lorsque la preuve historique ne les contient pas.

La migration v2 → v3 concerne les runs et sessions : elle ajoute `reproducibility_status` et
la provenance résolue des assets/environnements. Une preuve historique est toujours migrée
`unqualified` avec une raison explicite ; une migration ne fabrique jamais les hashes absents.
Le manifeste de bundle v2 reste lisible. Sa migration v2 → v3 ajoute le profil de
confidentialité versionné et les reçus par fichier avec `legacy-unverified` : elle ne prétend
jamais qu'un ancien contenu a été rescanné.

La migration v3 → v4 concerne les runs et sessions : elle ajoute la demande runtime et les
valeurs réellement résolues. Une preuve antérieure reste `runtime.status: unverified` ; sa
précision historique ne permet pas de reconstruire après coup framework, provider, conversion
ou cache. Les manifestes modèle v1 sont également lisibles, mais leur contrat runtime migré
porte `legacy-unverified` jusqu'à une déclaration v2 explicite.

La migration v4 → v5 ajoute `runtime_cache`. Une preuve antérieure reçoit une identité
`unverified`, sans clé ni matériau reconstruits : connaître le runtime chargé ne suffit pas à
retrouver après coup les paramètres de conversion, le driver et l'état du cache.

Le manifeste `comparison-workspace-v1` est un document dérivé et immuable : il référence deux à
quatre sessions par leur SHA-256, copie les images déclarées par leurs `run.json`, enregistre leurs
dimensions et hashes, et conserve les métriques scalaires séparément par candidat et ROI. Il ne
contient volontairement ni score composite, ni verdict, ni migration qui requalifierait une preuve.
La v2 ajoute les sidecars post-traitement par candidat. Lire une v1 produit des valeurs `null` : une
migration ne recalcule jamais un diagnostic absent.

`postprocess-diagnostics-v1` ne dépend d'aucune référence haute résolution. Chaque signal déclare
catégorie, valeur, unité, protocole, disponibilité, calibration, preuves factuelles et limite
d'interprétation. Le modèle interdit explicitement les clés de verdict (`status`, `passed`,
`failed`, `verdict`, `overall_score`) dans l'evidence ; sa présence ne qualifie aucune métrique.

La migration du batch v3 → v4 rend séparément explicites profondeur, dimensions encodées et
orientées, ICC, EXIF, GPS, thumbnail et résolution. Les anciens artefacts auparavant `verified`
deviennent `legacy-partial` pour cette extension du contrat ; les observations absentes restent
`null`. Les garanties déjà vérifiées par v3 ne sont pas inventées ni supprimées.

`color-reference-evaluation-v1` est une preuve dérivée exploratoire. Elle lie images, profils ICC,
moteur de transformation, intent, précision et limites du protocole. Son schéma ne contient ni
seuil d'acceptation, ni verdict, ni conversion implicite d'une image non profilée.

Les contrats d'admission v1 séparent les affirmations fournies par l'évaluateur du rapport calculé.
Le rapport lie par SHA-256 l'évaluation et le manifeste courant, conserve chaque check et interdit
de masquer un échec par une issue éligible. `automatic_admission` reste toujours `false` : ni une
migration ni une nouvelle preuve ne peut promouvoir implicitement un moteur.

## Export et contrôle de dérive

Régénérer les JSON Schemas après une modification intentionnelle :

```bash
python scripts/export_json_schemas.py --output schemas
pytest tests/test_schema_migrations.py
```

Le test compare les schémas générés aux fichiers versionnés et relit les fixtures golden de
chaque version historique. Une différence non régénérée ou une rupture de migration fait
échouer la CI.
