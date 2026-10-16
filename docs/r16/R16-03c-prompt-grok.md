# R16-03c — Remise du backend au parcours Modèles

**Historique depuis le 17 octobre :** sous-lot réaffecté et réalisé par Codex,
[remise et limites natives](R16-03c.md). Le contrat initial reste ci-dessous.
Lire [ROADMAP.md](../../ROADMAP.md), le
[contrat mode B](R16-03a-contrat-seedvr2.md) et la
[remise R16-03b](R16-03b.md). Les [preuves finales](R16-03b-installation-checks.json)
qualifient maintenant l’installation réelle et la sélection Tauri release, sans
poids. Le runtime est déjà présent dans les données locales de cet hôte ; ne pas
le réinstaller pour simuler un écran vide. Modèle/effort réels à consigner à la remise.

## Entrées existantes

- Écran et catalogue : `app/src/models/ModelManagerScreen.tsx`, `catalog.ts`.
- Backend : `app/src-tauri/src/seedvr2.rs` ; le frontend ne transmet ni racine,
  ni URL, ni commande arbitraire, ni roue de code.
- `seedvr2_runtime_status` : `{ schema_version, managed, selection }`.
  `selection.source` vaut `environment`, `managed`, `development` ou `null`
  avec une erreur ; `managed` décrit l’installation conservée localement.
- `seedvr2_runtime_plan` : notices, tailles, `prepared`,
  `license_set_sha256` (nul avant préparation complète), espace requis.
- `prepare_seedvr2_runtime({ operationId, onEvent })` : télécharger/vérifier
  les archives sans exécuter le nouveau Python ni accepter les licences.
- `install_seedvr2_runtime({ acceptedLicenseSet, operationId, onEvent })` :
  installer hors ligne, vérifier puis activer. Hash exact exigé.
- `remove_seedvr2_runtime({ removeDownloads })` : retirer les instances gérées,
  éventuellement leurs archives ; les poids sont une autre action.
- Annulation via `cancel_upscale({ operationId })`. Aucune pause de l’installation.

Ces nouveaux objets JSON conservent leurs clés `snake_case`, contrairement
aux arguments Tauri en `camelCase`. Définir des types/lectures bornées adaptés.
Les événements sont ceux du canal `UpscaleProgressEvent` existant.

Le statut natif vérifie l’intégrité complète des fichiers en Rust. Conserver une
seule requête en vol, partager son résultat et rafraîchir à l’ouverture, après une
opération ou sur action explicite. Éviter un polling chaque seconde qui empile
des lectures lourdes. La progression d’installation vient du canal ; un statut
`runtime_ready` ne remplace toujours pas une sonde Metal fraîche ni les poids.

## Parcours à implémenter

1. Présenter séparément compatibilité de l’hôte, installation du runtime et
   état des poids. macOS 14 arm64 natif minimum pour ce verrou ; Intel/Rosetta
   restent refusés. `managed.runtime_ready` ne remplace pas la sonde Metal
   fraîche et le catalogue pour autoriser une création.
2. Faire choisir explicitement la préparation des archives, avec leur taille.
   Montrer le fichier courant et ses octets puis les phases d’installation ;
   `download_bytes` est un majorant avant reprise, pas la durée prévue ni un
   pourcentage global de toutes les étapes. Réutiliser l’activité existante.
3. Une fois la préparation complète, rendre toutes les notices accessibles,
   résumer leurs composants et demander une acceptation explicite initialement
   désactivée. Le choix B ne vaut aucune licence. Un fingerprint de notices
   changé invalide une acceptation précédente ; pas de hash accepté en cache
   sans rapport avec le dossier actuellement présenté.
4. Lancer l’installation avec l’empreinte exacte acceptée. Une progression de
   vérification à 100 % ne prouve pas l’activation : attendre la réponse et
   relire le statut. Après une réponse perdue/une interruption, la lecture du
   statut fait foi ; une ancienne instance peut être restée utilisable.
5. Expliquer les erreurs réessayables, la préparation annulée et la reprise.
   Les `.part` se reprennent après contrôle ; une installation inactive
   interrompue se recrée depuis les archives vérifiées. Montrer
   `last_operation` sans confondre sa tentative avec l’instance active.
6. Garder les téléchargements gérés des poids et leur licence distincts.
   Aucune case « code accepté » ne doit accepter les poids, déclencher un gros
   téléchargement ou suffire à activer le moteur.
7. Nommer précisément le retrait géré. Refuser pendant une inférence ; ne
   promettre ni retrait d’un interpréteur externe, ni effacement des résultats.
   Un override explicite invalide reste une erreur, sans repli silencieux.

Conserver la navigation, le focus, l’annulation et les états d’échec existants.
Le premier lancement ordinaire ne doit pas demander une commande à copier dans
un terminal. Les détails de pip, des répertoires UUID et des reçus internes ne
doivent pas occuper le parcours principal. Mettre à jour la notice du paquet
seulement pour une candidate effectivement construite et identifiée.

## Vérification et remise

Tester par mocks IPC : hôte refusé, absent, partiellement préparé, refus de
licence, acceptation du bon dossier, changement de hash, progression,
annulation/reprise, ancien runtime conservé, retrait occupé, origine externe,
poids manquants/vérifiés et échec Metal. Les états seuls ne doivent jamais
déclencher une installation ou une inférence.

Conserver les assertions et délais de la suite UI de production. Rejouer les
contrôles frontend et le gate requis par la roadmap. Le premier résultat avec
installation sans terminal sur compte vierge est une qualification native
R16-05b avec le propriétaire ; un test de navigateur simulé ne la remplace pas.

```text
Implémente R16-03c depuis le backend R16-03b selon le présent contrat, dans
l’écran Modèles existant. Conserve l’installation du runtime, les poids et la
compatibilité comme états distincts ; prépare puis présente les licences avant
toute exécution du nouveau Python. Aucune acceptation implicite, aucune dépense,
aucune GitHub Action. Teste les états et remets preuves/réserves avant toute
qualification native. Respecte les gestes réservés au propriétaire et les
autorisations de push de la session qui te confie ce sous-lot.
```
