# Candidate locale macOS du 28 octobre 2026

Candidate construite depuis `8e5836bc6e5783a25759cee4072a40aec9ce05d0`, arbre propre,
pour l’option A de R16-09. Elle embarque R16-09a (identification) et R16-09b (refus
BigTIFF big-endian) en plus du contenu de la [candidate du 17 octobre](../2026-10-17-candidate/RELEASE.md),
qu’elle remplace pour les sessions humaines de R16-05b/c. Elle ne remplace pas la
livraison du 26 septembre et n’est pas installée dans `/Applications`.
Construction et contrôles par Claude (Claude Code, Opus 5.5) ; effort non attesté.

| Identité | Valeur |
| --- | --- |
| Visible dans l’app (Lab → Diagnostic local → Application) | `0.2.0 · 8e5836bc6e57 · 2026-10-28 12:54 UTC` |
| `CFBundleShortVersionString` | `0.2.0` |
| Exécutable de l’app, après la dernière signature | `4c3f4698b2cf2875e2c52a19dbc2e8a61855947d0a57715f3276fe1d8927e7e7` |
| Helper embarqué | `5bffb98ab87cf0d7b74e4d957c23b78b31ac5760b23daf85530ec521bf259448` |
| Corpus de démo embarqué (74 fichiers, manifeste) | `ea00b25cd4659cd7fd684578e7d2f9d3d7b2125789599ebc02c1cf27b83706db` |

Signature ad hoc vérifiée avec `codesign --verify --deep --strict` sur la copie.
Aucune notarisation. Emplacement local :
`output/r16-09-candidate/candidate-8e5836b-ready/Raster Upscale.app`, avec le reçu final.
[Reçu partageable](candidate-checks.json) : gate, état du build, reçu final et rejeu,
avec les chemins locaux remplacés par des marqueurs.

## Gate et construction

Gate complet `scripts/check-local.sh` sur `8e5836b`, job Portly `tmp_0f4e9624`,
sortie 0 en 815 s : 1 272 tests Python et 2 skips autorisés par le gate, couverture
82,66 % (seuil 67 % inchangé), 297 tests frontend, 116 tests Rust, générateurs et
lint verts. Aucun source n’a changé entre ce gate et le build.

Build Portly `tmp_f8c2e110`, sortie 0, depuis un checkout Git détaché dédié :
`node_modules` et corpus de démo y sont copiés, et leurs octets sont vérifiés avant
et après le build. Comme le 17 octobre, Rust 1.97.1 impose le contournement local
`RUSTFLAGS='-C strip=none'`, appliqué seulement au build. Aucun outil, lockfile,
source, seuil ni skip n’a changé.

Le script de paquet a injecté l’identité, l’a recopiée dans
`raster-bundle-identity.json` et dans le reçu final (schéma 2), puis a vérifié que le
binaire embarque la révision et la date. Le test `runtime_controller_starts_without_repair`
passe contre le helper final relocalisé. Checkout et dépôt restent propres après build.

## Rejeu de la matrice R16-05 au niveau du paquet

Helper signé exact copié hors dépôt et lancé avec un environnement nettoyé, sans
`.venv` ni `PYTHONPATH` :

| Cas | Résultat |
| --- | --- |
| Signature, empreintes et identité | Copie vérifiée ; empreintes = reçu ; identité du bundle = reçu ; binaire contenant révision et date |
| Smoke de livraison du helper | PNG8, PNG16 et TIFF16 réussis ; JPEG16 et WebP16 refusés ; sources intactes |
| `r16-rgb8.png`, Fidèle ×2 | Réussi, `r16-rgb8-upscaled.png` |
| `r16-rgba16-classic.tif`, Fidèle ×2 en PNG16 | Réussi, `r16-rgba16-classic-upscaled.png` |
| `r16-rgba16.tif` (BigTIFF big-endian) | Refus `input.unsupported-tiff-variant`, message français ; aucune destination créée |
| Fixtures de la matrice | Empreintes inchangées |

Ces résultats valent pour le helper du paquet, pas pour les gestes dans la fenêtre.

## Non rejoué

Les cas joués dans la fenêtre de l’app (WKWebView) n’ont pas été rejoués, faute d’outil
de contrôle du bureau dans cette session : démarrage et relance, deuxième version
Netteté douce, audition et comparaison différées, durée après réouverture, refus UI
16 bits, état du runtime géré, consentement d’un nouveau dossier, ainsi que la ligne
Application et le refus BigTIFF affichés dans la fenêtre. VoiceOver, clavier seul de bout
en bout, compte macOS vierge, premier SeedVR2 natif et étude formative restent des cas
humains. Intel reste non qualifié.
