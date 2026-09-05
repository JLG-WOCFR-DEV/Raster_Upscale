# Démarrage du runtime macOS — AE11.1

Diagnostic et vérification locale du 5 septembre 2026, Apple Silicon arm64, macOS 26.6.2.
Ce document concerne le démarrage du contrôleur, pas la vitesse ou la qualité de l’upscale IA.

## Symptôme et boucle de reproduction

Le bundle AE9.2 demande parfois `Réparer et vérifier` après deux tentatives de dix secondes
sans handshake. Le test Rust `runtime_controller_starts_without_repair` reproduit exactement
l’échec avec le binaire intégré, un nouveau dossier d’état et le même environnement nettoyé
que l’app. Il exerce le lancement, le handshake strict, le ping et l’arrêt typé.

| Variante observée | Réponse initiale / résultat |
| --- | --- |
| Ancien bundle monofichier, premier test Rust | Échec après 20,02 s : deux timeouts de 10 s |
| Même bundle, trois lancements suivants | 7,85 / 7,76 / 7,83 s |
| Même bundle, lecture directe des octets sans Rust | 7,93 s |
| Même bundle, environnement hérité | 7,67 s |
| Contrôleur Python du dépôt / via le point d’entrée sidecar | 0,46 / 0,56 s |
| Prototype sans extraction, trois lancements après initialisation | 0,48 / 0,36 / 0,38 s |
| Bundle auxiliaire final signé, premier test Rust après intégration | 0,83 / 0,39 / 0,38 s ; aucune réparation |

La lecture Rust et le nettoyage de l’environnement ne causent pas le retard. Le changement
de packaging supprime le coût récurrent observé avant le démarrage Python. Le mode monofichier
extrait ses bibliothèques dans un dossier temporaire à chaque lancement, comme l’explique
[PyInstaller](https://www.pyinstaller.org/en/stable/operating-mode.html#how-the-one-file-program-works).
Le premier prototype sans extraction a lui aussi dépassé dix secondes avant ses lancements rapides :
le coût exact des contrôles macOS à la toute première exécution n’est pas isolé. Ne pas transformer
ces mesures locales en garantie pour tous les Mac ou en preuve d’installation à froid sur un compte neuf.

## Disposition livrée

`scripts/macos/runtime.spec` construit un helper console sous forme de bundle macOS. Le choix
`console=True` préserve stdin/stdout pour JSONL ; `BUNDLE` répartit les bibliothèques dans
`Frameworks` et les données dans `Resources`, avec leurs liens internes. Un dossier Python plat
dans `Frameworks` échoue à la signature sur les répertoires `.dist-info` ; ce prototype n’est pas livré.
Cette séparation suit les règles de [signature macOS d’Apple](https://developer.apple.com/library/archive/technotes/tn2206/_index.html).

Tauri embarque le helper dans `Raster Upscale.app/Contents/Helpers/Raster Runtime.app`.
Le lanceur résout ce runtime avant l’ancien sidecar adjacent. S’il manque dans un paquet, ou
si son dossier est incomplet, le démarrage échoue explicitement au lieu de choisir un Python
de développement. Le chemin de développement reste inchangé hors bundle.

Les poids, les moteurs, les permissions, l’environnement allowlisté, les preuves et les limites
du protocole restent inchangés. Aucun modèle n’est téléchargé. Le produit reste local.

## Garde-fou reproductible

```bash
scripts/macos/build-app.sh
```

Le script construit le helper pour l’architecture du Mac, effectue le smoke Lanczos via le
contrôleur figé, vérifie les signatures du helper et de l’application finale, puis exécute
trois démarrages indépendants du binaire réellement embarqué par le test Rust. Le test exige
une génération initiale, zéro redémarrage, aucune réparation et un temps inférieur à cinq secondes.
Ce budget local laisse de la marge sous le timeout de production, toujours fixé à dix secondes.
Un `RASTER_TEST_SIDECAR` invalide fait échouer le test ; il ne peut pas passer en utilisant le `.venv`.

Les timings incluent lancement, handshake et ping, mais pas l’inventaire des moteurs ni le rendu.
Le premier test du paquet signé vérifie un nouveau chemin d’intégration, sans purger les caches OS.

## Vérification dans l’application

Le nouveau bundle démarre sans réparation, ouvre le résultat AE9.2, prépare une nouvelle sortie
600 × 450 depuis la source 160 × 120 et vérifie le plan sans créer de fichier. Le rendu confirmé
crée réellement `0001-output-preview-600x450.jpg`, avec batch v6 et sa règle de nommage conservée.
Le SHA-256 du JPEG est identique à celui du précédent paquet :
`3a116e077b8f04b6c61ca306d1dc9ad549d0785de9d54a82916801892ea2326b`.
L’original reste inchangé :
`b83ab17123af3f50006c2a7bed105fa7c6f1afba76c198007585b90576ab4d33`.

Après fermeture par le menu natif, l’inventaire des processus confirme l’absence de l’app et de
son contrôleur. Le lancement suivant redevient prêt sans réparation et rouvre la comparaison
des deux versions avec leurs dimensions et preuves vérifiées. Ces deux sessions UI complètent
les démarrages automatisés ; elles ne constituent pas un test après redémarrage du système.

Un test supplémentaire archive le `.app` avec `ditto`, l’extrait dans un autre dossier, vérifie
à nouveau sa signature stricte, puis relance le test Rust sur le helper extrait :
0,99 / 0,40 / 0,47 s, sans réparation. Les liens entre code et ressources survivent donc à ce
roundtrip local. Il ne s’agit pas encore d’un build depuis une archive des sources ni d’un essai
sur un compte neuf.

## Encore à qualifier

Le gate local complet passe : 681 tests Python, deux skips autorisés (normalisation Unicode du
système de fichiers et runtime Python 3.10 optionnel absent), couverture 82,96 %, 49 tests Rust,
103 tests frontend, lint, types, schémas et build. Le frontend n’a pas été modifié dans ce lot.

- Installation à partir d’une archive propre sur un compte neuf et sur un autre Mac.
- Signature Developer ID et notarisation : la signature actuelle est ad hoc uniquement.
- Architecture Intel, versions macOS supportées, audit d’accessibilité et intégrations Finder.
- Qualité/performance MLX et comparaison humaine avec Topaz, indépendantes de ce correctif.
