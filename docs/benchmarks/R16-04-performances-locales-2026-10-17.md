# R16-04 — Mesures locales du 17 octobre 2026

**Lanczos dispose de trois mesures complètes par taille. SeedVR2 a été interrompu
par la pression mémoire globale avant le retour du premier passage ; ses temps
d’inférence et son pic MLX restent non mesurés.** Aucune relance n’a été effectuée.
Modèle et effort effectifs non attestés par l’interface ; tâche Codex.
[Ordre actif](../../ROADMAP.md), [préenregistrement](../r16/R16-04a-protocole-perf.md),
[reçu d’exécution](../r16/R16-04b-execution-checks.json),
[inventaire des fichiers bruts](../r16/R16-04b-raw-inventory.json).

## Identité et conditions

Client de mesure : `86b119348119e96d205288634afe675ef957c1cb`,
[gate complet vert](../r16/R16-04b-integrated-checks.json), sources restées identiques
pendant les essais. Mac `Mac16,10`, Apple M4, arm64, RAM physique 24 Gio,
macOS `27.0.1`, build `26A434`, alimentation secteur. Hôte partagé ; charges
étrangères et cache fichiers macOS non contrôlés. La charge moyenne à la préparation
est 26,33 / 31,24 / 29,98. La pression est normale à la préparation, puis en
avertissement au début des deux premiers cas et critique pendant le cas SeedVR2.
Le mode de performance ou d’économie d’énergie n’est pas observable dans les reçus S10.

Runtime SeedVR2 déjà installé et accepté : Python 3.12.13, MFLUX 0.18.0,
MLX et paquet `mlx-metal` 0.31.2, Pillow 12.3.0, cœur 0.5.0. Le client et le worker installé ont
des empreintes de sources distinctes, toutes deux enregistrées. Le worker conserve
le sceau de l’installation R16-03b ; aucun runtime n’est réinstallé pour ces mesures.
Poids et reçus sont revérifiés avant et après la campagne, sans nouvelle acquisition.
L’environnement impose les modes hors ligne Hugging Face et Transformers.

Manifeste : `fa9234d5e5d001509dd8e0a452fa8f448d00c55b33f1cda06c5bd939188aefc0`.
Corpus : `b7cb5c11a269c961768bcb9afa8102381294676610c7cfa33f8023a3d92b2292`.
Une mire RGB8 sRGB sans alpha par taille, issue du maître 4 096², seed 42.
Le premier passage est celui du worker ; le disque et les caches système ne sont
pas vidés. Un passage de chauffe est exclu, puis trois passages sont mesurés.
SeedVR2 : fp16, quantification 8 bits, douceur 0, `mlx_cache_limit_gb=0`, seed 42.

## Résultats

Temps en secondes. L’inférence couvre l’appel de l’adapter, ses échanges et
l’écriture PNG ; chargement déclaré par l’adapter et durée murale restent séparés.
Les trois lignes Lanczos ont la qualification `s10-warm-v1/qualified` et cinq
hashes de sortie identiques au sein de chaque cas.

| Moteur | Source → sortie carrée | État | Chargement s | Premier s | n mesurés | p50 s | Min–max s | p95 | RSS arbre observé | Pic MLX d’inférence |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| Lanczos | 512 → 1024 | complet | 0,000002 | 0,085 | 3/3 | 0,082 | 0,071–0,134 | non estimé | 79,89 Mio | sans objet |
| SeedVR2 3B q8 | 512 → 1024 | arrêt pression globale | 21,840455 | non mesuré | 0/3 | non estimé | non estimé | non estimé | 240,78 Mio | non mesuré |
| Lanczos | 1024 → 2048 | complet | 0,000003 | 0,241 | 3/3 | 0,536 | 0,400–0,629 | non estimé | 114,77 Mio | sans objet |
| SeedVR2 3B q8 | 1024 → 2048 | non exécuté après arrêt | non mesuré | non mesuré | 0/3 | non estimé | non estimé | non estimé | non mesuré | non mesuré |
| Lanczos | 2048 → 4096 | complet | 0,000001 | 1,341 | 3/3 | 1,176 | 0,838–1,736 | non estimé | 182,27 Mio | sans objet |
| SeedVR2 3B q8 | 2048 → 4096 | non exécuté après arrêt | non mesuré | non mesuré | 0/3 | non estimé | non estimé | non estimé | non mesuré | non mesuré |

Le p50 et le min–max décrivent seulement les trois passages complets de cette
combinaison. **Le p95 est non estimé partout**, comme préenregistré. Aucun intervalle
de confiance, délai garanti, classement de qualité ou comparaison Mac/RTX n’est déduit.

## Arrêt et données manquantes

La campagne conserve quatre combinaisons lancées : trois complètes, une interrompue ;
les deux tailles SeedVR2 supérieures ne sont pas exécutées après cet arrêt.
Quinze retours d’inférence Lanczos sont enregistrés, aucun retour SeedVR2.
Le chargement déclaré par l’adapter SeedVR2 dure 21,840455 s ; le journal est créé
et le premier appel est engagé, puis interrompu avant son retour. Cette durée de
chargement ne prouve pas que toutes les allocations différées du moteur soient faites.

Le sysctl passe du masque `2` au masque critique `4` à 30,705 s du processus.
L’arrêt est demandé à 30,999 s ; la durée murale avec nettoyage est 32,047 s.
Ce sont des temps de processus, sans durée d’inférence extrapolée. Le motif est la
pression globale du Mac, sans erreur OOM du worker observée ni attribution causale
à SeedVR2. Le seuil RSS de 80 % n’est pas le motif de l’arrêt.

Le RSS de l’arbre est échantillonné toutes les 100 ms demandées ; l’écart maximal
observé atteint 468 ms sous charge. Le pic est échantillonné, les pages partagées
peuvent compter plusieurs fois, et le RSS ne couvre pas toutes les allocations
Metal en mémoire unifiée. Les deux échantillons incomplets Lanczos sont relevés à
la sortie des processus ; aucune panne de l’observateur n’est enregistrée.
Les seules valeurs MLX revenues décrivent l’état prêt avant le premier passage,
conservées séparément dans le reçu. Elles ne constituent pas un pic d’inférence.

La durée murale de campagne est 48,327 s hors prévol ; le job Portly dure 65 s avec
prévol. Les journaux et sorties partielles sont conservés sous
`benchmarks/r16-04b/campaign-20261017-86b1193/`. Aucun processus de ces tentatives ne
survit au contrôle final. Corpus, code, helper approuvé, runtime et poids restent
inchangés ; la pression est revenue au masque `1` au contrôle final.

## Conclusion bornée

Lanczos termine les trois mires jusqu’à une sortie 4 096² sur cet hôte et dans
ces conditions. SeedVR2 n’a aucune taille qualifiée par cette campagne : 1K est
censuré par l’état global de l’hôte, 2K et 4K ne sont pas testés. Cela ne démontre
aucune impossibilité propre au moteur ou à une taille d’image.

Aucun nouveau plafond mémoire ou taille produit n’est justifié par une seule mire
par taille et par cet arrêt global. Les gardes préenregistrés restent conservés.
Une éventuelle nouvelle tentative exige un périmètre annoncé et un hôte disponible,
en conservant cette tentative ; elle ne doit pas sélectionner les valeurs rapides.
R16-05 peut construire la candidate avec cette réserve de performance explicite.
