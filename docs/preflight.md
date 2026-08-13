# Préflight et dry-run

`run`, `batch run`, `benchmark run`, `campaign run`, `campaign judge` et `judge run` exécutent le même
préflight avant toute création de dossier ou chargement de modèle. `--dry-run` s'arrête après
cette phase :

```bash
raster-upscale run --model lanczos --input image.png --scale 4 --dry-run
raster-upscale batch run images/ --model lanczos --output-dir exports --dry-run --json
raster-upscale benchmark run --corpus corpus.json --model lanczos --dry-run --json
raster-upscale campaign run campaign.yaml --skip-judges --dry-run
raster-upscale judge run --session benchmarks/example --lpips --dry-run
```

Le plan vérifie notamment :

- schémas, hashes, dimensions et sélection du corpus ;
- paramètres résolus, device et dtype déclarés ;
- disponibilité du runtime sans appeler `load()` ;
- checkpoint, taille/hash, scanner et politique de confiance ;
- état de licence (un terme `review-required` reste un warning visible) ;
- disponibilité des juges demandés par une campagne ;
- espace libre estimé et collision de l'output root avec un fichier.
- pour un batch, expansion déterministe des fichiers/dossiers/globs, hashes, dimensions,
  destinations, format/qualité/profondeur et politique de conflit de chaque item ; JPEG est
  refusé si une source porte un canal alpha ; une seule cible géométrique est résolue par
  image et confrontée aux scales natifs/capacités arbitraires du manifeste ; WebP est refusé
  lorsqu'une taille physique exige une PPI vérifiable.
- profondeur d'exécution : une source 16 bits échoue (`input.bit_depth`) au lieu d'être
  quantifiée silencieusement en 8 bits. La comparaison couleur 16 bits reste un protocole
  séparé, hors chemin moteur.
- identité, hash, domaine, paramètres et sémantique du moteur de la recette ; un moteur
  génératif sous intention `faithful` ou `restore` est refusé.

Un check `failed` produit le code de sortie 2 et interdit l'exécution. Un warning n'est jamais
transformé silencieusement en succès qualifié : il reste dans le plan pour les gates de
provenance/licence ultérieurs.

## Identité du plan

`plan_hash` est le SHA-256 du JSON canonique de l'intention : entrées et corpus hashés,
manifeste modèle, checkpoint résolu, géométrie/sélection, paramètres, seed, device/dtype,
destination, politique d'erreur et versions de protocole. `--dry-run` n'entre pas dans
l'identité. Les observations
volatiles (octets libres, texte de disponibilité) sont attachées comme checks mais exclues du
hash.

L'exécution recalcule le plan au lieu de réutiliser un fichier fourni. Le hash est enregistré
dans `run.json.context.preflight_plan_hash`; un benchmark le conserve aussi dans
`session.json.model_session.preflight_plan_hash` et dans chacun de ses runs. Une campagne passe
le hash de chaque sous-plan au benchmark correspondant. Si une entrée ou un asset change entre
deux appels, le hash change ou le préflight échoue.

Le dry-run ne crée pas l'output root, ne télécharge rien, n'accepte aucune licence et ne charge
aucun moteur. L'estimation disque est prudente, pas une promesse de taille finale.

La qualification complète dépend de ce que le worker a réellement chargé et ne peut donc pas
être affirmée au préflight. `benchmark run --require-qualified` effectue le préflight, charge le
moteur, écrit son reçu, puis refuse de lancer les cases si code, assets ou fingerprint du worker
restent incomplets. Sans cette option, le benchmark de recherche continue mais porte
`reproducibility_status: unqualified` dans `session.json`, ses runs et la sortie `--json`.

Après acceptation du préflight, l'exécution dérive un fingerprint de job vérifiable depuis
ce plan et publie son journal atomique. Voir [job-journals.md](job-journals.md). Un dry-run
ne crée jamais ce journal.
