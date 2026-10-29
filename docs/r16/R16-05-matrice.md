# R16-05 — Qualification native de la candidate

État du 17 octobre 2026. Modèle/effort effectifs non attestés par l’interface ;
tâche Codex, reprise explicite des parties IA Grok. Paquet identifié par la
[remise et ses SHA finaux](../releases/2026-10-17-candidate/RELEASE.md), source
`86b1193`. Observations réelles via CUA dans WKWebView, puis lecture des fichiers
produits. Aucun test Chromium avec IPC simulé n’est compté comme natif.

| Cas | État | Preuve / limite |
| --- | --- | --- |
| Révision, build, signature finale | Passé | Gate sur `86b1193`, arbre propre ; 1 169 fichiers Git + 74 démo identiques ; signature stricte après copie et essais |
| Helper portable signé exact | Passé | PNG8/PNG16/TIFF16, refus JPEG/WebP16 ; sources intactes, copie hors dépôt |
| Démarrage et relance | Passé | Copie candidate ouverte ; quitter par menu, absence de l’app dans inventaire CUA ; relancer son chemin exact ; dernier résultat retrouvé |
| PNG8 Fidèle ×2 | Passé | 160×120 → 320×240, 84 ms, sortie SHA `689e862b…`, original et ICC sRGB intacts |
| Deuxième version Netteté douce | Passé | 83 ms, fichier `-2.png` SHA `1113e709…`, première sortie intacte |
| Audition différée | Passé pour ouverture/fermeture | Titre focalisé ; Échap ferme et rend le focus à « Tester une zone » ; aucun rendu d’audition lancé |
| Comparaison différée | Passé | Deux versions CPU à 84/83 ms ; Échap ferme et rend le focus au bouton ; réouverture depuis les preuves persistées, durées identiques |
| BigTIFF big-endian RGBA16 | Refus conservé | Aperçu ImageIO visible, profondeur inconnue ; `batch.configuration: cannot identify image file`, aucune sortie ; limite Pillow historique, pas de quantification silencieuse |
| TIFF classique RGBA16 Fidèle ×2 | Passé | Fixture supplémentaire aux mêmes pixels ; PNG uint16 320×240, alpha partiel, échantillons non multiples de 257, profil Display P3 conservé et pixels identiques au chemin native16 |
| Refus UI 16 bits | Passé pour état des contrôles | Sur TIFF classique : Créatif IA, JPEG et WebP désactivés ; PNG/TIFF disponibles ; refus CLI réel couvert par smoke helper |
| Durée après réouverture et redémarrage | Passé | Même PNG16 SHA `ae9d5473…`, 113 ms à la création, réouverture, puis quit/relance/réouverture |
| Runtime déjà installé | Passé pour état/sonde | Hôte, runtime géré intègre, poids et Metal séparés ; relire puis état stable ; retour Upscale avec préflight renouvelé ; aucune inférence SeedVR2 |
| Consentement nouveau dossier | Frontière conservée | Dossier candidat `23194696…` affiché ; case non cochée, installer désactivé. Runtime actif déjà accepté inchangé ; aucune nouvelle acceptation |
| Clavier seul de bout en bout | Non testé | Tab et Échap/focus observés ; import/destination réalisés avec actions CUA mêlées, dont reprises du panneau « Aller au dossier » ; aucun succès sans aide revendiqué |
| VoiceOver | Non testé — propriétaire | Activation et lecture par le propriétaire ; noms, ordre, états, erreurs et progression à relever |
| Compte macOS vierge | Non testé — propriétaire | Nouveau compte et absence de runtime/variables de développement à établir ; licences exactes et installation depuis l’app puis première sortie SeedVR2 à tester |
| Premier rendu SeedVR2 natif | Non testé | R16-04 arrêté sur pression mémoire globale avant premier retour ; pas de relance pour forcer le cas GPU |
| Étude formative, cinq personnes | Non testée — lecteurs | [Fiche et protocole](R16-05c.md) préparés ; aucun recrutement ni résultat inventé |

Les [preuves partageables](../releases/2026-10-17-candidate/candidate-checks.json)
contiennent les trois records, SHA des fichiers et observations datées. Les
images synthétiques et journaux bruts sont dans `output/r16-05/native-qa/`.
Les durées sont les valeurs persistées pour ces images, hors démarrage/livraison ;
elles ne constituent pas une étude de performance ni un vote de qualité.

R16-05a est terminé ; R16-05b/c restent partiels. Un cas obligatoire non testé
empêche de déclarer la qualification complète. Une correction future exige un
nouveau paquet identifié et un rejeu des cas affectés. Intel non qualifié,
notarisation hors périmètre.

## Candidate du 28 octobre (`8e5836b`, option A de R16-09)

[Remise](../releases/2026-10-28-candidate/RELEASE.md) et
[reçu](../releases/2026-10-28-candidate/candidate-checks.json). Cette candidate remplace
`86b1193` pour les sessions humaines. Le tableau ci-dessus reste l’historique de
`86b1193` : ses observations dans la fenêtre ne valent pas automatiquement pour
`8e5836b`. Rejeu par Claude au niveau du paquet seulement ; aucun outil de contrôle du
bureau n’était disponible.

| Cas | État sur `8e5836b` | Preuve / limite |
| --- | --- | --- |
| Révision, build, signature finale | Passé | Gate `tmp_0f4e9624` vert ; build `tmp_f8c2e110` depuis un arbre propre ; copie signée vérifiée, empreintes = reçu |
| Identité du paquet | Passé côté paquet | `0.2.0`, révision et date dans le binaire, l’identité du bundle et le reçu ; ligne Application non observée dans la fenêtre |
| Helper portable signé exact | Passé | PNG8/PNG16/TIFF16 réussis, JPEG/WebP16 refusés, sources intactes, copie hors dépôt |
| PNG8 Fidèle ×2 | Passé au niveau du helper | `r16-rgb8.png` → PNG ; geste dans la fenêtre non rejoué |
| TIFF classique RGBA16 Fidèle ×2 | Passé au niveau du helper | PNG16 livré ; geste dans la fenêtre non rejoué |
| BigTIFF big-endian RGBA16 | Refus explicite au niveau du helper | `input.unsupported-tiff-variant`, aucune destination ; refus avant aperçu dans la fenêtre non observé |
| Démarrage/relance, Netteté douce, audition, comparaison, durée après réouverture, refus UI 16 bits, runtime géré, consentement | Non rejoués | Gestes WKWebView à refaire sur cette candidate ; [liste à cocher](R16-05-gestes-8e5836b.md) |
| VoiceOver, clavier seul, compte vierge, premier SeedVR2, étude formative | Non testés — propriétaire/lecteurs | Inchangé |
