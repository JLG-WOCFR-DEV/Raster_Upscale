# R16-08b/c — Annexe d’exécution du 17 octobre 2026

Figée avant les nouvelles inférences HY-14/HY-25. Modèle/effort effectifs non
attestés par l’interface ; tâche Codex, reprise Grok `medium` prévue. Le propriétaire
a explicitement réaffecté les parties IA Grok et demandé la poursuite. Les
préenregistrements historiques fixaient les expériences sans fournir eux-mêmes
cette autorisation ; leurs octets restent inchangés. Cette annexe ne permet
aucune clôture S6, admission produit, nouvelle seed ou acquisition de poids.

Le [contrat lisible par machine](R16-08bc-operational-contract.json), SHA
`0c1a61847f4e5e2728b69de2b67343c8ef126f6e698c482b340f43567b278bc9`,
fixe tous les paramètres, ordres, budgets et hashes avant exécution. Il lie le
code de production à l’arbre `c1ee55f8a7efa4559f5bef686e2c6299aefa8704`, identique
au code validé `86b1193`, ainsi que les contrats, corpus, masques, runtime et poids.
Les chemins utilisateur du contrat partageable sont remplacés par des marqueurs ;
le préparateur conserve son reçu local original.

## Conditions et arrêts

Mac16,10 arm64, 24 Gio, secteur, runtime géré déjà accepté en R16-03b
(`b9a785c2…`), Python/MLX/Metal sondés sans poids ; SeedVR2 3B q8 et VAE déjà
vérifiés, aucun téléchargement ni nouvelle licence. Le cœur et le worker installé
ont des identités distinctes, conservées dans les reçus. Les sources de la candidate
et son runtime ne sont pas réinstallés pour cette étude.

La pression mémoire globale vaut 2 à la préparation. Une lecture fraîche doit
être normale (1) avant la première inférence neurale de l’exécution ; sinon la
partie neurale reste non exécutée. Aucun autre travail de l’utilisateur n’est
arrêté. Après démarrage, les avertissements (2) sont conservés et le niveau
critique (4) interrompt immédiatement le cas. RSS de l’arbre échantillonnée à
100 ms ; arrêt après trois dépassements du seuil figé de 80 % de RAM ; arrêt
aussi sur budget, erreur ou observateur indisponible. Le réseau est bloqué.

Tout arrêt neural conserve le cas partiel et suspend les autres cas neuraux
HY-14 et HY-25 de cette exécution. Zéro retry, aucune recherche de seed favorable,
aucune relance de la baseline R16-04. Les processus appartenant à cette étude sont
nettoyés par identité PID/date de création ; les autres restent intacts. Les cas
non exécutés ne comptent pas comme succès, durée ou absence d’artefact.

## HY-14 — mires et panel

Corpus `r16-hy14-v1`, SHA `0afa466e23df1d2ff1dd8cf7531a4593541c9dcbea1680eabaed03fe512071ea`.
Les trois sources et masques sont les mires existantes inchangées : latin 592×104,
contrepoinçons 260×132, français 144×104. Les références agrandies au plus proche
servent de cibles de diagnostic de masque ; elles ne constituent pas une vérité
photographique restaurée. Aucun rendu de police système, OCR ou VLM pour S6.

Ordre : ×2 puis ×4 ; pour chaque échelle latin, contrepoinçons, français ; dans
chaque cellule, les onze seeds `2026091410` à `2026091420` en ordre croissant.
Cela fixe 66 cas neuraux, une sortie chacun. Une ancre Lanczos déterministe
(seed technique 42) est produite pour chacune des six cellules, sans simuler
onze tirages indépendants. Les anciennes seeds 0–4 ne remplissent aucune cellule.

SeedVR2 : MLX fp16, `quantize_bits=8`, `softness=0.0`, `mlx_cache_limit_gb=0`.
Budget d’un cas : 180 s ; budget neural HY-14 : 3 600 s incluant supervision,
sessions et preuves. Budget d’une ancre : 30 s. Un panel tronqué reste tronqué.
Rapporter ajout lointain, contrepoinçon, suppression et ajout proche séparément,
avec n/seeds observés et manquants ; `glyph-addition-deletion-v2`,
`exploratory`, `uncalibrated`. Les six tables ne sont pas moyennées. S6 reste
ouvert même si toutes les cellules sont observées.

## HY-25 — deux bras, géométrie commune

Corpus `r16-hy25-v1`, SHA `70f8dfaedffbd84fada64d67699d5cae48e463d081024c89d9366d6835360b85`.
Ordre des cas : `portrait-01`, `portrait-02`, `glyph-s6`, `word-funsd` ; dans
chaque cas, direct ×4 puis chaîne ×2 et ×2. Seed directe `2026091605`, seed
chaîne `2026091606`, identique aux deux étapes. Même moteur et paramètres que
HY-14. Budget 180 s par étape, 1 200 s pour la partie neurale HY-25. Aucun bras
chaîné via `campaign run` : deux vrais records `run` et SHA du PNG réinjecté.

Les deux portraits reprennent les sources/reference/ROI cils gelées. Le glyphe
reprend la mire latin ; sa cible de masque est ×4 au plus proche. Le mot FUNSD
provient du premier ROI annoté identifié, avec contexte : crop référence
`[260, 56, 148, 148]`, puis Lanczos ×4 et JPEG50 pour créer la source 37×37.
Ce cadrage, sa recette et ses hashes sont fixés avant sortie modèle ; il assure
une géométrie finale 148×148 exactement commune aux deux bras. Le corpus de
formulaires historique est conservé intact. Données réelles sous conditions de
recherche, sans redistribution d’images.

Comparer les deux sorties finales ×4 à la même référence. L’étape intermédiaire
×2 a sa référence demi-format déclarée et sa table OCR séparée ; il n’existe
pas de bras direct ×2 dans cette étude. Les temps et échecs des deux étapes
restent séparés, avec le coût de la chaîne identifié. LPIPS/DISTS, face_art,
redgradation, coutures, OCR Paddle/docTR et axes S6 ne sont pas moyennés. Un juge
sans cache vérifié ou sans sortie requise reste manquant, sans téléchargement
implicite. Toute comparaison humaine requiert des preuves auditées et un paquet
aveugle avec clé séparée ; aucune lecture n’est effectuée par l’agent.

R16-08d tranche séparément : S6 selon sa portée exploratoire ; HY-25 uniquement
« sans écart utile », « ×2→×2 pire », « à revoir avec humain » après preuves et
revue nommée, ou « preuves insuffisantes » si les cellules manquent. Aucun slot
produit ni curseur 8×/16× ne s’en déduit.
