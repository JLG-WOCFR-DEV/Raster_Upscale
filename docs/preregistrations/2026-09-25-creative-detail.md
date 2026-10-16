# CD-01 — détails créatifs sur portraits réels

Date : 25 septembre 2026. Version 1, avant toute sortie de cette étude.
Mandat : [roadmap CD](../ROADMAP_CREATIVE_DETAIL_2026-09-25.md).
Rédaction : agent Codex de la tâche principale ; affectation prévue Astra `high`.
L'identifiant et l'effort effectifs ne sont pas attestés par un reçu de lancement dans cette session ; ne pas confondre affectation et exécution vérifiée.

## Hypothèse et portée

Une finition générative conditionnée par la photo peut rendre les cils et la peau plus naturels et plus agréables même lorsque les détails ajoutés ne correspondent pas aux pixels de la référence. Tester ce bénéfice perceptuel avec sa contrepartie : changement d'identité/expression, géométrie des yeux, carnation, éclairage, artefacts et coût.

L'étude est exploratoire, sur 12 personnes distinctes. Ni les images synthétiques du 20 septembre ni des portraits générés ne satisfont ce corpus. Aucun score PSNR/SSIM/LPIPS ne décide seul de l'admission créative. Aucun classement général des modèles n'est déduit de cet échantillon.

## Corpus à figer avant inférence

Deux strates disjointes : six vraies photos haute résolution avec une référence, six vraies photos basse résolution sans référence exploitable. Dans chacune, deux personnes pour le pilote et quatre réservées pour validation. Toutes les photos d'une même personne appartiennent à un seul groupe ; une seule photo par personne compte dans le dénominateur primaire.

Le manifeste doit porter : `case_id`, `identity_group`, `split` (`pilot`/`validation`), `stratum` (`reference`/`native_lr`), chemin local confiné, SHA-256, provenance, droits d'usage, dimensions, mode/couleur, transformations enregistrées, et rectangles ROI yeux/cils et peau en coordonnées de sortie. La validité des droits et le statut réel de la photo doivent être documentés, pas déduits du nom de fichier. Si une identité est inconnue, vérifier au minimum l'absence de doublon avant partition ; conserver l'incertitude.

Les deux ROI sont fixées d'après source/référence avant toute sortie de modèle. Les cils peuvent être illisibles en source LR mais doivent se trouver dans une zone anatomique repérable. Le bulletin autorise « non jugeable » ; aucune ROI ne peut être déplacée après avoir vu le résultat. Éviter les photos dont aucun des deux axes ne peut être évalué. Le manifeste et les fichiers sont hashés avant la campagne. Ne pas tirer de propriété sensible automatiquement des visages ; documenter simplement la couverture du corpus connue de ses sources.

Pour la strate avec référence : choisir un cadre RGB 8 bits dont largeur/hauteur sont multiples de 64, entre 512 et 1024 pixels par côté, sans agrandir la référence. Réduire à ×0,5 par Lanczos puis appliquer JPEG qualité 75, sous-échantillonnage 4:2:0 ; conserver référence PNG et entrée PNG issue du JPEG, versions Pillow et hashes. Une recette unique, sans tuning par cas.

Pour les sources LR natives : conserver les pixels, choisir avant inférence un cadre multiple de 32 de 256 à 512 pixels par côté si disponible ; enregistrer la découpe, sans redimensionnement. Si les sources disponibles ne permettent pas ces dimensions, amender avant la campagne plutôt que fabriquer un cas conforme. Toutes les sorties attendues sont exactement ×2. Le portrait source entier et le cadre choisi restent consultables.

## Bras et réglages pilotes

A = SeedVR2 actuel avec recette/révision effective enregistrée ; B = prototype SD latent ×2 existant (20 étapes, prompt vide, guidance 0) ; C = VAE SDXL → Sesqui ×2 → finition SDXL ; D = chaîne C avec bicubique latent ; E = chaîne C sans finition (pilote uniquement).

Le contrat CD-03 fixe formats, révisions, scheduler, passage du bruit et précision. Point de départ préenregistré pour C/D : 30 étapes nominales, intensités img2img 0,20 et 0,35 ; guidance 1,0, prompt vide, aucun prompt négatif. Garder toutes les sorties. E décode directement le latent agrandi. Aucun masque, restauration faciale, netteté ou correction couleur supplémentaire du nouveau pipeline. Le traitement existant de SeedVR2 est décrit comme partie de sa chaîne.

Seed par cas : les 32 premiers bits du SHA-256 de `creative-detail-v1/<case_id>`, interprétés en entier big-endian. Générateur de bruit CPU, même tenseur initial pour C et D à taille/seed identiques, transféré au GPU. Encodage VAE par mode de la distribution, sans échantillonnage. Consigner le nombre effectif de pas après application de l'intensité. Pas de promesse d'égalité des pixels Mac/CUDA.

Un échec d'opérateur MPS, de mémoire ou de géométrie est un échec technique conservé. Un changement nécessaire de configuration doit être daté avant le rejeu, sans sélection sur la beauté des sorties. L'extension SeedVR2 → SDXL demande un protocole distinct avant ses sorties ; elle ne remplace pas C dans cette étude.

## Comparaison humaine

Deux lecteurs indépendants, dont le propriétaire. Chaque lecteur remplit ses bulletins avant échange avec l'autre. L'opérateur qui connaît les bras peut préparer les fichiers mais ne remplace pas les deux lecteurs. Les modèles d'IA peuvent aider à décrire les défauts après les votes ; leurs jugements ne constituent pas des votes humains.

Comparaison principale de validation : C au réglage global figé contre A. Comparaisons secondaires : B/A et C/D au même réglage, sans multiplier les critères de succès. Afficher d'abord l'image complète à géométrie égale, puis les mêmes ROI à 1:1. Masquer modèle, réglage, nom de fichier et métriques. Source visible pour juger cohérence ; référence HR présentée seulement dans une seconde passe de fidélité, après verrouillage des préférences.

Contrebalancer gauche/droite : dans chaque strate de quatre cas réservés, deux C à gauche et deux à droite ; inverser pour le second lecteur. Ordre des cas aléatoire, seed de présentation enregistrée séparément. Réutiliser le builder d'évaluation du Lab ; garder la clé de correspondance hors du paquet lecteur. Aucun nom de modèle dans les noms de fichiers visibles.

Champs du bulletin, pour chaque lecteur/cas/paire :

| Champ | Valeurs |
| --- | --- |
| `overall`, `eyelashes`, `skin` | `left`, `right`, `tie`, `unjudgeable` |
| `identity_expression_change_left/right` | `none`, `minor`, `major`, `unjudgeable` |
| `coherence_left/right` | Notes sur forme des yeux, âge apparent, carnation et lumière |
| `artifacts_left/right` | Doubles cils, traits collés, peau cireuse, pores excessifs, répétition, autre ; texte libre |
| `comment` | Motif de préférence ou d'impossibilité de juger |

Les votes sont append-only, identifiés par lecteur et horodatés. Une correction conserve la valeur antérieure et le motif. Clé dévoilée seulement après verrouillage des votes des deux lecteurs.

## Sélection pilote et décision réservée

CD-08 choisit une seule intensité globale sur les quatre pilotes, ou arrête le candidat. En cas d'égalité qualitative, retenir 0,20. Il fige le code, les poids, les paramètres, le corpus, les plafonds mémoire/durée et le matériel avant la validation. Aucun cas réservé n'intervient dans ce choix. Changer ensuite un réglage produit une nouvelle version de l'étude, avec nouvelle validation indépendante.

Passage expérimental uniquement si les deux lecteurs préfèrent C à A sur au moins six des huit cas chacun ; publier aussi le nombre de victoires consensuelles. Pour cils et peau séparément, chacun doit préférer C sur une majorité stricte de ses cas jugeables, avec au moins six cas jugeables par axe. Égalités = non-victoires. Un changement majeur d'identité/expression signalé par un lecteur interdit le passage de cette configuration ; un désaccord est décrit et ne disparaît pas par moyenne. Si cet axe est non jugeable pour un lecteur, le cas exige une nouvelle lecture avant toute admission.

Échec d'inférence = non-victoire ; pas de remplacement de portrait après exécution. Vote absent = étude incomplète. Moins de six cas jugeables sur un axe = preuves insuffisantes, pas succès sur le petit sous-ensemble restant. Les exclusions et refus sont publiés. Aucun arrêt anticipé après quelques belles images.

Rapporter les deux strates séparément, chaque cas, les votes bruts, désaccords, PSNR/SSIM/LPIPS sur les seuls cas avec référence et coûts. Les seuils sont une règle exploratoire du projet, pas une qualification statistique. Un rejet de cette configuration laisse possible un protocole ciblé ultérieur ; il ne réfute pas l'invention de détails.

## Preuves techniques et plateformes

Sessions séparées Mac/MPS et Windows/CUDA, une inférence lourde à la fois. Reçus : source/hash, dimensions, assets/code, environnement, device/dtype effectifs, réglages, durée de chargement et d'inférence, sortie/hash et erreurs. Distinguer allocation MPS courante d'un pic ; ne pas appeler RSS parent « mémoire totale ».

Conserver sorties plein cadre, ROI dérivées, clé privée, bulletins, métriques et bundle audité. Les images privées ne sont pas ajoutées au dépôt public. La validation Windows répète la configuration figée avec lecture de qualité distincte ; aucun succès Mac ne l'atteste. Source inchangée et résultats séparés. Aucune admission app avant CD-10.

## État initial et amendements

CD-01 : protocole écrit ; aucune image de cette étude traitée, aucun vote collecté. CD-02 doit établir la disponibilité du corpus. CD-03 doit établir la faisabilité du candidat. La taille et les seuils ci-dessus sont fixés avant sorties ; toute modification ultérieure doit être ajoutée ici avec date, raison et indication des données déjà vues.


### Acquisition publique et format du corpus — 25 septembre, avant inférence

Le propriétaire a choisi un corpus public. Les sources, hashes, crédits, droits,
crops, splits et ROI sont fixés dans
[public-corpus-lock.json](../../scripts/creative_detail/public-corpus-lock.json).
Six portraits officiels avec référence et six originaux FEI 640 × 480 ; premiers
deux cas de chaque strate au pilote. FEI utilise ses identifiants de participants,
sans reconnaissance biométrique ni tentative d'identification nominative.
L'échantillon de convenance est limité et les figures publiques peuvent avoir été
vues pendant l'entraînement des moteurs ; cette exposition n'est pas mesurée.
Les lunettes présentes dans deux cas sont conservées, avec réponse non jugeable
possible. Aucun résultat génératif n'a guidé la sélection.

Le corpus mixte est réservé à la recherche locale : les images FEI ne sont pas
redistribuées, même au sein d'un bundle lecteur. Grok reçoit seulement les
métadonnées et le code. Les références haute résolution sont traitées par la
recette unique prévue ; les sources FEI sont recadrées sans interpolation.

Le schéma actuel `CorpusManifest` exige une référence pour chaque cas. Pour ne pas
inventer de vérité terrain LR, `corpus.json` utilise le format d'étude distinct
`creative-detail-study-v1`, avec référence nulle sur `native_lr`.
`reference-corpus.json` adapte uniquement les six références réelles au cœur.
Le futur runner doit lire explicitement les cas LR sans leur attribuer de métrique
de fidélité à une référence. Aucun changement silencieux du schéma cœur.

### Lecteur pilote local — 25 septembre, avant inspection des sorties

Les quatre pilotes sont en calcul ; aucun résultat de portrait n'a encore été inspecté pour choisir une comparaison. Le lecteur pilote présentera les huit paires fixées suivantes sur chaque cas : C020/A, C035/A, B/A, C020/D020, C035/D035, C020/E, C035/E, C020/C035. Cela donne 32 bulletins par lecteur, chacun couvrant l'image entière et ses deux ROI, sans compter les ROI comme observations supplémentaires. Dans chaque paire/strate pilote, un cas par orientation ; le second lecteur reçoit les côtés inversés et un ordre indépendant. Seed de présentation : 2026092506, distincte des seeds d'inférence.

Le format mixte et l'absence de redistribution FEI empêchent d'utiliser tel quel `EvaluationBuilder.create`, qui exige des sessions benchmark et crée systématiquement un ZIP. Le lecteur réutilise ses fonctions de contrôle d'alignement et de copie des assets ainsi que `RunRecord`, avec une enveloppe d'étude séparée. Aucun changement du schéma cœur, aucune fausse référence, aucun ZIP d'images. Les deux dossiers lecteurs restent locaux ; la clé, les révisions et les métriques restent dans un dossier opérateur séparé. Les références HR sont absentes de la première passe de préférence. Leur lecture de fidélité demande une seconde passe après verrouillage des deux lecteurs ; elle ne modifie pas leurs préférences verrouillées.

L'import conserve chaque bulletin dans un nouveau fichier identifié par hash. Une correction doit nommer le reçu précédent et un motif ; elle ne l'écrase pas. Les essais de l'importeur utilisent uniquement des bulletins synthétiques de test, jamais enregistrés dans l'étude humaine.

### Arrêt de la lecture pilote pour charge excessive — 25 septembre 2026

Le propriétaire signale que les 32 comparaisons sont trop longues et demande si
sa lecture partielle suffit à orienter le projet. À cette demande, dix fiches
complètes ont été relevées dans les champs visibles du lecteur 1 ; la fiche 11
est vide. Les quatre portraits sont représentés. Les préférences masquées ont
déjà été vues ; la correspondance des bras n'a pas encore été ouverte au moment
de cet amendement.

Cette lecture est arrêtée pour un bilan exploratoire provisoire. Une copie des
champs observés est conservée séparément des exports verrouillés : identifiant
lecteur non renseigné, dates originales de saisie non accessibles par ce relevé,
aucun vote ajouté. Les 22 fiches restantes restent absentes. La clé opérateur
peut maintenant être consultée pour interpréter ce sous-ensemble ; il ne s'agit
pas de l'analyse prévue après deux lectures complètes. Toute reprise du même
lecteur après communication du bilan est signalée comme postérieure à cette
analyse, sans prétendre rétablir l'indépendance initiale.

Le bilan peut orienter la prochaine expérience ou suspendre une configuration.
Il ne choisit pas définitivement une intensité, ne vaut pas admission produit,
ne modifie ni les huit cas réservés ni les critères de validation. Une comparaison
sur un seul portrait n'établit pas un classement général ; les trois axes d'une
même fiche ne comptent pas comme trois votes indépendants.
