# Comparaison macOS ↔ RTX sans fausse équité matérielle

Une RTX 4080 n’est jamais attendue sur le Mac. Les sorties CUDA sont produites et mesurées sur
le PC propriétaire, puis transférées comme preuves immuables. Le Mac vérifie ces preuves et peut
les comparer à des sorties MLX produites localement. Il ne rejoue pas la lane CUDA.

## Deux questions, deux protocoles

### 1. Qualité des sorties — comparable entre machines

Une comparaison qualité est recevable seulement si toutes les sessions partagent :

- le même `corpus_sha256` et les mêmes `case_id` ;
- les mêmes SHA-256 d’entrée normalisée et de référence ;
- les mêmes dimensions de sortie et ROI ;
- les mêmes versions d’évaluateurs et le même protocole de métriques ;
- des sorties figées avant le vote aveugle.

`session workspace` vérifie déjà ces identités. Lorsqu’il détecte plusieurs devices, par exemple
`cuda` et `mlx`, il conserve les images et métriques qualité mais retire `total_seconds` du
workspace. Un avertissement explicite interdit d’interpréter ce viewer comme un benchmark de
vitesse inter-machine.

La comparaison doit inclure un Lanczos canonique sur les mêmes entrées comme témoin de resampling.
Elle reste stratifiée par tâche : fidélité, perception, OCR, artefacts et préférence globale ne
sont jamais fusionnés en un vainqueur unique.

### 2. Coût d’exécution — comparable seulement sur une même machine

Les profils de performance restent séparés :

- RTX : Real-PLKSR/PiSA/contrôles CUDA sur le PC, avec pilote, CUDA, dtype, tiles et power mode ;
- Mac : SeedVR2/MLX et Lanczos sur l’Apple Silicon, avec version macOS, MLX, dtype, quantification
  et pression mémoire unifiée ;
- CPU : profil distinct si nécessaire.

On publie load, première inférence, warm p50/p95, débit, mémoire et énergie lorsqu’elle est
mesurable, mais aucun ratio « RTX contre Mac » et aucun front de Pareto fusionné. Chaque machine
a son propre front coût/qualité sous un plancher qualité commun.

## Séquence macOS

1. Copier le pack RTX hors Git sur le Mac ; aucune answer key ne doit l’accompagner.
2. Exécuter `bundle verify-transfer` : cette étape vérifie, elle n’exécute pas CUDA.
3. Extraire les sessions importées et produire la session MLX à partir du même corpus verrouillé.
4. Construire un workspace qualité ; les timings seront automatiquement omis entre devices.
5. Effectuer le vote aveugle avant toute lecture de clé.
6. Rapporter séparément les profils de performance Mac et RTX.

Le résultat attendu n’est pas « le meilleur moteur absolu », mais une recommandation par tâche et
par plateforme possédée, avec le domaine et les limites de chaque preuve.
