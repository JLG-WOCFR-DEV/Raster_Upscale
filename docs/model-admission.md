# Admission d'un moteur

L'intégration, la disponibilité et l'admission sont trois états distincts. Un manifeste peut
décrire un moteur, et un probe peut confirmer qu'il se charge localement, sans que ce moteur soit
admis dans un benchmark qualifié ni proposé par le produit.

Le gate S0 est une lecture fermée du manifeste et d'une évaluation séparée. Il ne modifie jamais
le catalogue, n'installe aucun asset et ne promeut automatiquement aucun moteur. L'évaluation est
liée au manifeste par SHA-256 et le rapport conserve aussi le hash du document d'évaluation.
`assessment_sha256` lie les octets exacts du fichier : une conversion LF/CRLF change donc le
hash. Les évaluations publiées du dépôt sont forcées en LF par `.gitattributes` afin que ce contrat
reste stable après un clone Windows ou macOS.

```bash
raster-upscale models admission lanczos \
  --assessment docs/examples/lanczos-admission-v1.yaml \
  --output admission-lanczos.json
```

Le gate vérifie dix catégories : besoin produit, provenance et licence du code, provenance et
licence de chaque asset requis, données d'entraînement, plateformes/providers, budgets disque/RAM/
VRAM, stratégie de tiling, déterminisme, risque d'hallucination et droits de distribution. Une
preuve manquante, inconnue ou non mesurée échoue fermement pour un moteur appris.

Il n'existe que deux issues : `eligible-for-human-review` ou `research-external-only`. Même un
rapport éligible porte `automatic_admission: false` : l'admission produit reste une décision
humaine et un autre gate. Un moteur de recherche ou une licence sans droit de redistribution reste
`research-external-only`.

La commande retourne 0 pour une candidature éligible à la revue humaine, 1 pour un résultat
recherche seulement et 2 pour une entrée invalide. `--output` refuse d'écraser un rapport existant ;
`--overwrite` doit être explicite. `--json` utilise l'enveloppe machine commune et réserve stdout
au payload.

Contrats :

- [évaluation d'admission v1](../schemas/model-admission-assessment-v1.schema.json) ;
- [rapport d'admission v1](../schemas/model-admission-report-v1.schema.json).
