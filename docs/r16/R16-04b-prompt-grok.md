# R16-04b — Remise pour l’instrumentation et les mesures

**Réaffecté à Codex le 17 octobre.** [Instrumentation et état de la campagne](R16-04b.md).
Le contrat initial reste ci-dessous. Ordre :
[ROADMAP.md](../../ROADMAP.md). Lire le
[préenregistrement R16-04a](R16-04a-protocole-perf.md) et sa
[remise](R16-04a.md) avant toute modification ou mesure.

Le [runtime autonome R16-03b](R16-03b.md) a maintenant une preuve d’installation
et une sonde Metal verte sur cet hôte. Cela n’autorise pas les poids, ne prouve
pas leur présence et ne constitue pas une mesure de performance. Ne pas le
réinstaller ni remplacer ses archives pour préparer une campagne.

## Travail à remettre avant la campagne

- Inspecter `src/raster_upscale/runs/memory.py`, `measurement/runner.py`,
  `measurement/performance.py`, `cli_commands/benchmarks.py` et le worker MFLUX.
  Garder chargement, premier passage, chauffe et répétitions mesurées distincts.
- Suivre RSS du propriétaire et de ses descendants toutes les 100 ms, avec PID,
  parenté et heures. Vérifier le suivi sur un enfant connu avant les mesures.
  Préserver les métriques MLX séparées ; ne pas les additionner au RSS.
- Écrire durablement un journal après chaque échantillon, avec son identité et
  les erreurs éventuelles. Vérifier qu’un arrêt conserve les échantillons déjà
  terminés. Un résultat absent après arrêt reste absent.
- Tester l’instrumentation et les arrêts avec des processus locaux bornés.
  Les plafonds de campagne ne modifient aucun timeout ni seuil de l’app.
- Préparer et hasher le corpus synthétique, le manifeste de campagne et le
  préenregistrement ; vérifier runtime, poids, hôte, versions et paramètres.
  Le contrat détaillé R16-04a fixe les valeurs et l’ordre des six combinaisons.

## Exécution après affectation explicite

Lancer via Portly, avec un seul worker et une seule inférence lourde à la fois.
Déclarer les autres charges de l’hôte. Conserver les logs bruts, refus, timeout,
OOM, tentatives perturbées et cas non exécutés après arrêt ; aucune relance
automatique ni sélection du meilleur essai. Aucun téléchargement ou accord de
licence implicite. Toute licence à accepter reste un geste du propriétaire.

Les archives et sorties restent dans les dossiers locaux ignorés. Versionner
le code d’instrumentation, les tests, un inventaire partageable et la remise
`docs/r16/R16-04b.md`, avec commit, hashes, commandes exactes, effectifs et
réserves. Ne pas publier de p95 à trois répétitions : le protocole le marque
« non estimé ». Les conclusions R16-04c suivent les données disponibles.

```text
Exécute R16-04b, Grok medium, selon ROADMAP.md et le préenregistrement R16-04a.
Commence par le suivi de l’arbre mémoire et le journal durable, teste leurs
arrêts, puis remets le manifeste figé avant toute campagne. L’affectation du
sous-lot et le budget de campagne doivent être explicites. Conserve l’identité
du runtime R16-03b déjà installé ; poids et licences restent distincts. Respecte
les plafonds et l’ordre des cas, publie les échecs et les manquants, aucun best-of-n,
aucune CI hébergée, aucune dépense. Un push exige l’accord de la session qui te
confie le travail. Aucun p95 à n=3 ni conclusion de qualité depuis ces temps.
```
