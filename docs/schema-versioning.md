# Versioning des schémas

Les preuves canoniques ont chacune leur propre contrat :

| Document | Discriminant | Schéma exporté |
| --- | --- | --- |
| `run.json` | `document_type: run` | `schemas/run-record-v7.schema.json` |
| `session.json` | `document_type: benchmark-session` | `schemas/benchmark-session-v6.schema.json` |
| `evidence-manifest.json` | `document_type: evidence-bundle` | `schemas/evidence-bundle-v3.schema.json` |
| manifeste modèle | — | `schemas/model-manifest-v2.schema.json` |
| `job.json` | `document_type: job-journal` | `schemas/job-journal-v1.schema.json` |
| `batch.json` | `document_type: user-batch` | `schemas/user-batch-v7.schema.json` |
| identité source | `document_type: source-identity` | `schemas/source-identity-v1.schema.json` |
| reçu matériel | `document_type: hardware-receipt` | `schemas/hardware-receipt-v1.schema.json` |
| mesure performance | `document_type: performance-measurement` | `schemas/performance-measurement-v1.schema.json` |
| session de mesure répétée | `document_type: repeated-measurement-session` | `schemas/repeated-measurement-session-v1.schema.json` |
| benchmark I/O | `document_type: image-io-benchmark` | `schemas/image-io-benchmark-v1.schema.json` |
| évaluation couleur | `document_type: color-reference-evaluation` | `schemas/color-reference-evaluation-v2.schema.json` |
| aller-retour couleur moteur | `document_type: color-engine-roundtrip` | `schemas/color-engine-roundtrip-v1.schema.json` |
| comparaison d'aller-retours couleur | `document_type: color-engine-roundtrip-comparison` | `schemas/color-engine-roundtrip-comparison-v1.schema.json` |
| hallucination de glyphes | `document_type: glyph-hallucination-evaluation` | `schemas/glyph-hallucination-evaluation-v2.schema.json` |
| étude multi-seeds glyphes | `document_type: glyph-hallucination-seed-study` | `schemas/glyph-hallucination-seed-study-v1.schema.json` |
| hallucination de traits | `document_type: line-hallucination-evaluation` | `schemas/line-hallucination-evaluation-v2.schema.json` |
| étude de calibration coutures | `document_type: seam-calibration-study` | `schemas/seam-calibration-study-v1.schema.json` |
| paquet de transfert RTX | `document_type: rtx-transfer-pack` | `schemas/rtx-transfer-pack-v1.schema.json` |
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

La migration batch v5 → v6 ajoute `name_template: null` aux preuves sans nommage personnalisé.
Elle ne reconstruit jamais une règle à partir du nom livré et ne modifie ni les chemins ni le
hash historique. Le schéma v5 reste figé. Les nouveaux plans v6 lient la règle de nommage aux
dimensions réellement résolues ; réutiliser un ancien hash pour une nouvelle exécution est refusé.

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

La migration v5 → v6 ajoute le reçu matériel optionnel, la qualification explicite de mesure
et, pour les runs, le bloc typé `memory.accelerator_metrics`. Une preuve v5 reçoit un reçu
`null`, une qualification `unqualified` avec la raison `evidence predates measurement
qualification`, et un dictionnaire de métriques accélérateur vide. Le champ historique
`gpu_peak_memory_mb` reste lisible ; il ne représente pas la VRAM totale.
Les scopes, hashes intrinsèques, exigences backend et limites de preuve sont détaillés dans
[hardware-receipt-v1.md](hardware-receipt-v1.md).

La migration des runs v6 → v7 ajoute `pixel_precision` (chemin, couches et
`identity_sha256`). Une preuve v6 est lue comme un parcours 8 bits de production ; elle ne
devient jamais native16. Le schéma `run-record-v6.schema.json` reste figé. Les sessions de
benchmark restent en v6.

La migration des batches v6 → v7 ajoute `items[].execution` (`inherit` ou
`override`, avec `identity_sha256`) et `executed_identity_sha256` pour les
succès. Une preuve v6 est lue comme un héritage des défauts du lot ; elle
ne fabrique pas d’override. Le schéma `user-batch-v6.schema.json` reste
figé et 8 bits. Un override d’item n’entre pas dans le `plan_hash`
d’enveloppe : seule l’identité de cet item change. L’intention et le
domaine restent sur la recette du lot dans cette tranche ; un `model_id`
d’item distinct du lot est enregistrable mais n’ouvre pas une seconde
session.

Les livraisons 8 bits restent `delivery-set-*-v1`. Le schéma v2 admet PNG/TIFF 16 bits
lossless depuis un master native16 ; JPEG/WebP 16 bits et les conversions silencieuses
16→8 ou 8→16 sont refusés. Le formulaire GUI continue de consommer v1.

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

La migration du batch v4 → v5 ajoute le bloc `gain_map` (marqueurs JPEG ISO 21496-1,
`hdrgm:Version`, MPF). Les observations absentes restent `null` ; un livrable v4 auparavant
`verified` devient `legacy-partial` pour cette extension. La politique émise est `strip` :
aucune préservation ni resynthèse. PNG/TIFF/WebP/HEIC restent hors périmètre.

`color-reference-evaluation-v1` reste lisible. Sa migration v1 → v2 conserve le protocole
`icc-lab-d50-deltae00-v1`, la précision `quantized-8-bit` et les métriques sRGB 8 bits, et laisse
`xyz_d50_*` à `null` : elle ne reconstruit pas une comparaison XYZ. Les nouveaux rapports v2
utilisent un transformateur matrice float64 vers CIELAB D50, acceptent le RGB 8 ou 16 bits, et
restent exploratoires, sans seuil ni verdict.

`color-engine-roundtrip-v1` est une preuve dérivée séparée : transport ICC/profondeur et Delta-E
d'intérieurs de pastilles après un vrai run. Une version future inconnue est refusée.

`color-engine-roundtrip-comparison-v1` joint deux à quatre rapports d'aller-retour qui
partagent profil, échelle, profondeur et pastilles. Il conserve les ΔE par candidat et
n'introduit ni gagnant ni score global.

`glyph-hallucination-evaluation-v1` reste lisible. Sa migration v1 → v2 ajoute
`counter_fill_fraction` à `null` : elle ne reconstruit pas un remplissage de contrepoinçon.
La v2 sépare aussi le remplissage des trous (0, 4, 6, 8, 9) de l'ajout lointain.

`glyph-hallucination-seed-study-v1` agrège plusieurs seeds : taux de seeds avec ajout
lointain > 0 et maximum observé. Ce n'est pas une probabilité calibrée, et `best-of-n`
reste interdit.

`line-hallucination-evaluation-v1` reste lisible. Sa migration v1 → v2 ajoute
`stroke_bead_fraction` et `junction_halo_fraction` à `null` : elle ne reconstruit
pas un perlage ou un halo. La v2 localise aussi les baisses de luma le long du
fût et l'encre de corridor près des croisements. Une version future inconnue est
refusée. Ce n'est pas un score d'hallucination produit.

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
échouer le source gate local.
