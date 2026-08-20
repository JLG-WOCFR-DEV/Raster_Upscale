# Améliorations vérifiées

État réconcilié le 9 août 2026 à partir du commit `a0f4bb1` et des tests du dépôt.
Ce document remplace l’inventaire brut par un backlog fondé sur le code courant.

## Corrigé avant cette revue

| Constat initial | État vérifié |
| --- | --- |
| Statut `run.json` incohérent après un échec ROI/report | Déjà corrigé par `_mark_run_failed`, avec test de régression. |
| Chemins de corpus capables de sortir du root | Déjà corrigé par `_resolve_corpus_path`, avec tests relatifs et absolus. |
| Locks de modèles impossibles à récupérer | Déjà corrigé par PID, timestamp et détection de processus mort. |
| ZIP bundles sans protection contre les bombes | Faux dans sa formulation générale : limites par membre, taille totale, nombre de membres et lecture streaming existaient déjà. L’extraction et l’overwrite sont désormais transactionnels. |
| `xfund_forms.py` serait du code mort | Faux : `corpus import-xfund-fr` appelle directement `generate_xfund_fr_corpus`. Le manque de couverture reste réel. |

## Corrigé dans le lot courant

- Le worker MFLUX applique réellement `fp16`, `fp32` ou `bf16` via
  `ModelConfig.precision`. La quantification reste un paramètre séparé.
- Les sessions MFLUX historiques qui annoncent `dtype=fp16` mais précèdent ce correctif ont
  utilisé la précision MFLUX par défaut (`bfloat16`). L’audit sidecar conserve leurs preuves
  brutes immuables et classe les 13 sessions locales `precision_unverified` ; les nouveaux
  runs distinguent `requested_dtype` et `actual_dtype`. Un replay reste obligatoire avant
  toute comparaison où la précision est une variable contrôlée.
- Une requête persistante malformée produit une réponse `failed` associée à la commande,
  sans tuer le modèle chargé. Le même comportement couvre reference, MFLUX et PiSA.
- Les sessions persistantes ont des états `healthy`, `poisoned`, `closed`. Timeout, mort du
  process ou mismatch protocole terminent et empoisonnent la session ; son redémarrage exige
  un nouveau chargement explicite.
- Tous les états JSON canoniques sont publiés par remplacement atomique durable : `fsync`
  du fichier puis du répertoire sur POSIX, avec tests de crash avant et après le replace.
- Les evidence bundles ne copient que les artefacts déclarés, refusent les sources et
  membres ZIP symlink/spéciaux, puis publient création et extraction depuis un staging.
  Un overwrite remplace l’arbre entier, retire les fichiers obsolètes et restaure l’ancienne
  destination si le swap échoue.
- Les workers one-shot et persistants drainent leurs deux pipes par blocs bornés. Les logs
  one-shot sont plafonnés, les logs de session tournent sur deux segments et les snapshots
  par requête sont plafonnés ; les métriques publient troncature, octets retenus et perdus.
- Les workers n’héritent plus de `os.environ` en entier : une allow-list runtime minimale
  préserve caches, certificats, sélection CUDA/HIP et contrôles MLX, tandis que tout ajout
  passe par `environment_passthrough` dans le manifeste. Les tokens AWS/GitHub/HF restent
  absents par défaut ; cette réduction de privilèges n’est explicitement pas un sandbox.
- Les preuves stdout/stderr persistantes ne contiennent plus les requêtes précédentes.
- `campaign run --skip-judges` retourne désormais `1` si un benchmark ou un cas échoue.
- La redaction couvre les chemins absolus inclus dans les messages et tracebacks structurés.
  Si un JSON/JSONL/YAML ne peut pas être parsé, la création du bundle échoue au lieu
  d’affirmer une redaction incomplète.
- L’import FUNSD utilise un extracteur ZIP confiné, plafonné et transactionnel.
- Les téléchargements de modèles ont un plafond dur configurable même sans taille déclarée
  ou `Content-Length`. Une taille déclarée reste vérifiée exactement.
- Le wheel `upscale_lab` obsolète a été retiré de `dist/`. `CHECKSUMS.txt` a été supprimé :
  aucun checksum n’est désormais publié sans l’artefact immuable correspondant.
- Le source gate local `scripts/check-local.sh` active tout le profil Ruff déclaré, le slice
  mypy strict, les générateurs et un seuil de couverture initial de 67 %. Les exceptions Ruff
  `B008` (API Typer) et `E501` (prose/HTML historique) sont explicites. L’ancienne matrice CI
  Python 3.11–3.13 / trois OS a été retirée par décision propriétaire le 20 août 2026.
- Pytest échoue sur tout skip non déclaré. Le profil local n’autorise que FaceNet, Torch,
  les deux tests symlink dépendants de la plateforme et, sur APFS, le test de collision Unicode
  que le système de fichiers normalise avant l’application. Les environnements locaux Spandrel,
  Face et OCR ne tolèrent aucun skip. Des tests directs portent campagne à 81 %, XFUND à 100 %, readiness
  à 94 % et PiSA à 67 % ; la couverture totale atteint 74,13 %.

## Backlog restant, par valeur

### Priorité haute

1. Enregistrer et vérifier les révisions/hashes de tous les assets résolus par les moteurs de
   recherche avant de qualifier un benchmark de reproductible.

### Priorité moyenne

1. Extraire un noyau fonctionnel commun aux workers persistants après avoir ajouté des tests
   de contrat aux workers lourds. Un mixin n’est pas nécessaire.
2. Mutualiser les scripts de ranking et choisir une source de vérité unique (`run.json` ou
   `session.json`) pour les métriques.
3. Introduire `--json` sur les commandes d’automatisation et définir un schéma de sortie
   versionné avant d’ajouter progression et reprise.
4. Scinder `cli.py` progressivement, commande par commande, seulement lors de changements
   fonctionnels associés. Un découpage massif isolé apporterait surtout du churn.

### Programme scientifique

- Plusieurs évaluateurs humains indépendants, intervalles de confiance et protocole
  statistique avant toute comparaison commerciale.
- Pipeline couleur explicite (linéaire, gamut, profondeur, Delta-E) et politique EXIF.
- Validation du scorer avant tout `best-of-n`.

Le gate produit reste inchangé : pas de nouvelle UI ni de nouveau moteur prioritaire avant
des classements mesurés et reproductibles.
