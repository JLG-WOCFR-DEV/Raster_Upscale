# CD-06 — campagne et lecture locale

Date : 25 septembre 2026. Le planificateur Grok a été corrigé et vérifié par le parent. Le plan final est `output/cd06-pilot-plan-r2/plan.json` ; les 28 sorties pilotes ont réussi et les deux dossiers lecteurs sont prêts. Aucune intensité n'est choisie. Aucun vote n'est collecté.

## Commande

```bash
python3 scripts/creative_detail/plan_campaign.py \
  --corpus <corpus.json> \
  --output <nouveau-dossier>
```

Le dossier de sortie doit être absent : une sortie déjà présente est refusée. Le script ne lit que du JSON, ne décode aucun pixel et n'appelle aucun GPU. Il écrit `plan.json` et `ballot-template.json`.

`--corpus` est le manifeste `creative-detail-study-v1` dont le SHA-256 doit égaler `corpus_sha256` du reçu fixe `docs/cd/evidence/CD-02-corpus-validation.json` (répertoire cité : `corpus/creative-detail-public-v1`). Le script hashe aussi `scripts/creative_detail/public-corpus-lock.json` et le compare à `source_lock_sha256`. Il exige 12 cas, quatre pilotes d'identités distinctes (`hr-01`, `hr-02`, `lr-01`, `lr-02`) et l'égalité seed, crop, ROI et split avec le lock. Les huit cas réservés sont contrôlés puis exclus.

Chaque cas fournit `input_path` et `input_sha256`, ou `input.path` et `input.sha256`, relatifs au corpus. Référence et hash sont requis pour la strate `reference`, et nuls pour `native_lr`. La sortie vient du lock ; l'entrée est exactement la moitié, dans le cadre CD-03 (256–512, multiple de 32, ×2).

## 28 runs

Sept bras, puis les quatre pilotes dans l'ordre du lock. 7 × 4 = 28.

| Bras | Modèle | Device | Réglage |
| --- | --- | --- | --- |
| A | `mflux-seedvr2-3b` | mlx / bf16 | `quantize_bits` 8, `softness` 0 |
| B | `sd-latent-x2` | mps / fp32 | 20 pas, guidance 0, prompt vide |
| C020 / C035 | `sdxl-sesqui-x2` | mps / fp32 | `sesqui`, 0,20 ou 0,35, 30 pas nominaux |
| D020 / D035 | `sdxl-sesqui-x2` | mps / fp32 | `bicubic`, mêmes intensités et 30 pas |
| E | `sdxl-sesqui-x2` | mps / fp32 | `sesqui_no_refine`, 0,20 et 30 pas demandés, inactif |

E conserve la demande et résout `effective_strength` à null et `effective_steps` à 0. Seeds : valeurs du lock. Chaque ligne porte chemin et hash d'entrée, référence éventuellement nulle, géométrie, ROI, strate et seed.

## Contrats cités

Protocole CD-01, lock public, reçu CD-02 (`model_outputs` : 0). CD-03 épingle Sesqui `befae004248c403f38b76b9f65fd43b901ea3eaa` et SDXL `stabilityai/stable-diffusion-xl-base-1.0` @ `462165984030d82259a11f4367a4eed129e94a7b`. CD-04 a depuis vérifié les poids localement : `evidence/CD-04-assets-local.json`. Runtime cité : PyTorch 2.13.0, Diffusers 0.35.1, Transformers 4.57.1, Accelerate 1.10.1, safetensors 0.6.2, huggingface-hub 0.36.0.

Finition C/D : `EulerDiscreteScheduler`, guidance 1,0, prompts vides, facteur 0,13025. Le contrat attend 6 et 10 pas effectifs ; le runner devra le vérifier. A et B réutilisent les chaînes du Lab, avec révisions épinglées `09ced71023636e9bc8cdf9cdecfb2625d1e691e8` et `416b1f2c11d0abe15a73e2f30c697c408dfdb2a9`. Ce plan ne prétend pas avoir mesuré un portrait.

Recette : `campaigns/creative-detail-pilot-v1.json`. Schéma d'étude propre, pas un manifeste de campagne du cœur.

## Frontière vers le runner

Le runner `scripts/creative_detail/run_pilots.py` charge les poids déjà présents et écrit dans son répertoire de run. Il ne télécharge rien en silence, n'invente pas de vérité terrain `native_lr`, et ne calcule pas de fidélité sans référence. E ne charge pas de diffusion. Les noms visibles d'un futur paquet lecteur ne portent pas le modèle. Les jeux FEI restent locaux : pas de ZIP ni de bundle image exportable.

## Lecteurs et bulletin

`ballot-template.json` laisse vides `overall`, `eyelashes` et `skin` (`left`, `right`, `tie`, `unjudgeable`), le changement d'identité ou d'expression de chaque côté (`none`, `minor`, `major`, `unjudgeable`), les notes de cohérence, d'artefacts et le commentaire, ainsi que `reader_id` et `recorded_at`.

Le template vide reste distinct du lecteur réel. `build_reader.py` construit deux dossiers locaux après contrôle des 28 runs complets, avec 32 paires par lecteur. Il réutilise les contrôles d'alignement et la copie d'assets du builder Lab, sans son ZIP automatique incompatible avec ce corpus. Une enveloppe séparée conserve les références nulles. La clé et les hashes restent dans `operator-only`, hors des dossiers lecteurs. Aucun modèle ni métrique n'y est affiché ; les références HR sont absentes de la première passe.

`reader.html.j2` est livré par Grok 4.7 `medium`, puis corrigé et testé par le parent dans Chromium avec des images synthétiques. Image entière puis ROI cils/peau à 1:1, déplacement direct et Espace+glisser synchronisés, brouillon local, validation des cinq champs obligatoires, verrouillage et export JSON. Les réponses de test n'entrent jamais dans l'étude. [Reçu navigateur et contrôles](evidence/CD-06-reader-validation.json).

Les deux lectures humaines indépendantes restent nécessaires. CD-08 choisira une seule intensité sur les quatre pilotes, ou arrêtera le candidat. Aucun vote ni choix n'est anticipé.

## Contrôles du parent

Plan régénéré : 28 lignes, quatre pilotes uniquement, huit cas réservés exclus, références LR nulles, paramètres acceptés par les trois manifestes. Contrôles des hashes du corpus, du lock versionné et du lock archivé. Le runner reconstruit le plan attendu et refuse toute différence ; il contrôle pixels, chemins, dimensions et hashes avant GPU. Il refuse les sorties existantes, conserve les échecs et s'arrête sans rejouer ni changer de seed. Les comparateurs utilisent uniquement leurs caches locaux, avec les bibliothèques Hugging Face en mode offline.

```bash
PYTHONPATH=. .venv/bin/python scripts/creative_detail/run_pilots.py \
  --plan output/cd06-pilot-plan-r2/plan.json \
  --corpus corpus/creative-detail-public-v1/corpus.json \
  --output output/creative-detail-pilot-v1
# Ajouter --execute pour les calculs, vers un dossier encore absent.
```

Les constantes de guidance, scheduler et normalisation sont séparées des paramètres modifiables. Le parent a corrigé ce point ainsi que les révisions A/B après Grok. La CLI Grok a atteint sa limite de six tours après avoir écrit les livrables : remise partielle, puis finition et contrôles parent ; ce n'est pas un succès CLI `end_turn`.


## Construire et importer les lectures

```bash
PYTHONPATH=. .venv/bin/python scripts/creative_detail/build_reader.py \
  --campaign output/creative-detail-pilot-v1 \
  --corpus corpus/creative-detail-public-v1/corpus.json \
  --output output/creative-detail-pilot-readers-v1

PYTHONPATH=. .venv/bin/python scripts/creative_detail/import_votes.py \
  --votes <bulletin-exporte.json> \
  --study output/creative-detail-pilot-readers-v1/reader-1/study.json \
  --ledger output/creative-detail-pilot-readers-v1/operator-only/votes
```

Chaque lecteur ouvre uniquement son `reader-1/index.html` ou `reader-2/index.html`, localement. Ils remplissent leurs réponses avant échange. Les images FEI ne sont pas envoyées à une autre personne ; la seconde lecture peut se faire sur ce Mac. Seul le JSON des réponses est exporté. Le dossier opérateur n'est pas à ouvrir avant verrouillage des deux lectures.

L'import valide schéma, identité du lecteur, paires/cas exacts, exhaustivité, valeurs et horodatages. Les créneaux exigent deux noms distincts ; cela ne prouve pas automatiquement l'indépendance réelle des personnes. Les reçus sont créés exclusivement et identifiés par hash, sous verrou local. Une correction requiert `--supersedes <hash-du-dernier-recu>` et `--reason <motif>` ; l'ancien bulletin reste présent. Un double import, un historique altéré ou une correction qui branche depuis un ancien reçu sont refusés.

La seconde passe avec références HR et la synthèse d'admission sont ultérieures aux préférences verrouillées. Le lecteur pilote ne produit ni score agrégé, ni classement automatique, ni décision qualité.
