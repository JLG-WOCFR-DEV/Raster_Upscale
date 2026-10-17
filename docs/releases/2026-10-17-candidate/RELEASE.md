# Candidate locale macOS du 17 octobre 2026

Candidate construite depuis `86b119348119e96d205288634afe675ef957c1cb`, arbre propre.
Elle embarque R16-02/03/06. Elle reste en qualification : elle ne remplace pas
la livraison du 26 septembre et n’est pas installée dans `/Applications`.
Modèle/effort effectifs non attestés par l’interface ; tâche Codex.

| Identité après la dernière signature | SHA-256 |
| --- | --- |
| Exécutable de l’app | `27efb2c47d3d0d635d1ae2a660406c2309c4f7c50f90af991a06880f47f96652` |
| Helper embarqué et testé hors dépôt | `fd2ac93dd651c05881eff25a2fdebee05f8655a1b67632152ec98a5d72967361` |
| Snapshot : 1 169 fichiers Git + 74 fichiers de démo | `70beb71d9c7cec68650018efd0b5cca962ab538b49b764f4d2ab51e28b11c934` |

Signature ad hoc vérifiée avec `codesign --verify --deep --strict`, y compris
après copie et qualification native. Aucune notarisation.
Le [snapshot](source-snapshot.json) conserve les octets exacts ; le
[reçu partageable](candidate-checks.json) conserve les empreintes des journaux,
le reçu final après signature, le smoke et les trois records natifs synthétiques.
Les chemins utilisateur y sont remplacés par des marqueurs ; les SHA des preuves
brutes désignent les fichiers locaux originaux, avant cette rédaction.

Emplacement local : `output/r16-05/candidate-86b1193-ready/Raster Upscale.app`.
Journaux bruts, reçu externe et smoke restent dans ce même dossier. Les images
de qualification et preuves de traitement sont dans `output/r16-05/native-qa/`.
Les poids, archives, runtimes et binaires ne sont pas ajoutés à Git.

## Construction et contrôles

Le [gate sur cette révision](../../r16/R16-04b-integrated-checks.json) passe :
1 246 Python, deux skips préexistants, 295 frontend, 110 Rust, couverture
82,64 % ; 38 UI passent séparément. Aucun source de production n’a changé
entre ce gate et le build.

Build Portly `tmp_d6b5507b`, `bash scripts/macos/build-app.sh`, sortie 0 ;
198,45 s pour le build. Checkout dédié, dépendances locales réutilisées, corpus
de démo original copié puis vérifié avant/après copie et dans le bundle.
Le helper précédemment approuvé du dépôt et le runtime géré accepté restent intacts.

Avec Rust 1.97.1 / LLVM 22.1.6 sur cet hôte, les premières macros compilées ont
échoué : Mach-O `mis-aligned LINKEDIT string pool`. Les artefacts et deux essais
échoués sont conservés. Le contournement local `RUSTFLAGS='-C strip=none'` est
appliqué seulement au build ; aucun outil, lockfile, source, seuil ou skip changé.
Cette observation correspond aux problèmes amont [Rust 157750](https://github.com/rust-lang/rust/issues/157750)
et [LLVM 203678](https://github.com/llvm/llvm-project/issues/203678).
Un autre essai a révélé le corpus de démo ignoré absent du checkout ; la copie
des 74 fichiers d’origine corrige ce prérequis sans régénérer le corpus R4.

Le helper signé exact est copié hors dépôt puis testé : PNG8, PNG16 et TIFF16
réussissent ; JPEG/WebP16 sont refusés ; sources intactes. Les gestes dans
WKWebView produisent trois sorties CPU et vérifient les dialogues différés,
les durées persistées et la relance. Voir la [matrice](../../r16/R16-05-matrice.md).

## Réserves

VoiceOver, parcours complet clavier seul, compte macOS vierge, installation
native puis première sortie SeedVR2 et étude avec cinq personnes restent non
testés. La campagne R16-04 ne fournit pas de baseline SeedVR2 complète : arrêt
pour pression mémoire globale avant le premier retour. Aucune relance GPU
native n’est effectuée pour forcer cette qualification. Intel reste non qualifié.
Le BigTIFF big-endian essayé est refusé sans sortie ; le TIFF classique 16 bits
réussit séparément. Aucun de ces essais n’établit une fidélité visuelle humaine.
