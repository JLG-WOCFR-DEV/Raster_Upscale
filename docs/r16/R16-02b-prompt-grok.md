# R16-02b — Prompt préparé pour Grok

Lot non exécuté par Codex ; affectation Grok `medium` conservée. L’ordre et les
conditions de sortie restent dans [ROADMAP.md](../../ROADMAP.md).

```text
Lis AGENTS.md, ROADMAP.md et le handoff Codex R16, section R16-02b.
Exécute seulement R16-02b, Grok medium : réduire le chunk d’entrée frontend.
Repars du correctif de durée R16-02a committé. Mesure npm --prefix app run build
avant et après, avec la même commande et les mêmes dépendances. Dernier repère
R16-02a : index-BMeNI8Az.js 519,13 kB minifié ; refaire la baseline sur ton HEAD.
Analyse la composition sans ajouter de dépendance permanente. Inspecte les
composants absents du premier écran et le mécanisme lazyScreens/LazyScreenBoundary.
Vise moins de 500 kB pour l’entrée sans modifier chunkSizeWarningLimit.
Teste navigation, ouverture des dialogues et états de chargement/erreur.
Utilise Portly pour builds et tests. Lance npm --prefix app run check et les
tests Playwright affectés. Ne modifie pas les durées ni les contrats SeedVR2.
Rédige docs/r16/R16-02b.md : mesures, changements, commandes, résultats,
modèle/effort effectifs et limites ; mets ROADMAP.md à jour après vérification.
Aucun achat, aucune CI hébergée, aucun push sans accord explicite applicable.
```
