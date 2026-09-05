# Plusieurs livrables depuis un master — AE9.3

Le cœur et la CLI exportent **1 à 8 livrables depuis le PNG canonique d’un run réussi**,
sans relancer de moteur ni charger de modèle. Le PNG et son `run.json` sont vérifiés puis
copiés une seule fois dans les preuves de l’export. Chaque format repart de cette copie,
jamais d’un JPEG/WebP déjà compressé. L’original et le run parent restent intacts.

AE9.3.0 fournit le contrat moteur/CLI. AE9.3.1 raccorde maintenant le contrôleur desktop,
Tauri et le panneau du résultat macOS. Ce second lot est **en validation locale, pas encore
livré comme version de distribution** : des réserves de qualification native restent ouvertes.
La Bibliothèque n’indexe pas encore ces journaux comme une collection autonome.

## Parcours macOS en validation

Depuis un résultat terminé, **Exporter plusieurs formats** ouvre un panneau contextuel.
Ajouter les livrables, choisir format, dimensions et nom, puis **Vérifier les livrables**.
La confirmation affiche les chemins et dimensions calculés par le cœur. **Exporter N livrables**
exécute exclusivement ce plan ; modifier les réglages impose une nouvelle vérification.
Le master est conservé, sans nouveau calcul IA. Les menus de dimensions sont relatifs au master.

Une roue et un libellé accompagnent vérification, encodage et relecture. L’annulation reste
coopérative ; fermer le panneau est empêché pendant une opération et le dépôt natif d’une
nouvelle image est suspendu tant que le panneau est ouvert. Les succès, erreurs et annulations
sont présentés par fichier. Si la relecture finale échoue, le journal reste accessible mais les
sorties ne portent pas l’affirmation « créé et vérifié » ; **Revérifier les livrables** relance
uniquement l’inspection. Aucun nouvel export n’est lancé automatiquement.

Un index local borné à 20 raccourcis associe le dernier journal à son run et à son batch.
**Revoir les derniers livrables** doit relire les preuves avant de présenter les fichiers.
Ce raccourci n’est ni une sauvegarde, ni l’indexation des livrables dans la Bibliothèque.
Le transport natif utilise un fichier temporaire privé de 128 Kio maximum, supprimé après
collection, et une commande fixe sans environnement d’inférence configurable.

## Préparer, vérifier, confirmer

Créer un document `deliveries.json` avec des chemins locaux adaptés :

```json
{
  "schema_version": 1,
  "document_type": "delivery-set-request",
  "source_run": "/chemin/vers/le/run/run.json",
  "output_directory": "/chemin/vers/mes-livrables",
  "conflict_policy": "rename",
  "targets": [
    {"id": "master", "format": "png", "name_template": "{name}-master"},
    {
      "id": "web", "format": "jpeg", "quality": 90,
      "name_template": "{name}-web-{width}x{height}",
      "geometry": {"mode": "long-edge", "long_edge": 1920}
    },
    {
      "id": "print", "format": "tiff", "name_template": "{name}-print",
      "geometry": {"mode": "physical", "physical_width": 20, "physical_unit": "cm", "ppi": 300}
    }
  ]
}
```

```bash
raster-upscale export deliveries --request deliveries.json --dry-run --json
raster-upscale export deliveries --request deliveries.json --expected-plan-hash HASH_DU_PLAN --json
raster-upscale export inspect-deliveries /chemin/vers/.raster-upscale-evidence/delivery-ID --json
```

Le premier appel ne crée aucun fichier. Il expose les noms absolus, dimensions résolues,
paramètres d’encodage, avertissements et hash à confirmer. La CLI refuse une exécution sans
ce hash, puis reconstruit le plan avant toute création de dossier ou sortie. Changer les
octets du master/run, une cible, la destination ou les collisions invalide l’approbation.
Le hash engage aussi la version Pillow et le protocole de rééchantillonnage.

Les six géométries existantes sont **relatives au master**, pas à l’image d’origine.
Sans géométrie, `restore1x` conserve sa taille. Une autre taille utilise Lanczos Pillow,
sans `reducing_gap` ; aucune reconstruction IA supplémentaire n’est effectuée.
`larger-than-master` signale un agrandissement et `aspect-ratio-changed` une déformation.
`unchanged-pixels` désigne l’absence de rééchantillonnage avant encodage : JPEG et WebP
restent avec perte, même à taille identique. Le champ `inference` vaut toujours `none`.

Les noms utilisent `{name}`, `{width}`, `{height}` et `{index}` ; l’extension provient du
format. `fail` refuse une collision ; `rename` prépare un suffixe visible dans le plan.
Les noms sont comparés sans distinction de casse et après normalisation Unicode NFC.
Il n’existe pas d’option d’écrasement pour ce parcours.

## Publication, résultats partiels et preuves

- Chaque fichier est encodé, relu et vérifié avant publication exclusive. Un fichier arrivé
  entre confirmation et publication n’est jamais remplacé.
- La publication utilise un lien physique atomique entre fichiers du même dossier. Un volume
  qui ne le permet pas échoue explicitement ; aucun remplacement de secours n’est tenté.
- Chaque ensemble possède un dossier privé `.raster-upscale-evidence/delivery-<UUID>`, un
  `delivery-set.json` durable et les copies `artifacts/master.png` et `artifacts/source-run.json`.
  Ce dossier contient des données et chemins locaux privés, pas un paquet public de support.
- Le journal distingue `running`, `succeeded`, `partial`, `failed` et `cancelled`. Les sorties
  réussies sont conservées si une suivante échoue. Les copies source ont un état séparé
  `pending` / `verified` / `failed` ; un échec de copie n’atteste jamais une sortie vérifiée.
- L’annulation est coopérative, entre opérations : elle n’interrompt pas un encodeur en plein
  travail. La CLI garde le chemin du journal et les sorties déjà terminées.
- `inspect-deliveries` est en lecture seule. Pour des copies vérifiées, il contrôle les hashes,
  le lien au run parent, dimensions, format, mode, alpha, profondeur, ICC, métadonnées et PPI
  des sorties réussies. Un journal de préparation échouée reste lisible et déclaré en échec.
  Les hashes assurent la cohérence des fichiers, pas une signature d’auteur ni une note qualité.

Codes CLI : `0` pour réussite complète, `1` pour résultat partiel/échec d’exécution,
`2` pour demande/plan/preuve invalide, `130` pour annulation. En JSON, une seule enveloppe
machine contient le statut, le journal et son chemin, y compris après un résultat partiel.

Un crash brutal peut laisser un journal `running` ou un fichier publié juste avant sa mise
à jour. L’inspection refuse alors de certifier l’ensemble. Il n’y a pas de reprise automatique
dans v1 : examiner les fichiers et le journal avant de préparer une nouvelle demande. Les noms
déjà présents sont toujours protégés. La vérification ne prétend pas neutraliser un processus
hostile qui remplace simultanément toute l’arborescence du dossier de destination.

## Limites explicites

- Master PNG L/LA/RGB/RGBA, orientation normalisée, **8 bits seulement** ; PNG/JPEG/WebP/TIFF
  partagent le [contrat de métadonnées sûr](delivery-metadata.md). ICC préservé, pas de conversion
  de profil ni de qualification écran/wide gamut/16 bits.
- JPEG refuse l’alpha au plan. WebP refuse une demande de PPI. Si son encodeur élimine un canal
  alpha entièrement opaque, la vérification refuse le livrable et journalise l’échec ; elle
  n’invente pas une préservation de canal. Le test RGBA semi-transparent vérifie le cas accepté.
- Master et chaque cible sont limités à **100 MP**. La mémoire indiquée est un plancher de
  buffers pixels, pas un pic mesuré ni une réservation de RAM. Le contrôle disque préalable
  est indicatif : encodage, copies et journal peuvent encore échouer si l’espace évolue.
- Exécution séquentielle, 8 cibles, requête JSON ≤128 Kio, journal/run ≤8 Mio, dossier de
  destination ≤50 000 entrées. Les liens symboliques de fichiers source/preuves et ceux du
  dossier de sortie ou de son sous-dossier de preuves sont refusés aux contrôles correspondants.
- Ce journal v1 est séparé du batch v6 : il ne fabrique pas de nouveau run IA. Ses chemins sont
  locaux à la machine ; ce n’est pas un format de transfert multi-plateforme.

## Vérification locale

Les tests dédiés sont `tests/test_multi_delivery.py`, `tests/test_multi_delivery_cli.py` et les
tests de publication exclusive dans `tests/test_storage.py`. Ils produisent de vrais PNG/JPEG/
WebP/TIFF depuis un master Lanczos de test, sans téléchargement ni dépendance GPU. Le gate
`scripts/check-local.sh` vérifie aussi le typage du nouveau module et les trois schémas JSON v1.
Les systèmes Linux/Windows et la qualification couleur restent séparés de ces tests CPU.

Le 5 septembre 2026, le gate complet passe sur macOS arm64 : **726 tests Python**, 2 skips
autorisés, couverture 83,11 %, **49 Rust** et **103 Vitest**. Le lot ajoute 45 tests Python.
Un smoke CLI distinct réutilise le master 600×450 du paquet AE11.1 : PNG 600×450 (pixels
identiques au master), JPEG 300×225, WebP 200×150, TIFF 600×450 à 300 PPI. Il prévisualise sans
écrire, exécute, réinspecte le journal et vérifie les hashes source/master/run inchangés.
Les artefacts locaux non versionnés sont sous `output/ae9-3-cli.vJ1yzE/` ; le journal est
`deliveries/.raster-upscale-evidence/delivery-55a4a7705d8940a8ad32b01966286094/delivery-set.json`.
Ce smoke passe par la CLI de développement, pas par une nouvelle commande de l’app installée.

AE9.3.1, le 5 septembre 2026 : le gate complet passe avec **734 tests Python**, 2 skips autorisés,
83,12 % de couverture, **52 Rust** et **107 Vitest**. Les **16 parcours Playwright existants**
passent ; ils constituent une non-régression, pas des tests complets du nouveau panneau.
Trois nouveaux tests Rust vérifient le transport privé, les statuts et un parcours réel
prévisualisation/export/inspection de quatre formats, avec refus d’une confirmation périmée.

Le bundle arm64 ad-hoc signé produit réellement, depuis le master 600×450 déjà conservé :
PNG 600×450, JPEG 300×225, WebP 600×450 et TIFF 600×450. Les noms commencent par `ae93-ui-`
dans `output/ae11-native.kmRXCN/`. Le journal est
`.raster-upscale-evidence/delivery-4695527580be4de4bdd5b65d399d294e/delivery-set.json`.
Une inspection indépendante vérifie les quatre sorties ; les hashes master/run restent
inchangés et les pixels décodés du PNG sont identiques au master. Le focus revient au bouton
d’export après fermeture. Les captures du résultat sont contrôlées en clair et sombre.

Après reprise, une fermeture complète du processus puis une relance du bundle confirment
la conservation du raccourci : « Revoir les derniers livrables » relit le journal et vérifie
les quatre fichiers. L’éditeur compact a été recapturé dans la fenêtre native courante.
Le détecteur Impeccable ne rapporte aucun résultat sur les cinq fichiers UI contrôlés.
La revue indépendante a demandé le retour à la ligne des noms continus très longs :
le correctif est compilé et recapturé avec un nom continu de plus de 150 caractères.
Les 107 tests interface et React Doctor (76/100, sans régression) repassent, ainsi que
la signature stricte du bundle. L’annulation de la **vérification préalable** est confirmée
dans l’app ; elle rend le formulaire réutilisable. Une fenêtre native réduite à environ
1280×666 garde ses actions fixes accessibles et son contenu défilant.

La taille minimale exacte de 960×640 et l’annulation **pendant l’encodage** restent
à qualifier dans l’interface. Le sélecteur de destination s’ouvre, mais sa validation par
l’automatisation native n’a pas abouti ; le smoke utilise la destination déjà enregistrée.
Ce lot peut être intégré au développement ; ces réserves doivent être levées ou explicitement
acceptées avant de déclarer la version macOS entièrement qualifiée pour distribution.
La seconde revue indépendante accepte le correctif et l’intégration du lot, pas une
certification de distribution. La documentation de design décrit l’existant sans changer
l’identité de l’application.
